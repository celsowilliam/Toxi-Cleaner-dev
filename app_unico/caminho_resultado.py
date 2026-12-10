"""Caminho real de `toxi.resultado` (B4): só grava o Resultado de um report (Inválido ou Insuficiente), sem punir.

Ligado no código em 30/11/2026 (decisão 19): `caminho_novo.montar_fluxo` registra. O PC que voltou ao programa antigo
(dono "classico" gravado) responde 501.

- `montar`: o caso `c_` (aprovado ou em Revisão manual) + leitura AO VIVO da página. Report resolvido ou em dúvida:
  recusa. As letras são TODAS as da página. Jogadores salvos diferentes dos da página: `divergente` (186184).
- `ler_alvo`: relê a página AGORA; só é prova se o cabeçalho bater e o report seguir pendente.
- `executar`: o `GargaEnforcer` no modo Resultado do report, pela porta. O motor confere "já resolvido" antes do Salvar e
  relê o que ficou gravado. Nenhuma conta de jogador é aberta para gravar.
- Decisão 23: Inválido de antijogo/toxicidade com demo ou sem link válido clica em "Notificar report inválido" antes do
  Salvar; sem o botão ou com o clique falhando, não salva.

Log: só tipo de exceção. Nunca report, ID, nick ou comentário.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Callable, Optional, Tuple

from app_unico import conclusoes
from app_unico import acoes_fluxo as af
from app_unico import caminho_novo
from app_unico.contrato import ErroDeRota
from app_unico.secoes.caso_aberto import api as casos
from app_unico.secoes.report_vivo import api as vivo
from modulos.toxi import aplicar_punicoes as ap
from toxigarga_core.acoes import classico, resolvido
from toxigarga_core.acoes.registro import NadaAplicado

log = logging.getLogger("app_unico.caminho_resultado")

TIPO = classico.TIPO_RESULTADO
ESPACO = classico.ESPACO
RESULTADOS = {"invalido": "Inválido", "insuficiente": "Insuficiente"}
CAMPOS = ("staff", "obs")
OPCIONAIS = ("notificar",)       # "sim": o staff pediu para avisar o reportante do Inválido (10/12)

_motor_cls: Optional[Callable] = None       # teste troca; None = `modulos.garga.core.GargaEnforcer`
_agora: Callable[[], float] = time.time


def _payload(numero: str, decisao: str, dados: dict) -> dict:
    return {"report_id": numero, "nome": dados.get("staff", ""), "jogadores": [],
            "resultado_sem_punicao": RESULTADOS[decisao], "obs_resultado": dados.get("obs", "")}


def deve_notificar(decisao: str, dados_da_pagina: dict) -> bool:
    """Decisão 23: Inválido em antijogo/toxicidade com demo ou sem link válido. Só hack/smurf segue sem notificar."""
    if decisao != "invalido":
        return False
    from app_unico.secoes.toxicidade_dia import api as dia
    from modulos.toxi.bot import evidence, scraper
    provas, descricao = str(dados_da_pagina.get("provas") or ""), str(dados_da_pagina.get("descricao") or "")
    texto = f"{descricao} {provas}".lower()
    if scraper.PADRAO_SILENCIOSO.search(texto) and scraper.gerar_resumo_descricao(descricao) in ("Outros/Sem tags", "Sem descrição"):
        return False
    cfg = dia._config_local()
    return evidence.sem_prova_ou_so_demo(provas, cfg["whitelist_dominios"], cfg["blacklist_padroes"])


def montar(caso: str, decisao: str, letras: Tuple[str, ...], dados: Optional[dict] = None) -> af.Pedido:
    dados = dados or {}
    if not dados.get("staff", "").strip():
        raise ErroDeRota(409, "staff_vazio")
    from app_unico.caminho_novo import sem_limpeza_rodando
    sem_limpeza_rodando()
    item = vivo.achar(caso)
    numero = str(item["id"])
    pagina = vivo.ler_pagina(numero)
    if pagina.situacao != resolvido.PENDENTE:
        raise ErroDeRota(409, "report_resolvido" if pagina.situacao == resolvido.RESOLVIDO else "report_em_duvida")
    if dados.get("notificar", "") not in ("", "sim") or (dados.get("notificar") and decisao != "invalido"):
        raise ErroDeRota(400, "campos_invalidos")
    jogadores = pagina.dados["jogadores"]
    da_pagina = {casos.LETRAS[n]: str(j["id"]) for n, j in enumerate(jogadores)}
    if set(letras) != set(da_pagina):                       # o Resultado vale para o report inteiro
        raise ErroDeRota(400, "letras_invalidas")
    salvos = [str(j.get("id") or "").strip() for j in casos._jogadores(item)]
    divergente = bool(salvos) and salvos != list(da_pagina.values())
    try:
        resultado, comentario = ap.resultado_do_report(_payload(numero, decisao, dados))
    except ap.ErroAplicacao:
        raise ErroDeRota(409, "resultado_recusado") from None
    resumo = {"numero": numero, "resultado": resultado, "comentario": comentario,
              "notificar": deve_notificar(decisao, pagina.dados) or dados.get("notificar") == "sim",
              "letras": [{"letra": x, "id": da_pagina[x], "nick": str(jogadores[casos.LETRAS.index(x)].get("nick", ""))}
                         for x in sorted(letras)]}
    return af.Pedido(numero, {x: da_pagina[x] for x in letras}, resumo, _agora(), divergente)


def ler_alvo(pedido: af.Pedido) -> af.Prova:
    pagina = vivo.ler_pagina(pedido.report)
    if pagina.situacao != resolvido.PENDENTE:
        return af.Prova("", {})
    return af.Prova(pagina.numero, {casos.LETRAS[n]: str(j["id"]) for n, j in enumerate(pagina.dados["jogadores"])})


class _Porta:
    def __init__(self, guarda: af.Guarda):
        self._guarda = guarda

    def conta(self, *_a):
        raise RuntimeError("o Resultado não grava em conta de jogador")

    def report(self, ler_numero, clicar, assentar):
        return self._guarda.gravar_report(clicar, assentar, ler_numero)


def executar(pedido: af.Pedido, guarda: af.Guarda):
    try:
        etapas = ap.montar_configs({**_payload(pedido.report, guarda.decisao, guarda.dados), "notificar": bool(pedido.resumo.get("notificar"))},
                                   admin_id=caminho_novo._admin_id(), invisivel=False, staff=guarda.dados["staff"])
    except ap.ErroAplicacao:
        raise NadaAplicado("configuração recusada") from None
    if _motor_cls is None:
        from modulos.garga import core
        classe = core.GargaEnforcer
    else:
        classe = _motor_cls
    porta, fila, falhou = _Porta(guarda), queue.Queue(), False
    for cfg in etapas:                                       # sem jogador só há a etapa do Resultado
        try:
            classe(fila_eventos=fila, evento_login=threading.Event(), porta=porta, **cfg).run()
        except Exception as erro:
            log.warning("motor parou (%s)", type(erro).__name__)
            falhou = True
        while not fila.empty():
            falhou = fila.get()[0] == "erro" or falhou
        if falhou:
            break
    if falhou or not guarda.completa:
        if not guarda.tocou:
            raise NadaAplicado("parado antes de qualquer clique")
        raise RuntimeError("Resultado não confirmado")
    return {"etapas": len(etapas)}


def ao_concluir(pedido: af.Pedido, decisao, dados: dict) -> None:
    conclusoes.registrar(pedido.report, RESULTADOS[decisao], "", dados["staff"])


CAMINHO = af.Caminho(
    decisoes=(), espaco=ESPACO, montar=montar, ler_alvo=ler_alvo, executar=executar,
    decisoes_report=tuple(RESULTADOS), grava_report=True, campos=CAMPOS, opcionais=OPCIONAIS, montar_com_dados=True, pune=False, ao_concluir=ao_concluir,
)
CAMINHOS = {TIPO: CAMINHO}
