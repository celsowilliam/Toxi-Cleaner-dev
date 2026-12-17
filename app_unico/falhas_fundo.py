"""Falha de tarefa em segundo plano: o pedido de acompanhamento responde 200, com o erro DENTRO do andamento. Aqui, num lugar
só, a resposta ganha a mesma `falha` do aviso central (o que, por quê, o que fazer, se gravou). Só lê a resposta; os robôs
não mudam.

`gravou`: False nas leituras; None (não dá para saber) no que escreve fora deste PC.
"""
from __future__ import annotations

_INTERNET = "a internet caiu, o site está lento ou fora, ou o login venceu"
_REPETIR = "confira a internet e o login e tente de novo; se repetir, avise o time"
_CONFERIR = "confira no site antes de repetir"


def _falha(o_que, por_que=_INTERNET, fazer=_REPETIR, gravou=False, registro=None) -> dict:
    saida = {"o_que": str(o_que)[:600], "por_que": por_que, "fazer": fazer, "gravou": gravou}
    if registro:
        saida["registro"] = [str(l)[:240] for l in registro[-15:]]
    return saida


def _estado_erro(texto_padrao, **extra):
    return lambda r: _falha(r.get("mensagem") or r.get("msg") or texto_padrao, **extra) if r.get("estado") == "erro" else None


def _devolver_rp(r):
    if r.get("fase") == "incerta":
        return _falha(r.get("erro") or "A devolução de RP não foi confirmada", fazer=_CONFERIR, gravou=None)
    return _falha(r.get("erro") or "Não consegui concluir a devolução de RP") if r.get("fase") == "erro" else None


def _scanner(r):
    if r.get("estado") != "erro":
        return None
    causa = {"perfil_em_uso": "outro programa usa o navegador", "navegador_ocupado": "já há uma automação rodando",
             "navegador_fechado": "a janela foi fechada"}.get(r.get("codigo"))
    return _falha(r.get("mensagem") or "Não consegui concluir a leitura", causa or _INTERNET,
                  "feche o outro uso e leia de novo" if causa else _REPETIR)


def _importacao(r):
    if r.get("situacao") != "falhou" and r.get("ok") is not False:
        return None
    return _falha("Não consegui importar os dados do Replay", "um arquivo do Replay está aberto, faltando ou ilegível",
                  "feche o Replay e a planilha e abra o app de novo")


def _replay(r):
    for item in [r.get("atual"), *(r.get("feitas") or [])]:
        if item and item.get("erro"):
            erro, tipo = str(item["erro"]), str(item.get("tipo") or "partida")
            nome = {"extrair": "Extração", "planilha": "Planilha"}.get(tipo, "Partida")
            if "janela do Chrome foi fechada" in erro or "janela do navegador" in erro or "janela do admin foi fechada" in erro:
                causa = "a janela do navegador do Replay foi fechada ou outra ação abriu o navegador no meio da tarefa"
            elif tipo == "partida":
                causa = "a demo não baixou, a internet caiu ou o login venceu"
            else:
                causa = _INTERNET
            return _falha(f"{nome} {item.get('id') or '?'}: {erro}", causa, registro=item.get("registro"))
    return None


def _comparacoes(r):
    """Smurf por voz (as duas telas): a primeira conta ou partida com erro."""
    for c in [r.get("comparacao"), *(r.get("comparacoes") or [])]:
        for p in (c or {}).get("perfis") or []:
            for alvo in [p, *(p.get("partidas") or [])]:
                if alvo.get("estado") == "erro":
                    onde = f"Conta {p.get('letra') or '?'}" + (f", partida {alvo['lobby']}" if alvo.get("lobby") else "")
                    return _falha(f"{onde}: {alvo.get('msg') or 'a leitura da voz falhou'}",
                                  "a demo não baixou, a internet caiu ou o login venceu")
    return None


_ESCRITA = _estado_erro("A ação não terminou", por_que="o site, a planilha, o Drive ou o EMAC não confirmou",
                        fazer=_CONFERIR, gravou=None)

# (seção, rota) -> como achar a falha dentro da resposta
LEITORES = {
    ("devolver_rp", "estado"): _devolver_rp,
    ("ferramentas_scanner", "estado"): _scanner,
    ("smurf", "pares_estado"): _estado_erro("Não consegui buscar os pares no EMAC"),
    ("smurf", "par_estado"): _estado_erro("Não consegui ler as contas"),
    ("smurf", "jogo_estado"): _estado_erro("Não consegui ler as partidas"),
    ("partida_dados", "importacao"): _importacao,
    ("replay", "estado"): _replay,
    ("replay", "chat_partida"): _estado_erro("Não consegui ler o chat"),
    ("replay", "voz_partida"): _estado_erro("Não consegui ler a voz"),
    ("replay", "smurf_estado"): _comparacoes,
    ("smurf_voz", "estado"): _comparacoes,
    ("replay", "andamento"): _ESCRITA,          # planilha e Drive
    ("punir", "andamento"): _ESCRITA,           # punição, planilha e EMAC
}


def anexar(secao: str, rota: str, resposta):
    leitor = LEITORES.get((secao, rota))
    if leitor is None or not isinstance(resposta, dict):
        return resposta
    try:
        falha = leitor(resposta)
    except (AttributeError, TypeError, KeyError):        # formato inesperado: o aviso nunca derruba o andamento
        return resposta
    return {**resposta, "falha": falha} if falha else resposta
