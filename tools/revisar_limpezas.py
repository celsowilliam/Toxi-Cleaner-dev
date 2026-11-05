"""Revisão das limpezas passadas, SOMENTE LEITURA: abre cada report do arquivo na GC e compara com o que o robô registrou.

Nunca clica nem grava: só navega até o report e lê o texto. Aponta, com URL e dia do report:
  - report marcado pelo robô sem ter sido decidido assim (o caso do 186184);
  - report que o robô deu como tratado e continua pendente na GC (o caso do 186196);
  - comentário na GC diferente do que o robô decidiu.

Uso (com o app sem limpeza em andamento):  .venv\\Scripts\\python.exe tools\\revisar_limpezas.py [--ids 1 2 3] [--limite N]
Retoma de onde parou. Saída: logs\\revisao_limpezas.csv (tudo) e logs\\revisao_limpezas_problemas.csv.
"""
import argparse
import csv
import json
import os
import re
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARQUIVO = os.path.join(RAIZ, "logs", "reports_arquivo.jsonl")
PROGRESSO = os.path.join(RAIZ, "logs", "revisao_limpezas_progresso.json")
SAIDA = os.path.join(RAIZ, "logs", "revisao_limpezas.csv")
SAIDA_PROBLEMAS = os.path.join(RAIZ, "logs", "revisao_limpezas_problemas.csv")

SEM_DECISAO = {"Válido", "Revisão manual", "Erro de leitura", "Cancelado"}
RE_CABECALHO = re.compile(r"analisando\s+report(?:\s+id)?\s*:?\s*#?\s*(\d+)", re.IGNORECASE)
RE_BLOCO = re.compile(r"resultado do report:?(.*?)(?:resultado da an[aá]lise|\Z)", re.IGNORECASE | re.DOTALL)
RE_RESULTADO = re.compile(r"(?:^|\n)\s*resultado:\s*(.*?)\s*\n\s*coment[aá]rio:\s*(.*?)\s*\Z", re.IGNORECASE | re.DOTALL)

RE_ROBO = re.compile(r"(bot\s*-\s*(celso|c)\b|c\s*-\s*(duplicado|link|sem provas|hack|smurf))", re.IGNORECASE)

MARCADO_SEM_MOTIVO = "Marcado pelo robô sem ter sido decidido assim"
NUNCA_LIDO = "Robô registrou como tratado, mas nunca leu este report (segue pendente)"
PENDENTE = "Robô decidiu inválido, mas segue pendente na GC"
COMENTARIO_DIFERENTE = "Comentário na GC diferente da decisão do robô"
CORRIGIDO_STAFF = "Atingido pelo bug, já revisado por staff"
NAO_CONFERIDO = "Não foi possível conferir"


def eh_do_robo(comentario):
    """Comentário do robô deste computador: 'Bot - Celso...' ou o formato antigo 'C - <motivo do robô>'. O que a staff
    escreve à mão, ou o robô de outra pessoa ('Bot - P'), não é comparado com este arquivo."""
    return bool(RE_ROBO.match((comentario or "").strip()))


def numero_da_pagina(texto):
    achado = RE_CABECALHO.search(texto or "")
    return achado.group(1) if achado else None


def ler_resultado(texto):
    """(resultado, comentário) do bloco 'Resultado do Report'; ('', '') se o report ainda não tem resultado."""
    bloco = RE_BLOCO.search(texto or "")
    achado = RE_RESULTADO.search(bloco.group(1)) if bloco else None
    return (achado.group(1).strip(), achado.group(2).strip()) if achado else ("", "")


def agrupar(registros):
    """Registros do arquivo por report; marca os lidos na página errada e quem teve a página lida no lugar de outro."""
    por_id, atingidos = {}, set()
    for r in registros:
        aberto = numero_da_pagina(r.get("corpo"))
        errada = bool(aberto) and aberto != r["id"]
        if errada:
            atingidos.add(aberto)
        por_id.setdefault(r["id"], []).append({**r, "pagina_errada": errada})
    return por_id, atingidos


def classificar(registros, resultado, comentario, atingido=False):
    """Texto do problema, ou '' se a GC bate com o que o robô decidiu."""
    lidos = [r for r in registros if not r["pagina_errada"]]
    invalidos = [r["categoria"] for r in lidos if r["categoria"] not in SEM_DECISAO]
    leu_errado = any(r["pagina_errada"] for r in registros)
    if comentario and not eh_do_robo(comentario):
        return CORRIGIDO_STAFF if atingido or leu_errado else ""
    if not comentario and not resultado:
        if invalidos:
            return PENDENTE
        return NUNCA_LIDO if leu_errado else ""
    if not invalidos:
        return MARCADO_SEM_MOTIVO
    partes = [p.strip().lower() for p in comentario.split(" - ")[2:]]
    if partes and not any(c.lower() in comentario.lower() for c in invalidos):
        return COMENTARIO_DIFERENTE
    return ""


def linha_final(numero, registros, url, resultado, comentario, problema, erro=""):
    ultimo = registros[-1]
    jogadores = ", ".join(j.get("id", "") for j in ultimo.get("jogadores") or [])
    return {
        "report": numero, "url": url, "dia_reportado": ultimo.get("data_report", ""), "problema": problema,
        "robo_registrou": " / ".join(dict.fromkeys(r["categoria"] for r in registros)),
        "resultado_na_gc": resultado, "comentario_na_gc": comentario,
        "limpo_em": ultimo.get("salvo_em", "").replace("T", " "), "jogadores": jogadores, "erro": erro,
    }


def escrever(caminho, linhas):
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter=";")
        w.writeheader()
        w.writerows(linhas)


def main():
    sys.path.insert(0, RAIZ)
    from modulos.toxi.bot import browser, scraper

    args = argparse.ArgumentParser()
    args.add_argument("--ids", nargs="*")
    args.add_argument("--limite", type=int)
    opcoes = args.parse_args()

    with open(os.path.join(RAIZ, "config.json"), encoding="utf-8") as f:
        config = json.load(f)
    with open(ARQUIVO, encoding="utf-8") as f:
        por_id, atingidos = agrupar([json.loads(l) for l in f if l.strip()])
    feitos = {}
    if os.path.exists(PROGRESSO):
        with open(PROGRESSO, encoding="utf-8") as f:
            feitos = json.load(f)

    fila = [n for n in sorted(opcoes.ids or por_id, key=int) if n in por_id and (opcoes.ids or n not in feitos)]
    if opcoes.limite:
        fila = fila[:opcoes.limite]
    print(f"{len(fila)} report(s) para conferir.", flush=True)

    driver = browser.abrir_navegador("edge", config, headless=True)
    try:
        if not scraper.esta_logado(driver, config, timeout=10):
            print("SEM LOGIN NA GC: faça o login pelo app e rode de novo.", flush=True)
            return 2
        for i, numero in enumerate(fila, 1):
            url = config["url_analisar_template"].format(id=numero)
            try:
                scraper.abrir_report_por_id(driver, config, numero, timeout=15)
                texto = scraper.texto_corpo(driver)
                if numero_da_pagina(texto) != numero:
                    raise RuntimeError("a página mudou depois de abrir")
                feitos[numero] = {"texto_resultado": ler_resultado(texto), "erro": ""}
            except Exception as e:
                feitos[numero] = {"texto_resultado": ["", ""], "erro": str(e).split(chr(10))[0][:150] or type(e).__name__}
            with open(PROGRESSO, "w", encoding="utf-8") as f:
                json.dump(feitos, f, ensure_ascii=False)
            if i % 20 == 0:
                print(f"{i}/{len(fila)}", flush=True)
            time.sleep(0.3)
    finally:
        driver.quit()

    linhas = []
    for numero in sorted(feitos, key=int):
        if numero not in por_id:
            continue
        resultado, comentario = feitos[numero]["texto_resultado"]
        erro = feitos[numero]["erro"]
        problema = NAO_CONFERIDO if erro else classificar(por_id[numero], resultado, comentario, numero in atingidos)
        url = config["url_analisar_template"].format(id=numero)
        linhas.append(linha_final(numero, por_id[numero], url, resultado, comentario, problema, erro))
    if linhas:
        escrever(SAIDA, linhas)
        problemas = [l for l in linhas if l["problema"]]
        if problemas:
            escrever(SAIDA_PROBLEMAS, problemas)
        print(f"Conferidos {len(linhas)}; com problema {len(problemas)}.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
