"""B4: os reports do dia que seguem pendentes no site e a leitura AO VIVO de um deles. SÓ LEITURA.

- `pendentes` `{data}`: do que o robô salvou, os reports daquele dia que a limpeza NÃO encerra (aprovados e Revisão
  manual), cada um com o identificador opaco `c_...` (o mesmo do Caso aberto). Não abre navegador.
- `ler` `{caso}` (ligada em 30/11, decisão 19; `LEITURA_AO_VIVO_LIGADA`): abre aquele report no navegador do app,
  uma vez, e devolve o que a página mostra AGORA. A tela não manda número, Steam nem ID. Cabeçalho de outro report: 409 e nenhum dado sai (186184).

A ação (Resultado ou punição) é só por `/api/acao/*`. Nada de dado de jogador em log. O e-mail do denunciante não sai.
"""
import logging
import time
import webbrowser

from app_unico import conclusoes, guardados, leitura_report
from app_unico.contrato import ErroDeRota
from app_unico.secoes.caso_aberto import api as casos
from modulos.toxi import analise_report as ar
from modulos.toxi.bot import evidence

log = logging.getLogger("app_unico.report_vivo")

GRUPOS_PENDENTES = ("aprovados", "revisao")      # os outros a limpeza já gravou no site (ou não conseguiu ler)
_agora = time.time
# A rota `ler` abre a página do report (pode reservá-lo no site): ligada por ordem do Celso; False volta a 501
LEITURA_AO_VIVO_LIGADA = True
_provas: dict = {}          # caso -> links da última leitura: a tela pede pelo índice, nunca manda endereço
_abrir_url = webbrowser.open


def _campos(params, esperados: set) -> dict:
    if not isinstance(params, dict) or set(params) != esperados:
        raise ErroDeRota(400, "campos_invalidos")
    return params


def _pendentes() -> list:
    """Os salvos que a limpeza não encerrou e, depois, os que o "Analisar" do dia leu nesta abertura do app."""
    from app_unico.secoes.limpar_toxi import api as limpeza
    salvos = [i for i in casos._itens()
              if i.get("grupo") in GRUPOS_PENDENTES and str(i.get("id", "")).isdigit()]
    ja = {str(i["id"]) for i in salvos}
    return salvos + [f for n, f in limpeza.fichas_da_analise().items() if n not in ja]


def achar(opaco) -> dict:
    """O item salvo do caso `c_...` (aprovado ou em revisão)."""
    if not isinstance(opaco, str) or not casos._CASO.match(opaco):
        raise ErroDeRota(400, "caso_invalido")
    for item in _pendentes():
        if casos._caso_id(str(item["id"])) == opaco:
            return item
    raise ErroDeRota(404, "caso_nao_encontrado")


def ler_pagina(numero: str) -> leitura_report.Pagina:
    """Leitura ao vivo já conferida: o cabeçalho é o deste report e há de 1 a 6 jogadores com ID."""
    try:
        pagina = leitura_report.ler(numero)
    except leitura_report.LeituraIndisponivel:
        raise ErroDeRota(503, "leitura_indisponivel") from None
    if pagina.numero != numero:
        raise ErroDeRota(409, "report_nao_confere")
    jogadores = pagina.dados.get("jogadores") or []
    if not 1 <= len(jogadores) <= len(casos.LETRAS) or not all(str(j.get("id", "")).isdigit() for j in jogadores):
        raise ErroDeRota(409, "caso_nao_consegui_ler")
    return pagina


def pendentes(params: dict) -> dict:
    data = _campos(params, {"data"})["data"]
    if not isinstance(data, str) or len(data) != 10:
        raise ErroDeRota(400, "data_invalida")
    try:
        time.strptime(data, "%d/%m/%Y")
    except ValueError:
        raise ErroDeRota(400, "data_invalida") from None
    do_dia = sorted((i for i in _pendentes() if str(i.get("data_report") or "")[:10] == data),
                    key=lambda i: int(i["id"]))
    return {"data": data, "reports": [{"numero": str(i["id"]), "caso": casos._caso_id(str(i["id"])),
                                       "grupo": i["grupo"]} for i in do_dia]}


def _classe(url: str) -> str:
    from app_unico.secoes.toxicidade_dia import api as dia
    return evidence.classe_link(url, dia._config_local()["whitelist_dominios"])


def _ids(dados: dict) -> list:
    return [str(j["id"]) for j in dados["jogadores"]] + [str(dados.get("perfil_reportante") or "")]


def _outros_do_dia(item: dict) -> list:
    """Números dos outros pendentes do mesmo dia em que algum destes reportados também aparece."""
    def reportados(i):
        return {str(j.get("id") or "") for j in casos._jogadores(i)} - {""}

    meus, dia = reportados(item), str(item.get("data_report") or "")[:10]
    return sorted(str(i["id"]) for i in _pendentes() if str(i["id"]) != str(item["id"])
                  and str(i.get("data_report") or "")[:10] == dia and reportados(i) & meus)


def ler(params: dict) -> dict:
    """Com o report já guardado neste PC, responde na hora, sem abrir navegador; senão lê o site e guarda. A ação real
    sempre relê o site (`ler_pagina`), nunca o guardado."""
    opaco = _campos(params, {"caso"})["caso"]
    if not LEITURA_AO_VIVO_LIGADA:
        raise ErroDeRota(501, "leitura_desligada")
    item = achar(opaco)
    numero = str(item["id"])
    salvo = guardados.ler(numero)
    if salvo:
        d, quando = salvo
        situacao, nicks = "pendente", guardados.nicks(_ids(d))
    else:
        pagina = ler_pagina(numero)
        d, situacao, quando = pagina.dados, pagina.situacao, _agora()
        nicks = leitura_report.ler_nicks([i for i in _ids(d) if i])
        guardados.guardar_nicks(nicks)
        if situacao == "pendente":
            guardados.guardar(numero, d)
    links = [x for x in (ar.url_abrivel(link) for link in ar.extrair_links(d.get("provas", ""))) if x]
    _provas[opaco] = links
    reportante = str(d.get("perfil_reportante", ""))
    return {"caso": opaco, "numero": numero, "situacao": situacao,
            "jogadores": [{"letra": casos.LETRAS[n], "id": str(j["id"]), "nick": str(j.get("nick") or nicks.get(str(j["id"]), ""))}
                          for n, j in enumerate(d["jogadores"])],
            "reportante": {"id": d.get("perfil_reportante", ""), "nick": d.get("nick_reportante") or nicks.get(reportante, "")},
            "tipo": d.get("tipo_report", ""), "modo_jogo": d.get("modo_jogo", ""), "partida": d.get("id_partida", ""),
            "descricao": d.get("descricao", ""), "provas": d.get("provas", ""), "links": links,
            "classes": [_classe(u) for u in links],
            "outros_do_dia": _outros_do_dia(item), "lido_em": time.strftime("%H:%M", time.localtime(quando))}


def nomes(params: dict) -> dict:
    """Os nomes que faltaram num report aberto do guardado: lidos no perfil, só para a tela."""
    numero = str(achar(_campos(params, {"caso"})["caso"])["id"])
    salvo = guardados.ler(numero)
    if not salvo:
        return {"nomes": {}}
    ids = [i for i in _ids(salvo[0]) if i]
    achados = guardados.nicks(ids)
    novos = leitura_report.ler_nicks([i for i in ids if i not in achados])
    guardados.guardar_nicks(novos)
    return {"nomes": {**achados, **novos}}


def concluidos(params: dict) -> dict:
    """Quais destes reports já foram respondidos (aqui ou em outro PC da equipe) e o que foi dado."""
    numeros = _campos(params, {"numeros"})["numeros"]
    if (not isinstance(numeros, list) or len(numeros) > 500
            or not all(isinstance(n, str) and n.isdigit() and len(n) <= 12 for n in numeros)):
        raise ErroDeRota(400, "campos_invalidos")
    return {"concluidos": conclusoes.de(numeros)}


def abrir_prova(params: dict) -> dict:
    """Abre no navegador deste PC um link de prova do report que acabou de ser lido (só http/https)."""
    p = _campos(params, {"caso", "indice"})
    links = _provas.get(p["caso"]) if isinstance(p["caso"], str) else None
    i = p["indice"]
    if not links or isinstance(i, bool) or not str(i).isdigit() or int(i) >= len(links):
        raise ErroDeRota(404, "prova_nao_listada")
    url = links[int(i)]
    if _classe(url) != "confiavel":                 # o app só abre site conhecido; o resto o staff vê o endereço
        raise ErroDeRota(409, "link_nao_confiavel")
    if not url.lower().startswith(("https://", "http://")) or not _abrir_url(url):
        raise ErroDeRota(503, "navegador_nao_abriu")
    return {"aberto": True}


ROTAS_LER = {"pendentes": pendentes, "ler": ler, "nomes": nomes, "abrir_prova": abrir_prova,
              "concluidos": concluidos}
ROTAS_AGIR = {}
