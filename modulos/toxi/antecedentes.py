"""Antecedentes do jogador (somente leitura): punições aplicadas, observações/alertas e punição ATIVA.

Lê o HTML da página do membro (gamersclub.com.br/admins/membros/view/<ID>) pelos NOMES das colunas, não por
posição nem por classe CSS. Tabela "PUNIÇÕES APLICADAS": ID | POR | MOTIVO | PARTIDA | -REP(%) |
NIVEL DA PUNIÇÃO | PUNIDO ATÉ | VISÍVEL ATÉ | APLICADO EM. Aba Observações: Data | Por | OBS.
Datas dd/mm/aaaa. Sem escrita na plataforma e sem navegador aqui: só interpreta texto.
"""
import re
import threading
import unicodedata
from datetime import date
from html.parser import HTMLParser

TIPO_ALERTA = "alerta"
TIPO_OBSERVACAO = "observacao"


def _norm(txt):
    txt = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", txt).strip().lower()


class _Tabelas(HTMLParser):
    """Junta as tabelas da página como listas de linhas; cada linha é a lista dos textos das células."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tabelas, self._pilha = [], []
        self._linha = self._celula = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._pilha.append([])
        elif tag == "tr" and self._pilha:
            self._linha = []
        elif tag in ("td", "th") and self._linha is not None:
            self._celula = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._celula is not None and self._linha is not None:
            self._linha.append(re.sub(r"\s+", " ", "".join(self._celula)).strip())
            self._celula = None
        elif tag == "tr" and self._linha is not None and self._pilha:
            if self._linha:
                self._pilha[-1].append(self._linha)
            self._linha = None
        elif tag == "table" and self._pilha:
            self.tabelas.append(self._pilha.pop())

    def handle_data(self, data):
        if self._celula is not None:
            self._celula.append(data)


def _tabelas(html):
    p = _Tabelas()
    p.feed(html or "")
    p.close()
    return p.tabelas


def parse_data(txt):
    """'dd/mm/aaaa' (a tabela de Punições, com ou sem hora) ou 'aaaa-mm-dd' (a aba Observações) -> date.
    Qualquer outra coisa -> None (não presume formato)."""
    txt = txt or ""
    try:
        m = re.search(r"\b(\d{2})/(\d{2})/(\d{4})\b", txt)
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", txt)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return None


def parse_nick(html):
    """Nick do membro: o <h2> do cabeçalho da página (div.page-heading), logo acima do breadcrumb."""
    m = re.search(r'class="[^"]*page-heading[^"]*"[^>]*>.*?<h2[^>]*>(.*?)</h2>', html or "", re.S)
    if not m:
        return None
    nick = re.sub(r"<[^>]+>", "", m.group(1))
    nick = re.sub(r"\s+", " ", nick).strip()
    return nick or None


def tabela_carregada(html, exigidas):
    """A tabela já está renderizada na página (e não só o modelo mustache dentro de <script>)?
    Serve para NÃO confundir 'ainda carregando' com 'sem registros'."""
    return _tabela_por_colunas(html, exigidas)[0] is not None


COLUNAS_PUNICOES = ("punido ate", "visivel ate")
COLUNAS_OBSERVACOES = ("data", "por", "obs")


def ler_membro(html):
    """HTML renderizado da página do membro -> {"nick", "punicoes", "observacoes"}."""
    return {"nick": parse_nick(html), "punicoes": parse_punicoes(html), "observacoes": parse_observacoes(html)}


def _nivel(txt):
    m = re.match(r"\s*(\d+)", txt or "")
    return int(m.group(1)) if m else None


def _tabela_por_colunas(html, exigidas):
    """Primeira tabela cujo cabeçalho tem todas as colunas `exigidas`. Devolve (cabeçalhos, linhas) ou (None, [])."""
    for linhas in _tabelas(html):
        for i, cab in enumerate(linhas):
            nomes = [_norm(c) for c in cab]
            if all(any(e in n for n in nomes) for e in exigidas):
                corpo = [l for l in linhas[i + 1:] if len(l) == len(nomes)]  # linhas de detalhe têm outra largura
                return nomes, [l for l in corpo if not any("{{" in c for c in l)]   # nunca modelo mustache
    return None, []


def _col(nomes, *chaves):
    for i, n in enumerate(nomes):
        if any(n == c or n.startswith(c) for c in chaves):
            return i
    return None


def parse_punicoes(html):
    """Tabela PUNIÇÕES APLICADAS -> lista de dicts (nivel int|None, datas date|None). Tabela ausente -> []."""
    nomes, linhas = _tabela_por_colunas(html, ("punido ate", "visivel ate"))
    if not nomes:
        return []
    idx = {k: _col(nomes, *v) for k, v in {
        "id": ("id",), "por": ("por",), "motivo": ("motivo",), "partida": ("partida",), "rep": ("-rep", "rep"),
        "nivel": ("nivel",), "punido_ate": ("punido ate",), "visivel_ate": ("visivel ate",),
        "aplicado_em": ("aplicado em",)}.items()}
    saida = []
    for l in linhas:
        g = lambda k: l[idx[k]] if idx[k] is not None else ""
        saida.append({
            "id": g("id"), "por": g("por"), "motivo": g("motivo"), "partida": g("partida"), "rep": g("rep"),
            "nivel": _nivel(g("nivel")), "nivel_txt": g("nivel"),
            "punido_ate": parse_data(g("punido_ate")), "punido_ate_txt": g("punido_ate"),
            "visivel_ate": parse_data(g("visivel_ate")), "visivel_ate_txt": g("visivel_ate"),
            "aplicado_em": g("aplicado_em"), "aplicado_em_data": parse_data(g("aplicado_em")),
        })
    return saida


def classificar_obs(texto):
    """Alerta só quando o texto diz 'alerta'; qualquer outra coisa (ou dúvida) é observação."""
    return TIPO_ALERTA if re.search(r"\balerta", _norm(texto)) else TIPO_OBSERVACAO


def parse_observacoes(html):
    """Aba Observações (Data | Por | OBS) -> lista de dicts com `tipo` alerta|observacao. O texto original fica em `obs`."""
    nomes, linhas = _tabela_por_colunas(html, ("data", "por", "obs"))
    if not nomes:
        return []
    i_data, i_por, i_obs = _col(nomes, "data"), _col(nomes, "por"), _col(nomes, "obs")
    return [{"data": l[i_data], "data_dt": parse_data(l[i_data]), "por": l[i_por], "obs": l[i_obs],
             "tipo": classificar_obs(l[i_obs])} for l in linhas]


def punicoes_ativas(punicoes, hoje=None):
    """Ativa = 'visível até' no futuro (a data inteira conta: visível até hoje ainda é ativa, faltam 0 dias).
    Maior nível primeiro. Cada item ganha `faltam` (dias até 'visível até') e `diverge` (punido até != visível até)."""
    hoje = hoje or date.today()
    ativas = []
    for p in punicoes:
        v = p.get("visivel_ate")
        if v is None or v < hoje:
            continue
        ativas.append(dict(p, faltam=(v - hoje).days, diverge=bool(p.get("punido_ate") and p["punido_ate"] != v)))
    return sorted(ativas, key=lambda p: (-(p["nivel"] or 0), p["visivel_ate"]))


def _fmt(d):
    return d.strftime("%d/%m/%Y") if d else "—"


def texto_ativa(p):
    """'Punição ativa: C2 · punido até 19/10/2026 · visível até 26/10/2026 · faltam 9 dias'."""
    nivel = f"C{p['nivel']}" if p.get("nivel") else "nível não lido"
    f = p["faltam"]
    falta = "termina hoje" if f == 0 else f"falta 1 dia" if f == 1 else f"faltam {f} dias"
    return f"Punição ativa: {nivel} · punido até {_fmt(p.get('punido_ate'))} · visível até {_fmt(p.get('visivel_ate'))} · {falta}"


def explicacao_divergencia(p):
    return ("As datas divergem: considerei ativa pela data de 'visível até', porque é ela que soma na nova punição."
            if p.get("diverge") else "")


def resumo(punicoes, observacoes, hoje=None):
    """Números do selo: ativas, total de punições, alertas, última data e `reincidente` (qualquer antecedente)."""
    alertas = [o for o in observacoes if o["tipo"] == TIPO_ALERTA]
    datas = [p["aplicado_em_data"] for p in punicoes if p.get("aplicado_em_data")] + \
            [o["data_dt"] for o in alertas if o.get("data_dt")]
    return {
        "ativas": punicoes_ativas(punicoes, hoje), "n_punicoes": len(punicoes), "n_alertas": len(alertas),
        "n_obs": len(observacoes) - len(alertas), "ultima": max(datas) if datas else None,
        "reincidente": bool(punicoes or alertas),
    }


def texto_selo(r):
    if not r["reincidente"]:
        return "Sem antecedentes"
    partes = [f"{r['n_punicoes']} punição(ões)", f"{r['n_alertas']} alerta(s)"]
    ultima = f" · última em {_fmt(r['ultima'])}" if r["ultima"] else ""
    return " · ".join(partes) + ultima


class LeitorAntecedentes:
    """Leitura em segundo plano, UMA por vez, com cache por ID na sessão. Nunca trava a tela.

    `buscar(jid)` é injetado e devolve {"nick": str|None, "punicoes": [...], "observacoes": [...]} (já interpretado
    por parse_punicoes/parse_observacoes) ou levanta exceção. Sem `buscar` a leitura ainda não está conectada
    e o card diz isso, em vez de ficar carregando para sempre.
    """

    def __init__(self, buscar=None):
        self.buscar = buscar
        self._cache = {}
        self._lock = threading.Lock()

    def consultar(self, jid, entregar):
        jid = str(jid)
        if jid in self._cache:
            entregar(self._cache[jid])
            return
        if self.buscar is None:
            entregar({"erro": "a leitura das páginas do jogador ainda não está conectada nesta versão"})
            return

        def _trabalho():
            with self._lock:   # uma leitura por vez, em contexto próprio (nunca o navegador do robô)
                if jid in self._cache:
                    info = self._cache[jid]
                else:
                    try:
                        info = dict(self.buscar(jid))
                        self._cache[jid] = info
                    except Exception as e:  # rede/sessão/página: o card mostra só o ID, sem travar
                        info = {"erro": type(e).__name__, "detalhe": str(e)[:160]}   # o motivo vai para o log da tela
            try:
                entregar(info)
            except Exception:
                pass

        threading.Thread(target=_trabalho, daemon=True).start()


def linhas_historico(punicoes, observacoes):
    """Lista resumida e expansível do card (data, quem, nível/tipo, motivo ou trecho do texto original)."""
    saida = []
    for p in punicoes:
        nivel = f"C{p['nivel']}" if p["nivel"] else "?"
        saida.append(f"{p['aplicado_em'] or '—'} · por {p['por'] or '—'} · punição {nivel} · {p['motivo'] or '—'}")
    for o in observacoes:
        rotulo = "alerta" if o["tipo"] == TIPO_ALERTA else "observação"
        trecho = o["obs"] if len(o["obs"]) <= 140 else o["obs"][:137] + "…"
        saida.append(f"{o['data'] or '—'} · por {o['por'] or '—'} · {rotulo} · {trecho}")
    return saida
