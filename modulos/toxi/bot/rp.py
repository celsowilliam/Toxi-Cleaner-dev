"""Devolver RP: validação, leitura das páginas de skill-level da GC e operações via Selenium.

Spec: docs/devolver_rp_spec.md. Regras de segurança deste módulo:
- NUNCA envia nada sem `confirmado=True` (o diálogo de confirmação é da interface);
- revalida tudo antes de enviar (IDs, quantidades, motivo) e relê a página para conferir o alvo;
- só mexe nos controles da página de RP; o formulário "Custom Login" do painel nunca é tocado;
- nenhuma função aqui lê segredos; nada é logado além de IDs, quantidade e motivo.
O parser é puro (só texto HTML) e as operações recebem o `driver`, então tudo é testável sem rede.
"""
from __future__ import annotations

import html as _html
import re
import time
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

URL_BASE = "https://gamersclub.com.br/admins/skill-level"
LIMITE_PADRAO = 100          # |RP| máximo por jogador em uma operação (configurável na interface)
LIMITE_MAXIMO_ABSOLUTO = 10000   # teto duro: nenhum limite configurado passa disso
TIMEOUT_ENVIO = 25.0

# Motivos exatamente como a página oferece (valor -> rótulo). Só os que não são "" notificam o jogador.
MOTIVOS_PARTIDA: List[Tuple[str, str]] = [
    ("", "Não definido (sem notificação)"),
    ("service_instability", "Instabilidade de Serviço"),
    ("server_instability", "Instabilidade de Servidor"),
    ("cheater", "Cheater"),
    ("toxicity", "Toxicidade"),
    ("others", "Outros"),
]
MOTIVOS_JOGADOR: List[Tuple[str, str]] = MOTIVOS_PARTIDA[:5] + [
    ("tournament", "Premiação de campeonatos"),
] + MOTIVOS_PARTIDA[5:]

TIPO_DEVOLVER = "rp_devolver"
TIPO_RETIRAR = "rp_retirar"


class ErroRP(Exception):
    """Erro de operação de RP com mensagem pronta para mostrar ao usuário."""


class ErroValidacao(ErroRP):
    pass


class ErroPagina(ErroRP):
    """A página da GC não tem o que a spec descreve (alvo inexistente, layout mudou, sem sessão)."""


class ErroSessao(ErroPagina):
    """Sem login na GC."""


# ==========================================================================
# VALIDAÇÃO
# ==========================================================================
_RE_ID = re.compile(r"[0-9]{1,12}")
_RE_QTD = re.compile(r"[+-]?[0-9]{1,6}")


def validar_id(texto: Any, rotulo: str = "ID") -> int:
    """ID numérico positivo (só dígitos, até 12). Vazio, texto, decimal ou zero são recusados."""
    t = str(texto if texto is not None else "").strip()
    if not t:
        raise ErroValidacao(f"{rotulo}: informe o número.")
    if not _RE_ID.fullmatch(t):
        raise ErroValidacao(f"{rotulo}: use só números (sem espaços, sinais ou letras).")
    valor = int(t)
    if valor <= 0:
        raise ErroValidacao(f"{rotulo}: deve ser maior que zero.")
    return valor


def normalizar_limite(texto: Any) -> int:
    """Limite configurável (|RP| por jogador). Inválido cai no padrão; nunca passa do teto absoluto."""
    try:
        v = int(str(texto).strip())
    except (TypeError, ValueError):
        return LIMITE_PADRAO
    if v <= 0:
        return LIMITE_PADRAO
    return min(v, LIMITE_MAXIMO_ABSOLUTO)


def validar_quantidade(texto: Any, limite: int = LIMITE_PADRAO, rotulo: str = "Quantidade") -> int:
    """Inteiro com sinal opcional. Negativo retira, positivo devolve. Zero, vazio, decimal, texto e
    valores acima do limite (em módulo) são recusados."""
    t = str(texto if texto is not None else "").strip().replace("−", "-")  # sinal de menos Unicode
    if not t:
        raise ErroValidacao(f"{rotulo}: informe um valor.")
    if not _RE_QTD.fullmatch(t):
        raise ErroValidacao(f"{rotulo}: use um número inteiro (ex.: 12 para devolver, -12 para retirar).")
    valor = int(t)
    if valor == 0:
        raise ErroValidacao(f"{rotulo}: zero não altera nada.")
    limite = normalizar_limite(limite)
    if abs(valor) > limite:
        raise ErroValidacao(f"{rotulo}: {valor:+d} passa do limite de {limite} pontos por jogador.")
    return valor


def validar_motivo(valor: Any, motivos: Sequence[Tuple[str, str]]) -> str:
    v = "" if valor is None else str(valor)
    if v not in {m[0] for m in motivos}:
        raise ErroValidacao("Motivo inválido para esta tela.")
    return v


def rotulo_motivo(valor: str, motivos: Sequence[Tuple[str, str]] = MOTIVOS_JOGADOR) -> str:
    return next((r for v, r in motivos if v == valor), valor or "Não definido (sem notificação)")


def notifica_jogador(motivo: str) -> bool:
    """Qualquer motivo diferente de 'Não definido' notifica o jogador (página: '(sem notificação)')."""
    return bool(motivo)


def acao_de(quantidade: int) -> str:
    return "devolver" if quantidade > 0 else "retirar"


def tipo_historico(quantidade: int) -> str:
    return TIPO_DEVOLVER if quantidade > 0 else TIPO_RETIRAR


def devolucao_sugerida(pontos_na_partida: Optional[int]) -> Optional[int]:
    """Quem perdeu pontos (valor negativo) recebe o oposto; quem ganhou não tem sugestão."""
    if pontos_na_partida is None or pontos_na_partida >= 0:
        return None
    return -pontos_na_partida


# ==========================================================================
# PARSER DAS PÁGINAS (HTML renderizado)
# ==========================================================================
@dataclass
class JogadorPartida:
    id: int
    pontos: Optional[int]      # "Pontos ganhos na partida" (negativo = perdeu)
    time: str                  # "A" | "B" | ""
    indice: int                # posição da linha no formulário (0..n-1)


@dataclass
class PartidaRP:
    id: Optional[int] = None
    encontrada: bool = False
    jogadores: List[JogadorPartida] = field(default_factory=list)
    motivos: List[Tuple[str, str]] = field(default_factory=list)
    mensagem: str = ""
    tem_formulario: bool = False


@dataclass
class JogadorRP:
    id: Optional[int] = None
    encontrado: bool = False
    rating: Optional[int] = None
    level: Optional[int] = None
    calibragem: Optional[int] = None
    desafio_rp: Optional[int] = None
    freeze_rp: Optional[int] = None
    motivos: List[Tuple[str, str]] = field(default_factory=list)
    mensagem: str = ""        # texto do <h5> vermelho (retorno da página) ou "não encontrado"
    tem_formulario: bool = False


class _Coletor(HTMLParser):
    """Coleta o que interessa das duas páginas: títulos, campos, selects e o time de cada linha."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.h5: List[Tuple[str, str]] = []              # (estilo, texto)
        self.inputs: List[Dict[str, Any]] = []
        self.selects: Dict[str, List[Tuple[str, str]]] = {}
        self.forms: List[str] = []
        self.texto: List[str] = []
        self._form: Optional[str] = None
        self._h5: Optional[List[Any]] = None
        self._label: Optional[List[str]] = None
        self._select: Optional[str] = None
        self._option: Optional[List[Any]] = None
        self._time = ""
        self._title: Optional[List[str]] = None
        self.title = ""

    def handle_starttag(self, tag, attrs):
        a = {k: (v if v is not None else "") for k, v in attrs}
        if tag == "title":
            self._title = []
        elif tag == "form":
            self._form = a.get("name") or a.get("id") or f"form{len(self.forms)}"
            self.forms.append(self._form)
        elif tag == "h5":
            self._h5 = [a.get("style", ""), []]
        elif tag == "label":
            self._label = []
        elif tag == "input":
            self.inputs.append({**a, "_form": self._form, "_time": self._time})
        elif tag == "select":
            self._select = a.get("name", "")
            self.selects[self._select] = []
        elif tag == "option" and self._select is not None:
            self._option = [a.get("value", ""), []]

    def handle_endtag(self, tag):
        if tag == "title" and self._title is not None:
            self.title = "".join(self._title).strip()
            self._title = None
        elif tag == "form":
            self._form = None
        elif tag == "h5" and self._h5 is not None:
            self.h5.append((self._h5[0], re.sub(r"\s+", " ", "".join(self._h5[1])).strip()))
            self._h5 = None
        elif tag == "label" and self._label is not None:
            rotulo = re.sub(r"\s+", " ", "".join(self._label)).strip()
            m = re.match(r"(?i)^time\s+([ab])\b", rotulo)
            if m:
                self._time = m.group(1).upper()
            self._label = None
        elif tag == "option" and self._option is not None and self._select is not None:
            self.selects[self._select].append((self._option[0], re.sub(r"\s+", " ", "".join(self._option[1])).strip()))
            self._option = None
        elif tag == "select":
            self._select = None

    def handle_data(self, data):
        if self._title is not None:
            self._title.append(data)
        if self._h5 is not None:
            self._h5[1].append(data)
        if self._label is not None:
            self._label.append(data)
        if self._option is not None:
            self._option[1].append(data)
        self.texto.append(data)


def _coletar(html: str) -> _Coletor:
    c = _Coletor()
    c.feed(html or "")
    c.close()
    return c


def _int_ou_none(valor: Any) -> Optional[int]:
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return None


def _texto_pagina(c: _Coletor) -> str:
    return re.sub(r"\s+", " ", " ".join(c.texto))


def _id_do_titulo(c: _Coletor, prefixo: str) -> Optional[int]:
    for _estilo, t in c.h5:
        if prefixo.lower() in t.lower():
            m = re.search(r"#\s*([0-9]+)", t)
            if m:
                return int(m.group(1))
    return None


def parse_partida(html: str) -> PartidaRP:
    """Lê `.../partida/<id>`. `encontrada` só é True com jogadores listados e sem "não encontrado"."""
    c = _coletar(html)
    p = PartidaRP(id=_id_do_titulo(c, "Jogadores da partida"))
    p.tem_formulario = "saveRatingPointsWithMultiplePlayers" in c.forms
    p.motivos = list(c.selects.get("reason", []))
    texto = _texto_pagina(c)
    if c.title.startswith("404") or "404 - " in c.title:
        p.mensagem = "Página não encontrada (404)."
        return p
    if re.search(r"(?i)jogo n[aã]o encontrado", texto):
        p.mensagem = "Jogo não encontrado."
    linhas: List[JogadorPartida] = []
    atual: Optional[Dict[str, Any]] = None
    for inp in c.inputs:
        if inp.get("_form") != "saveRatingPointsWithMultiplePlayers":
            continue
        nome = inp.get("name", "")
        if nome == "playerId":
            atual = {"id": _int_ou_none(inp.get("value")), "pontos": None, "time": inp.get("_time", "")}
        elif nome == "ratingPoints":
            if atual and atual["id"]:
                linhas.append(JogadorPartida(id=atual["id"], pontos=atual["pontos"], time=atual["time"], indice=len(linhas)))
            atual = None
        elif atual is not None and "readonly" in inp and not nome:
            atual["pontos"] = _int_ou_none(inp.get("value"))
    p.jogadores = linhas
    p.encontrada = bool(linhas) and p.id is not None and not p.mensagem
    if not p.encontrada and not p.mensagem:
        p.mensagem = "Nenhum jogador encontrado nesta partida."
    return p


def parse_jogador(html: str) -> JogadorRP:
    c = _coletar(html)
    j = JogadorRP(id=_id_do_titulo(c, "Jogador #") or _id_do_titulo(c, "Jogador"))
    texto = _texto_pagina(c)
    j.motivos = list(c.selects.get("reason", []))
    for estilo, t in c.h5:
        if "red" in estilo.lower().replace(" ", "") and t:
            j.mensagem = t
    if re.search(r"(?i)jogador n[aã]o encontrado", texto):
        j.mensagem = j.mensagem or "Jogador não encontrado: provavelmente o mesmo não jogou nenhuma partida ainda."
        return j
    somente_leitura = [i for i in c.inputs if "readonly" in i and not i.get("name")]
    nums = [_int_ou_none(i.get("value")) for i in somente_leitura]
    if len(nums) >= 3:
        j.calibragem, j.rating, j.level = nums[0], nums[1], nums[2]
    for i in c.inputs:
        nome = i.get("name", "")
        if nome == "double_rating_points_matches_remaining":
            j.desafio_rp = _int_ou_none(i.get("value"))
        elif nome == "freeze_rating_points_matches_remaining":
            j.freeze_rp = _int_ou_none(i.get("value"))
    j.tem_formulario = any(i.get("name") == "rating_points" for i in c.inputs)
    j.encontrado = j.tem_formulario and j.rating is not None
    return j


_RE_RP_PARTIDA = re.compile(
    r"Rating Points alterados na partida:\s*(\d+)\s*-\s*\(\s*Anterior:\s*(-?\d+)\s*-\s*Atual:\s*(-?\d+)"
    r"(?:\s*-\s*Diferen[cç]a:\s*(-?\d+))?", re.I)


def partidas_devolvidas_na_pagina(html: str) -> set:
    """IDs das partidas em que a lista de atividades do jogador mostra "Rating Points alterados na partida: <id> - (Anterior..
    Atual.. Diferenca: N)" com N positivo (devolução). Retirada (negativa) não conta. Texto cru da página, sem interpretar o resto."""
    texto = _html.unescape(re.sub(r"<[^>]+>", " ", html or ""))
    texto = re.sub(r"\s+", " ", texto)
    achadas = set()
    for m in _RE_RP_PARTIDA.finditer(texto):
        antes, atual, dif = int(m.group(2)), int(m.group(3)), m.group(4)
        diferenca = int(dif) if dif is not None else atual - antes
        if diferenca > 0:
            achadas.add(int(m.group(1)))
    return achadas


JS_DESCER_PAGINA = "window.scrollTo(0, document.body.scrollHeight); return document.body.scrollHeight;"


# ==========================================================================
# OPERAÇÕES (Selenium)
# ==========================================================================
@dataclass
class ResultadoEnvio:
    estado: str                         # "confirmado" | "enviado" | "erro"
    mensagem: str = ""                  # texto devolvido pela GC (alert/h5), sem interpretar
    http: Optional[int] = None
    rating_antes: Optional[int] = None
    rating_depois: Optional[int] = None
    detalhe: str = ""

    @property
    def ok(self) -> bool:
        return self.estado in ("confirmado", "enviado")


_SEL_FORM_PARTIDA = "form[name=saveRatingPointsWithMultiplePlayers]"

JS_PREENCHER_PARTIDA = """
const f = document.querySelector('%s');
if (!f) return {erro: 'formulario'};
const campos = f.querySelectorAll('input[name=ratingPoints]');
const ids = f.querySelectorAll('input[name=playerId]');
const valores = arguments[0];
if (campos.length !== valores.length || ids.length !== valores.length) return {erro: 'linhas', linhas: campos.length};
campos.forEach((el, i) => { el.value = valores[i]; el.dispatchEvent(new Event('input', {bubbles: true})); });
const sel = f.querySelector('select[name=reason]');
if (!sel) return {erro: 'motivo'};
sel.value = arguments[1]; sel.dispatchEvent(new Event('change', {bubbles: true}));
return {ids: Array.from(ids).map(e => e.value), valores: Array.from(campos).map(e => e.value), motivo: sel.value};
""" % _SEL_FORM_PARTIDA

# Instrumenta (sem alterar o que a página envia): guarda status/corpo da requisição e captura os alert().
JS_ENVIAR_PARTIDA = """
window.__rp = {alerts: [], ajax: null};
window.alert = function (m) { window.__rp.alerts.push(String(m)); };
if (window.jQuery) {
  window.jQuery(document).one('ajaxComplete', function (ev, xhr, opts) {
    window.__rp.ajax = {status: xhr.status, url: String(opts && opts.url || ''), texto: String(xhr.responseText || '').slice(0, 500)};
  });
}
const b = document.querySelector('%s button[type=submit]');
if (!b) return false;
b.click();
return true;
""" % _SEL_FORM_PARTIDA

JS_LER_RESPOSTA_PARTIDA = "return window.__rp || null;"

JS_PREENCHER_JOGADOR = """
const f = document.querySelector('input[name=rating_points]');
if (!f) return {erro: 'campo'};
const form = f.closest('form');
f.value = arguments[0]; f.dispatchEvent(new Event('input', {bubbles: true}));
const sel = form.querySelector('select[name=reason]');
if (!sel) return {erro: 'motivo'};
sel.value = arguments[1]; sel.dispatchEvent(new Event('change', {bubbles: true}));
const t = document.getElementById('tournament_id'), m = document.getElementById('match_id');
if (t) t.value = arguments[2]; if (m) m.value = arguments[3];
return {quantidade: f.value, motivo: sel.value, torneio: t ? t.value : null, partida: m ? m.value : null,
        botao: !!form.querySelector('.btn-rating-points')};
"""

# Clique único no botão da própria página (ela desabilita o botão e envia uma vez). A marca em window
# some quando a página recarrega, o que indica que o POST voltou.
JS_ENVIAR_JOGADOR = """
window.__rp_marca = 1;
const b = document.querySelector('.btn-rating-points');
if (!b) return false;
b.click();
return true;
"""
JS_RECARREGOU = "return (window.__rp_marca === undefined) && document.readyState === 'complete';"

JS_AJAX_RP = """
const cb = arguments[arguments.length - 1];
if (!window.jQuery) { cb({ok: false, status: 0, texto: 'jQuery ausente'}); return; }
const dados = {player_id: arguments[1]};
dados[arguments[2]] = arguments[3];
window.jQuery.ajax({url: arguments[0], method: 'POST', data: dados})
  .done(function (d, s, x) { cb({ok: true, status: x.status, texto: String(x.responseText || '').slice(0, 300)}); })
  .fail(function (x) { cb({ok: false, status: x.status, texto: String(x.responseText || '').slice(0, 300)}); });
"""


class SessaoRP:
    """Operações de RP sobre um `driver` Selenium já aberto (sessão GC logada)."""

    def __init__(self, driver: Any, limite: int = LIMITE_PADRAO, esperar: Callable[[float], None] = time.sleep,
                 relogio: Callable[[], float] = time.monotonic, timeout: float = TIMEOUT_ENVIO) -> None:
        self.driver = driver
        self.limite = normalizar_limite(limite)
        self._esperar = esperar
        self._agora = relogio
        self.timeout = timeout

    # ---------- leitura (somente GET) ----------
    def _precisa_login(self) -> bool:
        url = (self.driver.current_url or "").lower()
        if any(t in url for t in ("/login", "signin", "oauth", "/auth")):
            return True
        try:
            return bool(self.driver.find_elements("css selector", "input[type='password']"))
        except Exception:
            return False

    def _abrir(self, caminho: str) -> str:
        self.driver.get(f"{URL_BASE}/{caminho}")
        self._esperar(0.8)
        if self._precisa_login():
            raise ErroSessao("Sem sessão na GC: faça o login na janela do navegador.")
        return self.driver.page_source

    def abrir_partida(self, partida_id: int) -> PartidaRP:
        return parse_partida(self._abrir(f"partida/{validar_id(partida_id, 'ID da partida')}"))

    def abrir_jogador(self, jogador_id: int) -> JogadorRP:
        return parse_jogador(self._abrir(f"jogador/{validar_id(jogador_id, 'ID do jogador')}"))

    def partidas_devolvidas(self, jogador_id: int) -> set:
        """Abre o perfil do jogador, desce até as atividades (a lista pode carregar ao rolar) e devolve os IDs das partidas
        em que ele JÁ recebeu devolução de RP. Só leitura. Qualquer falha de leitura levanta ErroPagina."""
        self._abrir(f"jogador/{validar_id(jogador_id, 'ID do jogador')}")
        altura = -1
        for _ in range(6):                                  # rola até a página parar de crescer
            try:
                nova = self.driver.execute_script(JS_DESCER_PAGINA)
            except Exception as e:
                raise ErroPagina(f"Não consegui descer até as atividades do jogador {jogador_id}.") from e
            self._esperar(0.7)
            if nova == altura:
                break
            altura = nova
        return partidas_devolvidas_na_pagina(self.driver.page_source)

    # ---------- envio ----------
    def enviar_partida(self, partida_id: int, quantidades: Dict[int, int], motivo: str, *, confirmado: bool) -> ResultadoEnvio:
        """Preenche a própria página da partida e clica 'Adicionar rating points' (envia as 10 linhas, vazias=0,
        igual ao uso manual). `quantidades` só traz quem tem valor; os outros ficam em branco."""
        if confirmado is not True:
            raise ErroRP("Envio recusado: falta a confirmação do usuário.")
        partida_id = validar_id(partida_id, "ID da partida")
        if not quantidades:
            raise ErroValidacao("Nenhum jogador com valor para enviar.")
        qtds = {validar_id(j, "ID do jogador"): validar_quantidade(q, self.limite, f"Jogador {j}") for j, q in quantidades.items()}
        motivo = validar_motivo(motivo, MOTIVOS_PARTIDA)
        pagina = self.abrir_partida(partida_id)           # relê a página: confere alvo antes de enviar
        if not pagina.encontrada or pagina.id != partida_id or not pagina.tem_formulario:
            raise ErroPagina(pagina.mensagem or "Partida não encontrada na GC.")
        presentes = {j.id for j in pagina.jogadores}
        faltando = sorted(set(qtds) - presentes)
        if faltando:
            raise ErroPagina(f"Jogador(es) {', '.join(map(str, faltando))} não estão na partida {partida_id}.")
        if motivo not in {v for v, _ in pagina.motivos}:
            raise ErroPagina("A página da partida não oferece esse motivo.")
        valores = [str(qtds[j.id]) if j.id in qtds else "" for j in pagina.jogadores]
        lido = self.driver.execute_script(JS_PREENCHER_PARTIDA, valores, motivo)
        esperados_ids = [str(j.id) for j in pagina.jogadores]
        if (not isinstance(lido, dict) or lido.get("erro") or lido.get("ids") != esperados_ids
                or lido.get("valores") != valores or lido.get("motivo") != motivo):
            raise ErroPagina("A página mudou: os campos não foram preenchidos como esperado. Nada foi enviado.")
        if not self.driver.execute_script(JS_ENVIAR_PARTIDA):
            raise ErroPagina("Botão de envio não encontrado. Nada foi enviado.")
        fim = self._agora() + self.timeout
        resposta = None
        while self._agora() < fim:
            resposta = self.driver.execute_script(JS_LER_RESPOSTA_PARTIDA)
            if isinstance(resposta, dict) and resposta.get("ajax"):
                break
            self._esperar(0.4)
        if not isinstance(resposta, dict) or not resposta.get("ajax"):
            return ResultadoEnvio("erro", detalhe="Sem resposta da GC dentro do tempo; confira o histórico antes de repetir.")
        http = resposta["ajax"].get("status")
        alertas = " | ".join(resposta.get("alerts") or [])
        mensagem = alertas or str(resposta["ajax"].get("texto", ""))
        ok = isinstance(http, int) and 200 <= http < 300
        return ResultadoEnvio("enviado" if ok else "erro", mensagem=mensagem, http=http,
                              detalhe="" if ok else f"HTTP {http}")

    def enviar_jogador(self, jogador_id: int, quantidade: int, motivo: str, torneio_id: Optional[int] = None,
                       partida_id: Optional[int] = None, *, confirmado: bool) -> ResultadoEnvio:
        if confirmado is not True:
            raise ErroRP("Envio recusado: falta a confirmação do usuário.")
        jogador_id = validar_id(jogador_id, "ID do jogador")
        quantidade = validar_quantidade(quantidade, self.limite)
        motivo = validar_motivo(motivo, MOTIVOS_JOGADOR)
        torneio = str(validar_id(torneio_id, "ID do campeonato")) if motivo == "tournament" and torneio_id not in (None, "") else ""
        partida = str(validar_id(partida_id, "ID da partida")) if motivo == "cheater" and partida_id not in (None, "") else ""
        pagina = self.abrir_jogador(jogador_id)
        if not pagina.encontrado or pagina.id != jogador_id:
            raise ErroPagina(pagina.mensagem or "Jogador não encontrado na GC.")
        if motivo not in {v for v, _ in pagina.motivos}:
            raise ErroPagina("A página do jogador não oferece esse motivo.")
        lido = self.driver.execute_script(JS_PREENCHER_JOGADOR, str(quantidade), motivo, torneio, partida)
        if (not isinstance(lido, dict) or lido.get("erro") or lido.get("quantidade") != str(quantidade)
                or lido.get("motivo") != motivo or not lido.get("botao")):
            raise ErroPagina("A página mudou: os campos não foram preenchidos como esperado. Nada foi enviado.")
        if not self.driver.execute_script(JS_ENVIAR_JOGADOR):
            raise ErroPagina("Botão de envio não encontrado. Nada foi enviado.")
        fim = self._agora() + self.timeout
        while self._agora() < fim:
            self._esperar(0.5)
            try:
                if self.driver.execute_script(JS_RECARREGOU):
                    break
            except Exception:
                continue   # navegando: o contexto antigo some por um instante
        else:
            return ResultadoEnvio("erro", rating_antes=pagina.rating,
                                  detalhe="A página não voltou dentro do tempo; confira o rating antes de repetir.")
        depois = parse_jogador(self.driver.page_source)
        esperado = (pagina.rating or 0) + quantidade if pagina.rating is not None else None
        # só confirma se a página recarregada é MESMO este jogador (rating igual de outro jogador não basta)
        confirmou = depois.id == jogador_id and depois.rating is not None and esperado is not None and depois.rating == esperado
        return ResultadoEnvio("confirmado" if confirmou else "enviado", mensagem=depois.mensagem,
                              rating_antes=pagina.rating, rating_depois=depois.rating,
                              detalhe="" if confirmou else "O rating não mudou exatamente pela quantidade enviada; confira na GC.")

    def _alterar_contador(self, jogador_id: int, valor: int, url: str, campo: str, confirmado: bool, texto_digitado: str) -> ResultadoEnvio:
        if confirmado is not True or str(texto_digitado).strip() != "confirmar":
            raise ErroRP('Operação recusada: digite "confirmar" no diálogo para prosseguir.')
        jogador_id = validar_id(jogador_id, "ID do jogador")
        try:
            valor = int(str(valor).strip())
        except ValueError:
            raise ErroValidacao("Quantidade restante: use um número inteiro.") from None
        if valor < 0 or valor > 1000:
            raise ErroValidacao("Quantidade restante: informe entre 0 e 1000.")
        pagina = self.abrir_jogador(jogador_id)
        if not pagina.encontrado or pagina.id != jogador_id:
            raise ErroPagina(pagina.mensagem or "Jogador não encontrado na GC.")
        r = self.driver.execute_async_script(JS_AJAX_RP, url, jogador_id, campo, valor)
        if not isinstance(r, dict):
            return ResultadoEnvio("erro", detalhe="Sem resposta da GC.")
        ok = bool(r.get("ok"))
        return ResultadoEnvio("enviado" if ok else "erro", mensagem=str(r.get("texto", "")), http=r.get("status"),
                              detalhe="" if ok else "A GC recusou a alteração.")

    def alterar_desafio_rp(self, jogador_id: int, valor: int, *, confirmado: bool, texto_digitado: str) -> ResultadoEnvio:
        return self._alterar_contador(jogador_id, valor, "/admins/skill-level/challenge_rp",
                                      "double_rating_points_matches_remaining", confirmado, texto_digitado)

    def alterar_freeze_rp(self, jogador_id: int, valor: int, *, confirmado: bool, texto_digitado: str) -> ResultadoEnvio:
        return self._alterar_contador(jogador_id, valor, "/admins/skill-level/freeze_rp",
                                      "freeze_rating_points_matches_remaining", confirmado, texto_digitado)


# ==========================================================================
# DUPLICIDADE NA SESSÃO
# ==========================================================================
class RegistroSessao:
    """Lembra o que já foi enviado nesta sessão para avisar sobre repetição (não impede, só avisa)."""

    def __init__(self) -> None:
        self._feitos: Dict[Tuple, float] = {}

    @staticmethod
    def chave_partida(partida_id: int, quantidades: Dict[int, int], motivo: str) -> Tuple:
        return ("partida", int(partida_id), tuple(sorted((int(j), int(q)) for j, q in quantidades.items())), motivo)

    @staticmethod
    def chave_jogador(jogador_id: int, quantidade: int, motivo: str, torneio: Any = None, partida: Any = None) -> Tuple:
        return ("jogador", int(jogador_id), int(quantidade), motivo, str(torneio or ""), str(partida or ""))

    def repetida(self, chave: Tuple) -> bool:
        return chave in self._feitos

    def marcar(self, chave: Tuple) -> None:
        self._feitos[chave] = time.time()

    def partida_ja_enviada(self, partida_id: int) -> bool:
        return any(k[0] == "partida" and k[1] == int(partida_id) for k in self._feitos)
