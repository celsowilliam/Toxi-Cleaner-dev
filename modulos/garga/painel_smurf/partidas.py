"""Partidas de lobby de uma conta e o cruzamento das linhas do tempo de duas contas. SÓ LEITURA.

A fonte é o JSON que a própria aba "Partidas (lobby)" do admin da GC chama (`admins/players/lobby-results/<gc>[/<AAAA-MM>]`).
São só pedidos GET, pela sessão do perfil que o chamador já abriu: nada é clicado nem enviado. Cada partida sai com o
mínimo para cruzar horários (id, início, fim, mapa, placar, status). Times, jogadores, nicks e level/rating dos outros
são dados de terceiros e nunca saem daqui.

Horários (inferidos, a GC não rotula): `created_at` é o INÍCIO, com precisão de minuto; `created_atp` é o FIM, com precisão
de segundo. Ambos em horário de Brasília.
"""
import re
from datetime import datetime

from .. import core

BASE = core.GC_LINK_PUBLICO
_MES = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])")


class Falha(Exception):
    """Não deu para ler. O texto é um motivo curto, sem conteúdo da página."""


# ------------------------------------------------------------------ leitura
def _get_json(pagina, caminho, gc):
    """GET com a sessão do perfil. Só aceita resposta de sucesso, no endereço do jogador e no formato esperado."""
    try:
        r = pagina.context.request.get(f"{BASE}{caminho}", timeout=30000)
    except Exception as e:
        if core._parece_fechamento(e):
            raise core.NavegadorFechado() from e
        raise Falha("sem_resposta") from e
    if r.status in (401, 403):
        raise Falha("login")
    if not r.ok:
        raise Falha(f"http_{r.status}")
    if not core._url_e_do_alvo(r.url, gc):      # redirecionou para outra página (login, outro jogador)
        raise Falha("redirecionado")
    try:
        dados = r.json()
    except Exception as e:
        raise Falha("resposta_invalida") from e
    if not isinstance(dados, dict) or dados.get("success") is not True:
        raise Falha("resposta_invalida")
    return dados


def _data_hora(texto, formato):
    try:
        return datetime.strptime(str(texto), formato)
    except (TypeError, ValueError):
        return None


def _partida(item):
    """Item cru da GC -> {id, inicio, fim, mapa, placar, status}. Só estes campos: nada de times nem jogadores."""
    if not isinstance(item, dict):
        raise Falha("formato")
    pid = str(item.get("idlobby_game") or "")
    inicio = _data_hora(item.get("created_at"), "%d/%m/%Y %H:%M")
    if not pid.isdigit() or inicio is None:
        raise Falha("formato")
    fim = _data_hora(item.get("created_atp"), "%Y-%m-%d %H:%M:%S")
    if fim is not None and fim < inicio:        # fim antes do início não existe: trata como ainda sem fim
        fim = None
    a, b = str(item.get("score_a") or ""), str(item.get("score_b") or "")
    return {"id": pid, "inicio": inicio.strftime("%Y-%m-%dT%H:%M:00"),
            "fim": fim.strftime("%Y-%m-%dT%H:%M:%S") if fim else None,
            "mapa": str(item.get("map_name") or "")[:40], "placar": f"{a}x{b}" if a.isdigit() and b.isdigit() else "",
            "status": str(item.get("status") or "")[:30]}


def _lista(dados):
    lista = dados.get("lista")
    if not isinstance(lista, list):
        raise Falha("formato")
    return [_partida(i) for i in lista]


def _meses_da_janela(hoje, meses):
    indice = hoje.year * 12 + hoje.month - 1
    return {f"{(indice - i) // 12:04d}-{(indice - i) % 12 + 1:02d}" for i in range(meses)}


def _quantidade(valor):
    """'qtd' do filtro de meses (número ou texto com dígitos) -> int, ou None se não der para ler."""
    texto = str(valor if valor is not None else "").strip()
    return int(texto) if texto.isdigit() else None


def ler_partidas(pagina, gc, meses=3, hoje=None):
    """Partidas de lobby da conta `gc` nos últimos `meses` meses (o atual conta como o primeiro), do início mais antigo
    para o mais novo. Pede só os meses que a própria GC diz ter partidas. Qualquer falha levanta Falha: uma lista
    parcial levaria a dizer "não se cruzam" sem ter olhado tudo."""
    gc = str(gc or "").strip()
    if not gc.isdigit():
        raise ValueError("ID da GC inválido")
    if not isinstance(meses, int) or not 1 <= meses <= 24:
        raise ValueError("meses fora do limite")
    hoje = hoje or datetime.now()
    janela = _meses_da_janela(hoje, meses)
    atual = f"{hoje.year:04d}-{hoje.month:02d}"

    # sempre com o mês (sem ele a GC responde 404; a própria aba do admin pede assim)
    dados = _get_json(pagina, f"/admins/players/lobby-results/{gc}/{atual}", gc)
    filtros = dados.get("filters")
    if not isinstance(filtros, list):
        raise Falha("formato")
    pedir, esperadas = [], {}
    for f in filtros:
        mes = f.get("dateValue") if isinstance(f, dict) else None
        if not isinstance(mes, str) or not _MES.fullmatch(mes):
            raise Falha("formato")
        if mes in janela:
            pedir.append(mes)
            esperadas[mes] = _quantidade(f.get("qtd"))

    def _conferida(mes, lista):
        """A GC diz quantas partidas o mês tem: lista menor = resposta cortada, e cortada não vale (diria 'não se
        cruzam' sem ter olhado tudo)."""
        if esperadas.get(mes) is not None and len(lista) < esperadas[mes]:
            raise Falha("lista_incompleta")
        return lista

    achadas = {p["id"]: p for p in _conferida(atual, _lista(dados))}           # mês atual
    for mes in pedir:
        if mes == atual:
            continue
        lista = _lista(_get_json(pagina, f"/admins/players/lobby-results/{gc}/{mes}", gc))
        for p in _conferida(mes, lista):
            achadas.setdefault(p["id"], p)
    return sorted(achadas.values(), key=lambda p: (p["inicio"], p["id"]))


def em_partida(pagina, gc):
    """True se a GC mostra uma partida ao vivo da conta, False se mostra a lista vazia, None em qualquer outro caso
    (sem prova, não afirma)."""
    gc = str(gc or "").strip()
    if not gc.isdigit():
        return None
    try:
        dados = _get_json(pagina, f"/admins/players/lobby-live-match/{gc}", gc)
    except core.NavegadorFechado:
        raise
    except Exception:
        return None
    ao_vivo = dados.get("data")
    return bool(ao_vivo) if isinstance(ao_vivo, list) else None


# ------------------------------------------------------------------ cruzamento (puro)
def _instante(texto):
    return datetime.strptime(texto, "%Y-%m-%dT%H:%M:%S")


def _valida(partidas, conta):
    saida = []
    for p in partidas:
        try:
            saida.append((str(p["id"]), _instante(p["inicio"]), _instante(p["fim"]) if p.get("fim") else None))
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"partida inválida na conta {conta}") from None
    return saida


def _iso(instante):
    return instante.strftime("%Y-%m-%dT%H:%M:%S")


def cruzar(partidas_a, partidas_b, margem_min=1, janela_seq_min=10):
    """Compara as linhas do tempo das contas A e B.

    - sobrepostas: jogaram ao mesmo tempo (duas pessoas). O início tem precisão de minuto, então só conta quando o
      tempo juntos passa de `margem_min`: início_A + margem < fim_B e início_B + margem < fim_A.
    - sequencias: uma acaba e a outra começa em até `janela_seq_min` minutos (a mesma pessoa trocando de conta). Começar
      até `margem_min` antes do fim da outra (que não chega a ser sobreposição) conta como intervalo 0.
    - mesma_partida: ids que aparecem nas duas contas; ficam fora das outras listas.
    - sem_fim: partidas sem horário de fim (em andamento ou sem dado); não entram nas contas de tempo.
    """
    a, b = _valida(partidas_a, "A"), _valida(partidas_b, "B")
    ids_a, ids_b = {i for i, _, _ in a}, {i for i, _, _ in b}
    mesma = sorted(ids_a & ids_b)
    sem_fim = ([{"conta": "A", "id": i, "inicio": _iso(ini)} for i, ini, fim in a if fim is None]
               + [{"conta": "B", "id": i, "inicio": _iso(ini)} for i, ini, fim in b if fim is None])
    ca = [x for x in a if x[2] is not None and x[0] not in mesma]
    cb = [x for x in b if x[2] is not None and x[0] not in mesma]

    sobrepostas = []
    for ia, ini_a, fim_a in ca:
        for ib, ini_b, fim_b in cb:
            juntos = (min(fim_a, fim_b) - max(ini_a, ini_b)).total_seconds()
            if juntos > margem_min * 60:
                sobrepostas.append({"a": ia, "b": ib, "minutos_juntos": round(juntos / 60, 1), "_k": max(ini_a, ini_b)})
    sobrepostas.sort(key=lambda s: (s.pop("_k"), s["a"], s["b"]))

    sequencias = []
    for de, origem, destino in (("A", ca, cb), ("B", cb, ca)):
        for i_o, _, fim_o in origem:
            seguintes = [(ini_d, i_d) for i_d, ini_d, _ in destino
                         if (ini_d - fim_o).total_seconds() >= -margem_min * 60]
            if not seguintes:
                continue
            ini_d, i_d = min(seguintes)                       # a que começa primeiro depois do fim
            intervalo = max(0.0, (ini_d - fim_o).total_seconds() / 60)
            if intervalo <= janela_seq_min:
                a_id, b_id = (i_o, i_d) if de == "A" else (i_d, i_o)
                sequencias.append({"de": de, "fim": _iso(fim_o), "inicio_seguinte": _iso(ini_d),
                                   "intervalo_min": round(intervalo, 1), "a": a_id, "b": b_id})
    sequencias.sort(key=lambda s: (s["fim"], s["de"]))

    pontas = [t for _, ini, fim in a + b for t in (ini, fim) if t is not None]
    periodo = {"de": _iso(min(pontas)), "ate": _iso(max(pontas))} if pontas else {"de": None, "ate": None}
    return {"sobrepostas": sobrepostas, "sequencias": sequencias, "mesma_partida": mesma, "sem_fim": sem_fim,
            "total_a": len(a), "total_b": len(b), "periodo": periodo}
