"""Importa os dados do Replay GC (%USERPROFILE%\\ReplayGC) para o SQLite do app (%LOCALAPPDATA%\\AppUnico).

Regras (REGRAS_SEGURANCA_APP.md e CLAUDE.md do Replay):
- A origem é só lida (open "rb"): nada é apagado, movido nem alterado.
- Idempotente: cada linha tem chave natural e um hash do conteúdo; rodar de novo não duplica.
  Mudou na origem -> atualiza; igual -> conta como "igual".
- Apaga do destino SÓ as tabelas da Partida (`partidas`, `rascunhos`), em dois casos: a pasta da partida foi apagada no Replay,
  ou a partida passou de `RETENCAO_DIAS`. O histórico (vereditos, finais, reports, banidos, quadro) nunca é apagado. Na dúvida,
  não apaga (`_apaga`).
- Dados só no PC: o banco não pode ficar sob OneDrive nem sob a pasta do repositório; nada sai do PC (sem rede neste módulo).
- Relatório e log só com contagens e códigos (regra E1): sem ID, Steam, nick, texto, caminho de pessoa.
- Não lê o vault de notas nem nada do CX (I1). Não lê IP nem senha: só os campos listados abaixo.
- Cópias `.gcbak` (DPAPI) NÃO são decifradas aqui: só contadas. Ver LEIAME.md.
"""

import csv
import datetime
import glob
import hashlib
import io
import json
import logging
import os
import re
import sqlite3
import time
from urllib.parse import urlsplit, urlunsplit

from app_unico import config

log = logging.getLogger("app_unico.partida_dados")

LIMITE_ARQUIVO = 50 * 1024 * 1024
QUIETO_S = 1.0               # só se abre arquivo que não muda há este tempo
TMP_RECENTE_S = 5.0          # `.tmp` mais velho que isto é sobra de uma queda
PRAZO_S = 3.0                # quanto se espera cada arquivo parar antes de pular (`em_uso`)
PAUSA_S = 0.15
TENTATIVAS = 6
RETENCAO_DIAS = 40           # pela data DA PARTIDA (nome da demo ou data do report); sem data, não vence
TETO_PARTIDAS = 5            # mais que isto sumido da origem de uma vez, ou mais que 1/TETO_FRACAO_DE: não apaga nada
TETO_FRACAO_DE = 5           # 20%
RAIZ_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))

ESQUEMA = """
CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS vereditos (
  semana TEXT, jogador TEXT, partida TEXT, decisao TEXT, texto TEXT, prova TEXT, quando TEXT, hash TEXT,
  PRIMARY KEY (semana, jogador, partida));
CREATE TABLE IF NOT EXISTS rascunhos (
  partida TEXT, jogador TEXT, texto TEXT, prova TEXT, nome TEXT, gc TEXT, hash TEXT,
  PRIMARY KEY (partida, jogador));
CREATE TABLE IF NOT EXISTS finais (
  semana TEXT, jogador TEXT, decisao TEXT, partidas TEXT, texto TEXT, obs TEXT, quando TEXT, hash TEXT,
  PRIMARY KEY (semana, jogador));
CREATE TABLE IF NOT EXISTS banidos (chave TEXT PRIMARY KEY, banido INTEGER, quando TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS reports (
  chave TEXT PRIMARY KEY, semana TEXT, num_planilha TEXT, id_gc TEXT, nick TEXT, partida TEXT, mapa TEXT,
  data_report TEXT, round TEXT, motivo TEXT, id_reporter TEXT, nick_reporter TEXT, url_demo TEXT, hash TEXT);
CREATE INDEX IF NOT EXISTS ix_reports_partida ON reports (partida);
CREATE TABLE IF NOT EXISTS partidas (
  partida TEXT PRIMARY KEY, titulo TEXT, mapa TEXT, falas INTEGER, jogadores TEXT, gcs TEXT,
  conferencia TEXT, tem_resumo INTEGER, hash TEXT);
CREATE TABLE IF NOT EXISTS quadro (
  tipo TEXT, ident TEXT, pessoa TEXT, fonte TEXT, estado TEXT, semana TEXT, quando TEXT,
  analisados TEXT, vereditos TEXT, hash TEXT,
  PRIMARY KEY (tipo, ident, pessoa, fonte));
-- só número da partida, data e situação: é o que impede a partida apagada ou vencida de voltar pelos reports e vereditos
CREATE TABLE IF NOT EXISTS controle (partida TEXT PRIMARY KEY, data TEXT, fora TEXT, desde TEXT);
"""

# Colunas do CSV de reports (cabeçalho real do Replay) -> coluna do banco.
COLUNAS_CSV = {
    "Semana": "semana", "Nº planilha": "num_planilha", "IDGC": "id_gc", "Nick": "nick", "idPartida": "partida",
    "Mapa": "mapa", "Data do report": "data_report", "Round": "round", "Motivo": "motivo",
    "ID do reporter": "id_reporter", "Nick do reporter": "nick_reporter", "urlDemo": "url_demo",
}


class DestinoInvalido(Exception):
    pass


def pasta_origem_padrao():
    return os.path.join(os.path.expanduser("~"), "ReplayGC")


def banco_padrao():
    """Mesma pasta de dados do app (config.pasta_dados: pasta ToxiGarga em LOCALAPPDATA), fora do OneDrive e do repositório."""
    return os.path.join(config.pasta_dados(), "partida_dados.db")


def limpa_url(texto):
    """url_demo nunca guarda token nem assinatura: sai a query, o fragmento e o usuário:senha (ex.: ?token=..., X-Amz-Signature).
    Devolve (url limpa, True se tirou algo). Texto que não é URL http(s) fica como está."""
    texto = _txt(texto).strip()
    try:
        partes = urlsplit(texto)
        if partes.scheme not in ("http", "https") or not partes.netloc:
            return texto, False
        host = partes.netloc.rsplit("@", 1)[-1]
        limpa = urlunsplit((partes.scheme, host, partes.path, "", ""))
    except ValueError:
        return "", True            # URL que nem lê: não guarda
    return limpa, limpa != texto


def _norm(p):
    return os.path.normcase(os.path.realpath(p))


def _confere_destino(banco, origem):
    """Falha fechada (C4/C5): dados de jogador não ficam em OneDrive, no repositório nem na origem."""
    b = _norm(banco)
    if "onedrive" in b:
        raise DestinoInvalido("destino_no_onedrive")
    if b.startswith(_norm(RAIZ_REPO) + os.sep):
        raise DestinoInvalido("destino_no_repositorio")
    if b.startswith(_norm(origem) + os.sep):
        raise DestinoInvalido("destino_dentro_da_origem")


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def _bytes(caminho):
    """Abre, lê tudo e FECHA. É a única abertura de arquivo da origem."""
    with open(caminho, "rb") as f:
        return f.read(LIMITE_ARQUIVO + 1)


def _gravando(caminho):
    """O Clássico está no meio de uma troca: há um `.tmp` recente ao lado."""
    try:
        return time.time() - os.stat(caminho + ".tmp").st_mtime <= TMP_RECENTE_S
    except OSError:
        return False


def _le_parado(caminho, interpretar, ruim, repetir=False):
    """(valor, None) ou (None, motivo curto). No Windows, arquivo aberto para leitura faz o `os.replace` do Replay Clássico
    falhar (acesso negado). Por isso só se abre arquivo PARADO (sem mudar há `QUIETO_S` e sem `.tmp` recente), lê-se de uma vez
    e interpreta-se com ele fechado. `repetir`: arquivo gravado por cima que cortado ainda parece inteiro (a planilha) só vale
    se duas leituras saírem iguais. Sobra a gravação que cair durante a própria leitura (milissegundos)."""
    fim, falhas, motivo = time.monotonic() + PRAZO_S, 0, "em_uso"
    while falhas < TENTATIVAS:
        try:
            st = os.stat(caminho)
            if st.st_size > LIMITE_ARQUIVO:
                return None, "arquivo_grande"
            if abs(time.time() - st.st_mtime) < QUIETO_S or _gravando(caminho):
                if time.monotonic() >= fim:          # não parou a tempo: pula, sem abrir
                    return None, "em_uso"
                time.sleep(PAUSA_S)
                continue
            dados = _bytes(caminho)
            if repetir:
                time.sleep(PAUSA_S)
                if _gravando(caminho) or _bytes(caminho) != dados:
                    falhas, motivo = falhas + 1, "em_uso"
                    continue
            depois = os.stat(caminho)
        except FileNotFoundError:
            return None, "ausente"
        except OSError:
            falhas, motivo = falhas + 1, ruim
            time.sleep(PAUSA_S)
            continue
        if (depois.st_mtime_ns, depois.st_size) != (st.st_mtime_ns, st.st_size):
            falhas, motivo = falhas + 1, "em_uso"
            continue
        if len(dados) > LIMITE_ARQUIVO:
            return None, "arquivo_grande"
        try:                                         # parado e ruim é ruim de verdade: não reabre
            return interpretar(dados), None
        except (ValueError, csv.Error, RecursionError):
            return None, ruim
    return None, motivo


def _le_json(caminho):
    """Lê só para leitura. Devolve (dados, motivo); motivo é um código curto, nunca o conteúdo."""
    return _le_parado(caminho, lambda b: json.loads(b.decode("utf-8-sig")), "json_invalido")


def _planilha(dados):
    """(cabeçalho, linhas). Planilha cortada (sem fim de linha ou com linha incompleta) não vale."""
    texto = dados.decode("utf-8-sig")
    if texto and not texto.endswith(("\n", "\r")):
        raise ValueError("planilha cortada")
    linhas = list(csv.reader(io.StringIO(texto, newline=""), delimiter=";", strict=True))
    cabecalho = linhas[0] if linhas else []
    if any(l and len(l) != len(cabecalho) for l in linhas[1:]):
        raise ValueError("linha incompleta")
    return cabecalho, [dict(zip(cabecalho, l)) for l in linhas[1:] if l]


class Relatorio:
    """Contagens por tipo. Sem IDs nem textos (E1)."""

    def __init__(self):
        self.tipos = {}
        self.avisos = []
        self.incompleta = False      # algum arquivo da origem não foi lido: a rodada não apaga nada
        self.retencao = {"dias": RETENCAO_DIAS, "apagadas": 0, "expiradas": 0, "voltaram": 0, "cancelado": [],
                         "a_apagar": 0, "a_expirar": 0}

    def _tipo(self, tipo):
        return self.tipos.setdefault(tipo, {"novos": 0, "atualizados": 0, "iguais": 0, "pulados": {}})

    def conta(self, tipo, chave):
        t = self._tipo(tipo)
        t[chave] = t.get(chave, 0) + 1

    def pula(self, tipo, motivo):
        t = self._tipo(tipo)
        t["pulados"][motivo] = t["pulados"].get(motivo, 0) + 1

    def pula_arquivo(self, tipo, motivo):
        """Arquivo inteiro não lido (diferente de uma linha ruim dentro de um arquivo lido)."""
        self.pula(tipo, motivo)
        self.incompleta = True

    def aviso(self, codigo):
        if codigo not in self.avisos:
            self.avisos.append(codigo)

    def como_dict(self):
        return {"tipos": self.tipos, "avisos": self.avisos, "retencao": self.retencao}


def _upsert(con, tabela, chaves, valores, rel, tipo):
    """Insere, atualiza se o hash mudou, ou conta como igual. `chaves` e `valores` são dicts de coluna."""
    cols = {**chaves, **valores}
    novo_hash = _hash(valores)
    cols["hash"] = novo_hash
    onde = " AND ".join(f"{c}=?" for c in chaves)
    atual = con.execute(f"SELECT hash FROM {tabela} WHERE {onde}", tuple(chaves.values())).fetchone()
    if atual is None:
        con.execute(f"INSERT INTO {tabela} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(cols.values()))
        rel.conta(tipo, "novos")
    elif atual[0] != novo_hash:
        sets = ", ".join(f"{c}=?" for c in (*valores, "hash"))
        con.execute(f"UPDATE {tabela} SET {sets} WHERE {onde}", (*valores.values(), novo_hash, *chaves.values()))
        rel.conta(tipo, "atualizados")
    else:
        rel.conta(tipo, "iguais")


def _txt(v):
    return "" if v is None else str(v)


def _importa_vereditos(con, dados, rel):
    for chave, v in dados.items():
        partes = str(chave).split("|")
        if len(partes) != 3 or not isinstance(v, dict):
            rel.pula("vereditos", "formato")
            continue
        _upsert(con, "vereditos", {"semana": partes[0], "jogador": partes[1], "partida": partes[2]},
                {"decisao": _txt(v.get("decisao")), "texto": _txt(v.get("texto")), "prova": _txt(v.get("prova")),
                 "quando": _txt(v.get("quando"))}, rel, "vereditos")


def _importa_rascunhos(con, dados, rel, fora=frozenset()):
    for chave, v in dados.items():
        partes = str(chave).split("|")
        if len(partes) != 2 or not isinstance(v, dict):
            rel.pula("rascunhos", "formato")
            continue
        if partes[0] in fora:
            rel.conta("rascunhos", "fora_do_app")
            continue
        _upsert(con, "rascunhos", {"partida": partes[0], "jogador": partes[1]},
                {"texto": _txt(v.get("texto")), "prova": _txt(v.get("prova")), "nome": _txt(v.get("nome")),
                 "gc": _txt(v.get("gc"))}, rel, "rascunhos")


def _importa_finais(con, dados, rel):
    for chave, v in dados.items():
        partes = str(chave).split("|")
        if len(partes) != 2 or not isinstance(v, dict):
            rel.pula("finais", "formato")
            continue
        _upsert(con, "finais", {"semana": partes[0], "jogador": partes[1]},
                {"decisao": _txt(v.get("decisao")),
                 "partidas": json.dumps(v.get("partidas") or [], ensure_ascii=False),
                 "texto": _txt(v.get("texto")), "obs": _txt(v.get("obs")), "quando": _txt(v.get("quando"))},
                rel, "finais")


def _importa_banidos(con, dados, rel):
    for chave, v in dados.items():
        if not isinstance(v, dict):
            rel.pula("banidos", "formato")
            continue
        _upsert(con, "banidos", {"chave": str(chave)},
                {"banido": 1 if v.get("banido") else 0, "quando": _txt(v.get("quando"))}, rel, "banidos")


def _importa_csv(con, caminho, rel):
    """partidas_report_toxi.csv: ';' e BOM. Linhas idênticas viram chaves distintas (hash + ordem)."""
    vistos = {}
    lido, motivo = _le_parado(caminho, _planilha, "ilegivel", repetir=True)
    if motivo:
        if motivo != "ausente":
            rel.pula_arquivo("reports", motivo)
        return
    cabecalho, linhas = lido
    if "idPartida" not in cabecalho:
        rel.pula_arquivo("reports", "cabecalho")
        return
    for linha in linhas:
        valores = {dest: _txt(linha.get(orig)).strip() for orig, dest in COLUNAS_CSV.items()}
        valores["url_demo"], tirou = limpa_url(valores["url_demo"])
        if tirou:
            rel.conta("reports", "urls_limpas")
        if not valores["partida"]:
            rel.pula("reports", "sem_partida")
            continue
        base = _hash(valores)
        vistos[base] = vistos.get(base, 0) + 1
        _upsert(con, "reports", {"chave": f"{base}#{vistos[base]}"}, valores, rel, "reports")


def hoje():
    """O relógio da retenção (os testes trocam)."""
    return datetime.date.today()


def _dia(ano, mes, dia):
    try:
        return datetime.date(int(ano) + (2000 if len(ano) == 2 else 0), int(mes), int(dia))
    except ValueError:
        return None


def data_do_report(texto):
    """"dd/mm/aa hh:mm" (planilha do Replay) ou com ano de 4 dígitos. None se não der para saber."""
    m = re.match(r"\s*(\d{2})/(\d{2})/(\d{4}|\d{2})(?!\d)", _txt(texto))
    return _dia(m[3], m[2], m[1]) if m else None


def data_da_demo(nome):
    """Data no nome da demo (`AAAA-MM-DD__...`)."""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})__", os.path.basename(_txt(nome)))
    return _dia(m[1], m[2], m[3]) if m else None


def _guarda_data(con, partida, data):
    """Fica a data MAIS NOVA já vista (na dúvida, a partida dura mais)."""
    if data and partida:
        con.execute("INSERT INTO controle (partida, data) VALUES (?,?) ON CONFLICT(partida) DO UPDATE SET data=excluded.data "
                    "WHERE controle.data IS NULL OR controle.data < excluded.data", (partida, data.isoformat()))


def _vencidas(con, dia):
    limite = (dia - datetime.timedelta(days=RETENCAO_DIAS)).isoformat()      # com 40 dias fica; com 41 vence
    return {r[0] for r in con.execute("SELECT partida FROM controle WHERE data IS NOT NULL AND data < ?", (limite,))}


def _pastas_de_partida(dados_dir):
    """{id: caminho} das pastas `replay_<número>...`, ou None se a pasta de dados não pôde ser listada (nunca "vazia")."""
    try:
        nomes = os.listdir(dados_dir)
    except OSError:
        return None
    return {n[len("replay_"):]: os.path.join(dados_dir, n) for n in sorted(nomes) if re.match(r"replay_[0-9]", n)}


def _importa_partidas(con, pastas, rel, dia):
    for ident, pasta in pastas.items():
        if not ident.isdigit() or not os.path.isdir(pasta):
            rel.pula("partidas", "nome")
            continue
        info, motivo = _le_json(os.path.join(pasta, "info.json"))
        if motivo == "ausente":                  # pasta sem info.json: não há o que ler (a pasta continua existindo)
            if os.path.exists(os.path.join(pasta, "data.js")):
                rel.pula("partidas", "sem_info")         # há replay e ele ficou de fora do app: isso é falta
            else:
                rel.conta("partidas", "sem_replay")      # só cache do Replay (nunca gerada): esperado, não é "pulado"
            continue
        if motivo or not isinstance(info, dict):
            rel.pula_arquivo("partidas", motivo or "formato")
            continue
        _guarda_data(con, ident, data_da_demo(info.get("demo")))
        if ident in _vencidas(con, dia):
            rel.conta("partidas", "fora_do_app")
            continue
        try:
            falas = int(info.get("falas") or 0)
        except (TypeError, ValueError):
            falas = 0
        _upsert(con, "partidas", {"partida": ident},
                {"titulo": _txt(info.get("titulo")), "mapa": _txt(info.get("mapa")), "falas": falas,
                 "jogadores": _txt(info.get("jogadores")), "gcs": _txt(info.get("gcs")),
                 "conferencia": json.dumps(info.get("conferencia") or [], ensure_ascii=False),
                 "tem_resumo": 1 if os.path.exists(os.path.join(pasta, "resumo.json")) else 0}, rel, "partidas")


def _apaga(con, dados_dir, pastas_antes, tinha, rel, dia, motivos):
    """Apagamento da rodada, dentro da mesma transação da importação. `motivos`: por que a rodada não pode apagar.

    - Apagada no Replay: partida que o app tem em `partidas` (veio de uma pasta) e cuja pasta sumiu nas DUAS listagens.
      Pasta que continua lá (limpeza da semana, "Limpa") não é apagada; linha que saiu da planilha também não.
    - Vencida: data da partida com mais de `RETENCAO_DIAS` dias.
      `tinha`: o que o app tinha ANTES desta rodada (o que entrou agora não dilui o teto).
    - Teto: vale para as sumidas que ainda NÃO venceram (a limpeza de 60 dias do Replay só alcança o que já venceu aqui).
    """
    r = rel.retencao
    agora = _pastas_de_partida(dados_dir)
    if pastas_antes is None or agora is None:
        motivos.append("pasta_dados_ausente")
    presentes = set(pastas_antes or ()) | set(agora or ())
    vencidas = _vencidas(con, dia)
    marcadas = dict(con.execute("SELECT partida, fora FROM controle WHERE fora IS NOT NULL").fetchall())

    # voltar é sempre seguro (não apaga nada): relógio consertado, report mais novo ou partida gerada de novo no Replay
    for ident, motivo in marcadas.items():
        if ident not in vencidas and (motivo == "expirada" or ident in presentes):
            con.execute("UPDATE controle SET fora=NULL, desde=NULL WHERE partida=?", (ident,))
            r["voltaram"] += 1

    no_app = {x[0] for x in con.execute("SELECT partida FROM partidas")}
    com_linha = no_app | {x[0] for x in con.execute("SELECT DISTINCT partida FROM rascunhos")}
    sumidas = no_app - presentes - vencidas if agora is not None else set()
    a_expirar = {i for i in vencidas if i not in marcadas or i in com_linha}
    if no_app - vencidas and agora is not None and not presentes:
        motivos.append("pasta_vazia")
    if len(sumidas) > TETO_PARTIDAS or len(sumidas) * TETO_FRACAO_DE > len(tinha - vencidas):
        motivos.append("teto")
    if rel.incompleta:
        motivos.append("leitura_pulada")

    if motivos:
        r.update(cancelado=sorted(set(motivos)), a_apagar=len(sumidas), a_expirar=len(a_expirar))
        if sumidas or a_expirar or "pasta_dados_ausente" in motivos:
            for m in r["cancelado"]:
                rel.aviso("nada_apagado_" + m)
        return
    for motivo, idents, contador in (("apagada", sumidas, "apagadas"), ("expirada", a_expirar, "expiradas")):
        for ident in sorted(idents):
            con.execute("DELETE FROM partidas WHERE partida=?", (ident,))
            con.execute("DELETE FROM rascunhos WHERE partida=?", (ident,))
            con.execute("INSERT INTO controle (partida, fora, desde) VALUES (?,?,?) ON CONFLICT(partida) DO UPDATE SET "
                        "fora=excluded.fora, desde=excluded.desde", (ident, motivo, dia.isoformat()))
            r[contador] += 1


def _importa_quadro(con, pasta_itens, fonte, rel):
    tipo_rel = "quadro_" + fonte
    for arq in sorted(glob.glob(os.path.join(glob.escape(pasta_itens), "*.json"))):
        d, motivo = _le_json(arq)
        if motivo or not isinstance(d, dict) or d.get("tipo") not in ("partida", "semana") or "id" not in d:
            rel.pula_arquivo(tipo_rel, motivo or "formato")
            continue
        _upsert(con, "quadro", {"tipo": d["tipo"], "ident": str(d["id"]), "pessoa": _txt(d.get("pessoa")), "fonte": fonte},
                {"estado": _txt(d.get("estado")), "semana": _txt(d.get("semana")), "quando": _txt(d.get("quando")),
                 "analisados": json.dumps(sorted(map(str, d.get("analisados") or [])), ensure_ascii=False),
                 "vereditos": json.dumps(d.get("vereditos") or {}, sort_keys=True, ensure_ascii=False)}, rel, tipo_rel)


def _importa_perfil(con, caminho, rel):
    d, motivo = _le_json(caminho)
    if motivo == "ausente":
        return
    if motivo or not isinstance(d, dict):
        rel.pula_arquivo("perfil", motivo or "formato")
        return
    for campo in ("nome", "nick"):
        valor = _txt(d.get(campo))[:40]
        atual = con.execute("SELECT valor FROM meta WHERE chave=?", ("staff_" + campo,)).fetchone()
        if atual is None:
            con.execute("INSERT INTO meta VALUES (?,?)", ("staff_" + campo, valor))
            rel.conta("perfil", "novos")
        elif atual[0] != valor:
            con.execute("UPDATE meta SET valor=? WHERE chave=?", (valor, "staff_" + campo))
            rel.conta("perfil", "atualizados")
        else:
            rel.conta("perfil", "iguais")


def _importa_arquivo(con, dados_dir, nome, funcao, tipo, rel, motivos, **extra):
    dados, motivo = _le_json(os.path.join(dados_dir, nome))
    if motivo == "ausente":
        if con.execute(f"SELECT 1 FROM {tipo} LIMIT 1").fetchone():      # já importamos dele e agora não está: origem suspeita
            motivos.append("arquivo_sumiu")
        return
    if motivo or not isinstance(dados, dict):
        rel.pula_arquivo(tipo, motivo or "formato")
        return
    funcao(con, dados, rel, **extra)


def importar(origem=None, banco=None, pasta_quadro_drive=None, relogio=None):
    """Importa tudo e aplica a retenção. `origem` = pasta ReplayGC (com dados/, registro/, copias/). Devolve o relatório (dict).
    `pasta_quadro_drive`: pasta "Replay GC Time" já aberta pelo Replay (opcional; só lida). `relogio`: devolve a data de hoje."""
    origem = origem or pasta_origem_padrao()
    banco = banco or banco_padrao()
    _confere_destino(banco, origem)
    dados_dir = os.path.join(origem, "dados")
    rel = Relatorio()
    if not os.path.isdir(origem):
        rel.aviso("origem_ausente")
        rel.retencao["cancelado"] = ["origem_ausente"]
        log.info("importação: origem ausente, nada importado nem apagado")
        return {**rel.como_dict(), "banco": None}
    os.makedirs(os.path.dirname(banco), exist_ok=True)
    con = sqlite3.connect(banco, timeout=10, isolation_level=None)       # transação aberta e fechada à mão
    try:
        con.execute("PRAGMA busy_timeout=10000")
        con.execute("PRAGMA secure_delete=ON")                           # o apagado é zerado no arquivo
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(ESQUEMA)
        con.execute("BEGIN IMMEDIATE")      # uma transação (importar e apagar): ou entra tudo ou nada
        try:
            dia = (relogio or hoje)()
            motivos = []
            for nome, funcao, tipo in (("vereditos_report.json", _importa_vereditos, "vereditos"),
                                       ("finais_report.json", _importa_finais, "finais"),
                                       ("status_report.json", _importa_banidos, "banidos")):
                _importa_arquivo(con, dados_dir, nome, funcao, tipo, rel, motivos)
            planilha = os.path.join(dados_dir, "partidas_report_toxi.csv")
            _importa_csv(con, planilha, rel)
            if not os.path.isfile(planilha):
                motivos.append("planilha_ausente")
            for partida, texto in con.execute("SELECT partida, data_report FROM reports").fetchall():
                _guarda_data(con, partida, data_do_report(texto))
            pastas = _pastas_de_partida(dados_dir)
            tinha = {r[0] for r in con.execute("SELECT partida FROM partidas")}
            _importa_partidas(con, pastas or {}, rel, dia)
            # o rascunho de partida vencida, ou apagada e ainda sem pasta, não volta
            fora = _vencidas(con, dia) | {r[0] for r in con.execute("SELECT partida FROM controle WHERE fora='apagada'")
                                          if r[0] not in (pastas or {})}
            _importa_arquivo(con, dados_dir, "rascunhos_report.json", _importa_rascunhos, "rascunhos", rel, motivos, fora=fora)
            itens_local = os.path.join(origem, "registro", "itens")
            if os.path.isdir(itens_local):
                _importa_quadro(con, itens_local, "local", rel)
            if pasta_quadro_drive and os.path.isdir(os.path.join(pasta_quadro_drive, "itens")):
                _importa_quadro(con, os.path.join(pasta_quadro_drive, "itens"), "drive", rel)
            _importa_perfil(con, os.path.join(origem, "perfil.json"), rel)
            copias = glob.glob(os.path.join(glob.escape(os.path.join(origem, "copias")), "*.gcbak"))
            if copias:     # só a existência; ver LEIAME.md para ler
                rel.tipos["copias_cifradas"] = {"arquivos": len(copias), "lidos": 0}
                rel.aviso("copias_dpapi_nao_lidas")
            _apaga(con, dados_dir, pastas, tinha, rel, dia, motivos)
            con.execute("INSERT OR REPLACE INTO meta VALUES ('ultima_importacao', ?)", (time.strftime("%Y-%m-%d %H:%M:%S"),))
            con.execute("COMMIT")
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        if con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:    # alguém lendo: a próxima rodada esvazia o -wal
            rel.aviso("wal_nao_truncado")
    finally:
        con.close()
    log.info("importação concluída: %s", {k: {c: v for c, v in t.items() if c != "pulados"} for k, t in rel.tipos.items()})
    log.info("retenção: %s", rel.retencao)
    return {**rel.como_dict(), "banco": os.path.basename(banco)}
