"""REMOÇÃO DE TESTE: desfaz no site UMA observação ou UM cartão C1 que o teste aplicou na conta do PRÓPRIO admin (Celso).

Só é chamada pela rota de teste `remocao_teste/executar` (token `acao` + confirmação + `config.REMOCAO_DE_TESTE_LIGADA`).
O ban fica fora (não há remoção aqui). Falha fechada: antes do clique qualquer dúvida é 409 e NADA é clicado; depois do
clique sem a confirmação na própria tabela, 502 `resultado_incerto` (não repete).

- A conta aberta é SEMPRE a do admin salvo em `config_garga` (`admin_id` das preferências), nunca uma vinda da tela.
- A linha é achada pelo TEXTO de teste (único, 8 a 200 caracteres), com "Por" = o mesmo admin e data de hoje.
- Observação: aba Observações, `button.disableOBS[data-obsid=<n>]` da linha achada.
- C1: aba Punições, `button.removePunishment`, que remove a ÚLTIMA punição visível, sem escolher linha: por isso só
  clica se a linha achada for nível 1, a de maior ID, a mais recente e ainda visível. Este módulo é o ÚNICO que clica
  nesse botão, de propósito (a trava geral `trava_acoes` o proíbe para o resto do robô).

Log: só tipo e código. Nunca ID, texto da observação, nick ou link.
"""
from __future__ import annotations

import logging
import re
import threading
from datetime import date, datetime
from typing import Callable, List, Optional

from app_unico.contrato import ErroDeRota

log = logging.getLogger("app_unico.remocao_teste")

TIPOS = ("observacao", "c1")
MIN_TEXTO, MAX_TEXTO = 8, 200
ABA_OBS, ABA_PUN = "#historicoOBS", "#historicoPunicoes"
SEL_OBS = "#listaHistoricoOBS table.footable"
SEL_PUN = "#listaHistoricoPunicoes table.footable"
BOTAO_OBS = "button.disableOBS"
BOTAO_PUN = "button.removePunishment"
ESPERA_CONFIRMAR_S = 6

_ID_ADMIN = re.compile(r"[1-9][0-9]{0,11}")
_PLAYER = re.compile(r"/player/([0-9]+)/?$")
_ID_BOTAO = re.compile(r"[0-9]{1,12}")
_trava = threading.Lock()
_agora: Callable[[], datetime] = datetime.now

JS_LINHAS = r"""(sel) => {
    const l = (s) => (s || '').replace(/\s+/g, ' ').trim();
    const t = document.querySelector(sel);
    if (!t) return null;
    return Array.from(t.querySelectorAll(':scope > tbody > tr')).map(tr => ({
        id: tr.id || '',
        celulas: Array.from(tr.children).map(td => {
            const a = td.querySelector('a[href]'), b = td.querySelector('button.disableOBS');
            return { texto: l(td.textContent), colspan: td.colSpan || 1,
                     href: a ? a.getAttribute('href') : '', obsid: b ? b.getAttribute('data-obsid') : '' };
        }) }));
}"""


def _recusa(codigo: str, status: int = 409):
    raise ErroDeRota(status, codigo)


# ----------------------------------------------------------------- leitura das linhas (puro)
def _momento(texto: str) -> Optional[datetime]:
    texto = str(texto or "").strip()
    for formato in ("%Y-%m-%d %H:%M:%S", "%d/%m/%Y, %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, formato)
        except ValueError:
            continue
    return None


def _data(texto: str) -> Optional[date]:
    momento = _momento(texto)
    return momento.date() if momento else None


def _por(celula: dict) -> str:
    achado = _PLAYER.search(str(celula.get("href") or ""))
    return achado.group(1) if achado else ""


def achar_observacao(linhas: List[dict], texto: str, admin_id: str, hoje: date) -> str:
    """`data-obsid` da ÚNICA observação com o texto, do próprio admin e de hoje. Qualquer outra coisa é 409."""
    achadas = []
    for linha in linhas or []:
        c = linha.get("celulas") or []
        if len(c) < 4 or c[0].get("colspan", 1) > 1:
            continue
        if texto in c[2].get("texto", ""):
            achadas.append(c)
    if not achadas:
        _recusa("linha_nao_encontrada")
    if len(achadas) > 1:
        _recusa("linha_ambigua")
    c = achadas[0]
    if _por(c[1]) != admin_id:
        _recusa("linha_de_outro_admin")
    if _data(c[0].get("texto")) != hoje:
        _recusa("linha_nao_e_de_hoje")
    obsid = str(c[3].get("obsid") or "")
    if not _ID_BOTAO.fullmatch(obsid):
        _recusa("linha_sem_botao")                    # já desativada ou sem o botão: nada a fazer
    return obsid


def punicoes(linhas: List[dict]) -> List[dict]:
    """[{id, por, nivel, visivel_ate, aplicado_em, detalhe}] da tabela de punições (cada linha com o seu "Detalhes")."""
    saida, detalhes = [], {}
    for linha in linhas or []:
        c = linha.get("celulas") or []
        if str(linha.get("id", "")).startswith("punishment_detail_"):
            detalhes[str(linha["id"])[len("punishment_detail_"):]] = " ".join(x.get("texto", "") for x in c)
            continue
        if len(c) < 9 or c[0].get("colspan", 1) > 1:
            continue
        saida.append({"id": c[0]["texto"].strip(), "por": _por(c[1]), "nivel": c[5]["texto"].strip(),
                      "visivel_ate": _data(c[7]["texto"]), "aplicado_em": _data(c[8]["texto"]),
                      "momento": _momento(c[8]["texto"])})
    for p in saida:
        p["detalhe"] = detalhes.get(p["id"], "")
    return saida


def achar_c1(linhas: List[dict], texto: str, admin_id: str, hoje: date) -> dict:
    """A ÚNICA punição com o texto na observação interna, do próprio admin, de hoje, nível 1, e a ÚLTIMA da tabela."""
    todas = punicoes(linhas)
    if not todas or any(not p["id"].isdigit() for p in todas):
        _recusa("tabela_nao_lida")
    achadas = [p for p in todas if texto in p["detalhe"]]
    if not achadas:
        _recusa("linha_nao_encontrada")
    if len(achadas) > 1:
        _recusa("linha_ambigua")
    p = achadas[0]
    if p["por"] != admin_id:
        _recusa("linha_de_outro_admin")
    if p["aplicado_em"] != hoje:
        _recusa("linha_nao_e_de_hoje")
    if p["nivel"] != "1":
        _recusa("nao_e_c1")
    if p["visivel_ate"] is None or p["visivel_ate"] < hoje:
        _recusa("nao_esta_visivel")
    # o botão remove a última punição visível: a nossa tem de ser a mais nova em ID e em data, senão ele tiraria outra
    if p["momento"] is None or any(int(o["id"]) > int(p["id"]) for o in todas) or any(
            o["momento"] is None or o["momento"] > p["momento"] for o in todas):
        _recusa("nao_e_a_ultima")
    return p


# ----------------------------------------------------------------- navegador (trocado pelos testes)
class _SemTela:
    """O "estado" que `leitor_par.pedir_login` espera: o aviso para a tela vem de `nucleo/login`."""
    cancelar = threading.Event()

    def atualizar(self, **_):
        pass


def _abrir_membro(pagina, admin_id: str) -> None:
    """Abre a página de administração do PRÓPRIO admin, esperando o login do staff se a GC pedir."""
    from modulos.garga import core
    from modulos.garga.painel_smurf import contas, leitor_par
    url = f"{core.GC_BASE}/admins/membros/view/{admin_id}"
    try:
        contas._abrir(pagina, url, admin_id)
    except contas.Falha as erro:
        if str(erro) != "login":
            raise ErroDeRota(409, "pagina_nao_abriu") from None
        try:
            leitor_par.pedir_login(core, type("A", (), {"login_ok": False})(), pagina, "admin",
                                   {"emac": {"gc_id": admin_id}}, _SemTela(), True)
        except PermissionError:
            raise ErroDeRota(503, "leitura_indisponivel") from None
        contas._abrir(pagina, url, admin_id)


def _ler(pagina, aba: str, seletor: str) -> List[dict]:
    """Linhas da tabela com `href` do "Por" e `data-obsid` (o leitor geral de `contas` não traz os dois). Só vale depois
    de duas leituras iguais seguidas: a lista chega por AJAX."""
    from modulos.garga.painel_smurf import contas
    contas._abrir_aba(pagina, aba)
    anterior = None
    for _ in range(contas.TENTATIVAS_LISTA):
        atual = pagina.evaluate(JS_LINHAS, seletor)
        if atual is not None and atual == anterior:
            return atual
        anterior = atual
        pagina.wait_for_timeout(500)
    _recusa("lista_nao_carregou")


_CONFIRMA = re.compile(r"remov|exclu|apag|certeza|confirm", re.IGNORECASE)


def _clicar(pagina, seletor: str) -> None:
    """O ÚNICO clique que grava deste módulo: seletor exato, um elemento só, uma vez.

    O Playwright CANCELA sozinho qualquer `confirm()` do navegador: no teste real de 05/12 o clique em "Remover Última
    Punição" não fez nada por isso. Aqui um único diálogo de confirmação é aceito, e só se o texto falar em remover,
    excluir, apagar ou pedir confirmação; qualquer outro é cancelado."""
    alvo = pagina.locator(seletor)
    if alvo.count() != 1:
        _recusa("botao_nao_unico")
    vistos = []

    def tratar(dialogo):
        vistos.append(1)
        try:
            if len(vistos) == 1 and dialogo.type == "confirm" and _CONFIRMA.search(str(dialogo.message or "")):
                dialogo.accept()
            else:
                dialogo.dismiss()
        except Exception:
            pass

    pagina.on("dialog", tratar)
    try:
        alvo.first.click(timeout=5000)
    finally:
        try:
            pagina.remove_listener("dialog", tratar)
        except Exception:
            pass


# ----------------------------------------------------------------- as duas remoções
def _admin_salvo() -> str:
    from app_unico.secoes.punir import registros
    from modulos.garga import core
    admin = str(registros._ler(core.LOCAL_PREFS_FILE, {}).get("admin_id", "")).strip()
    if not _ID_ADMIN.fullmatch(admin):
        _recusa("admin_nao_configurado")
    return admin


def validar_texto(texto) -> str:
    if (not isinstance(texto, str) or not MIN_TEXTO <= len(texto.strip()) <= MAX_TEXTO or texto != texto.strip()
            or any(ord(c) < 32 for c in texto)):
        raise ErroDeRota(400, "texto_invalido")
    return texto


def remover(tipo: str, texto: str, pagina_aberta=None) -> dict:
    """Remove UMA linha de teste. `pagina_aberta` (testes) dispensa o navegador real."""
    if tipo not in TIPOS:
        raise ErroDeRota(400, "tipo_invalido")
    texto = validar_texto(texto)
    admin = _admin_salvo()
    with _trava:
        if pagina_aberta is not None:
            return _remover(pagina_aberta, tipo, texto, admin)
        from app_unico import leitura_report
        try:
            with leitura_report._sessao() as ctx:           # o mesmo perfil e a mesma trava, janela fora da tela
                pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
                return _remover(pagina, tipo, texto, admin)
        except leitura_report.LeituraIndisponivel:
            raise ErroDeRota(503, "leitura_indisponivel") from None


def _remover(pagina, tipo: str, texto: str, admin: str) -> dict:
    hoje = _agora().date()
    _abrir_membro(pagina, admin)
    if tipo == "observacao":
        obsid = achar_observacao(_ler(pagina, ABA_OBS, SEL_OBS), texto, admin, hoje)
        antes = _contar(_ler(pagina, ABA_OBS, SEL_OBS), obsid)
        seletor = f'{BOTAO_OBS}[data-obsid="{obsid}"]'
        _clicar(pagina, seletor)
        return _confirmar(pagina, lambda: _contar(_ler(pagina, ABA_OBS, SEL_OBS), obsid) < antes, "observacao")
    alvo = achar_c1(_ler(pagina, ABA_PUN, SEL_PUN), texto, admin, hoje)
    ids_antes = {p["id"] for p in punicoes(_ler(pagina, ABA_PUN, SEL_PUN))}
    _clicar(pagina, BOTAO_PUN)

    def saiu():
        agora = {p["id"] for p in punicoes(_ler(pagina, ABA_PUN, SEL_PUN))}
        return agora == ids_antes - {alvo["id"]}          # saiu a nossa e mais nenhuma

    return _confirmar(pagina, saiu, "c1")


def _contar(linhas: List[dict], obsid: str) -> int:
    """Quantas linhas AINDA têm o botão desta observação (0 = removida ou desativada)."""
    return sum(1 for l in linhas or [] for c in (l.get("celulas") or []) if str(c.get("obsid") or "") == obsid)


def _confirmar(pagina, conferir: Callable[[], bool], tipo: str) -> dict:
    """Depois do clique: só vale se a própria tabela mostrar a remoção. Sem isso, 502 e nunca se repete."""
    for _ in range(ESPERA_CONFIRMAR_S):
        pagina.wait_for_timeout(1000)
        try:
            if conferir():
                return {"removida": True, "tipo": tipo}
        except ErroDeRota:
            raise
        except Exception as erro:
            log.warning("conferência da remoção falhou (%s)", type(erro).__name__)
    log.warning("remoção sem confirmação (%s)", tipo)
    raise ErroDeRota(502, "resultado_incerto")
