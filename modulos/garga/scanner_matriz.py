"""Matriz de comparação do Scanner (funções puras, sem Flet).

Cada linha é UM identificador (um Windows, um hardware ou um nome de PC) e cada coluna é uma conta. A linha fica
"batendo" quando duas ou mais contas usaram o mesmo identificador; a célula traz a ÚLTIMA vez que aquela conta usou.
Por padrão as linhas vêm do uso mais recente para o mais antigo. Valores genéricos de fábrica (UUID padrão, serial zerado, "Default string")
aparecem, mas nunca contam como vínculo: batem em PCs que não têm nada a ver um com o outro.
"""
import re
from dataclasses import dataclass, field
from datetime import datetime

SEM = "Não encontrado"

FILTROS = (("windows", "Windows"), ("hardware", "Hardware"), ("pc", "Nome do PC"), ("voz", "Voz"))
FILTROS_CHAVES = tuple(k for k, _ in FILTROS)
# ordem de importância na hora de comparar PCs (o que mais identifica uma máquina vem antes)
TIPOS_HARDWARE = ("SYSTEM UUID", "MOTHERBOARD", "TPM EK SHA256", "HDD", "RAM", "MAC", "MODEM MAC", "MONITOR",
                  "ANTI-SPOOFER", "GPU")
ROTULOS_TIPO = {"SYSTEM UUID": "UUID", "MOTHERBOARD": "Placa-mãe", "TPM EK SHA256": "TPM", "HDD": "Disco", "RAM": "RAM",
                "MAC": "MAC", "MODEM MAC": "MAC do modem", "MONITOR": "Monitor", "ANTI-SPOOFER": "Anti-spoofer",
                "GPU": "GPU", "WINDOWS": "Windows", "PC": "PC", "IP": "IP"}

_FORMATOS = ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%Y-%m-%d")
_SERIAIS_LIXO = {"", "DEFAULT STRING", "TO BE FILLED BY O.E.M.", "TO BE FILLED BY OEM", "NONE", "N/A", "NA", "UNKNOWN",
                 "NOT SPECIFIED", "SYSTEM SERIAL NUMBER", "0", "SERIAL", "123456789", "0123456789", "9876543210"}
_PCS_GENERICOS = {"PC", "USER-PC", "ADMIN-PC", "DESKTOP", "COMPUTER", "WINDOWS", "HOME-PC", "USUARIO-PC", "USER",
                  "ADMIN", "MYPC", "MEU-PC", "GAMER", "PC-GAMER"}


def parse_data(texto):
    texto = str(texto or "").strip()
    for fmt in _FORMATOS:
        for n in (len(texto), 19, 16, 10):
            try:
                return datetime.strptime(texto[:n], fmt)
            except ValueError:
                pass
    return None


def _repetitivo(texto):
    """Serial "vazio": só zeros/F, um caractere repetido, ou zeros com 1–2 dígitos no fim (0000_0000_0000_0002)."""
    t = re.sub(r"[^0-9A-Z]", "", texto.upper())
    if len(t) < 4 or len(set(t)) <= 1:
        return True
    return len(t) >= 8 and len(t.lstrip("0")) <= 2


def valor_generico(tipo, valor):
    """True quando o identificador é um padrão de fábrica que aparece em PCs sem relação (não serve de vínculo)."""
    v = str(valor or "").strip().upper()
    if not v:
        return True
    if tipo == "SYSTEM UUID":
        hexa = re.sub(r"[^0-9A-F]", "", v)
        return len(hexa) < 16 or hexa.count("0") >= 18 or len(set(hexa)) <= 2
    if tipo in ("RAM", "MOTHERBOARD"):
        m = re.search(r"SERIAL:\s*([^,)]*)", v)
        serial = (m.group(1) if m else "").strip()
        return serial in _SERIAIS_LIXO or _repetitivo(serial)
    if tipo in ("MONITOR", "HDD"):
        return _repetitivo(v.split(" ")[0])
    if tipo in ("MAC", "MODEM MAC"):
        return _repetitivo(v)
    if tipo == "PC":
        # "PC35", "MAQUINA-02": máquina numerada de LAN house; bater nisso é só ter jogado no mesmo lugar
        lan = re.fullmatch(r"(PC|MAQUINA|MAQ|LAN|ESTACAO|CPU|COMPUTADOR)[-_ ]?\d{1,3}", v)
        return v in _PCS_GENERICOS or len(v) < 3 or lan is not None
    return False


@dataclass
class Celula:
    primeiro: datetime = None
    ultimo: datetime = None
    detalhe: str = ""          # dica (ex.: CPU/GPU do PC)

    @property
    def ultima(self):
        """Última vez que a conta usou (sem a última utilização registrada, vale a primeira)."""
        return self.ultimo or self.primeiro


@dataclass
class Linha:
    tipo: str
    valor: str
    celulas: dict = field(default_factory=dict)   # índice da conta -> Celula
    generica: bool = False

    @property
    def contas(self):
        return len(self.celulas)

    @property
    def bate(self):
        return self.contas >= 2 and not self.generica

    @property
    def mais_antiga(self):
        datas = [c.primeiro for c in self.celulas.values() if c.primeiro]
        return min(datas) if datas else None

    @property
    def mais_recente(self):
        datas = [c.ultima for c in self.celulas.values() if c.ultima]
        return max(datas) if datas else None


def chave_conta(p):
    return p.get("steam_id") if p.get("steam_id") not in (None, "", SEM) else p.get("gc_id")


def _criacao(p):
    dt = parse_data(p.get("criado_em"))
    if dt:
        return dt
    datas = [parse_data(h.get("primeiro")) for h in (p.get("emac") or {}).get("hwids", [])]
    datas = [d for d in datas if d]
    return min(datas) if datas else datetime(2100, 1, 1)


def unificar(resultados):
    """Uma coluna por conta (a mesma conta lida pelo ID da GC e pelo Steam vira uma só), da mais antiga para a mais nova."""
    contas, por_id = [], {}
    for p in resultados:
        ids = [i for i in (p.get("steam_id"), p.get("gc_id")) if i not in (None, "", SEM)]
        existente = next((por_id[i] for i in ids if i in por_id), None)
        if existente is None:
            existente = dict(p)
            contas.append(existente)
        else:
            for k, v in p.items():   # completa o que faltava, sem apagar o que já tinha
                if existente.get(k) in (None, "", "-", SEM, {}, []) and v not in (None, "", "-", SEM):
                    existente[k] = v
        for i in ids:
            por_id[i] = existente
    return sorted(contas, key=_criacao)


def _registros(p, filtro):
    """[(tipo, valor, primeiro, ultimo, detalhe)] da conta para o filtro."""
    emac = p.get("emac") or {}
    if filtro in ("windows", "hardware"):
        quer = (lambda t: t == "WINDOWS") if filtro == "windows" else (lambda t: t != "WINDOWS")
        if emac.get("hwids"):
            return [(h["tipo"], h["valor"].strip().upper(), parse_data(h.get("primeiro")), parse_data(h.get("ultimo")), "")
                    for h in emac["hwids"] if quer(h["tipo"])]
        # resultado antigo (sem a leitura completa do EMAC): só tipo, valor e a primeira data
        return [(t, v, parse_data(p.get("hw_dates", {}).get(v)), None, "")
                for t, vals in (p.get("hw") or {}).items() if quer(t) and t not in ("HOSTNAME",) for v in vals]
    if filtro == "pc":
        grupos = {}
        for pc in emac.get("pcs", []):
            nome = (pc.get("nome") or "").strip().upper()
            if not nome:
                continue
            dt = parse_data(pc.get("data"))
            g = grupos.setdefault(nome, {"datas": [], "maquinas": []})
            if dt:
                g["datas"].append(dt)
            maquina = " · ".join(x for x in (pc.get("cpu"), pc.get("gpu"), f"{pc.get('ram')} MB" if pc.get("ram") else "",
                                             pc.get("windows")) if x)
            if maquina and maquina not in g["maquinas"]:
                g["maquinas"].append(maquina)
        return [("PC", nome, min(g["datas"]) if g["datas"] else None, max(g["datas"]) if g["datas"] else None,
                 "\n".join(g["maquinas"])) for nome, g in grupos.items()]
    return []


ORDENS = (("acesso", "Último acesso"), ("nome", "Nome"))
# na ordem por nome, os tipos de hardware ficam agrupados nesta sequência (todos os MAC, depois placa-mãe...)
ORDEM_NOME_TIPOS = ("MAC", "MODEM MAC", "MOTHERBOARD", "SYSTEM UUID", "TPM EK SHA256", "HDD", "RAM", "MONITOR",
                    "ANTI-SPOOFER", "GPU")


def linhas(contas, filtro, recentes_primeiro=True, ordem="acesso"):
    """Linhas do filtro. `ordem="acesso"`: do uso mais recente para o mais antigo (ou o contrário com
    `recentes_primeiro=False`). `ordem="nome"`: agrupadas por tipo (MAC, placa-mãe...) e em ordem alfabética."""
    por_chave = {}
    for idx, p in enumerate(contas):
        for tipo, valor, primeiro, ultimo, detalhe in _registros(p, filtro):
            ln = por_chave.get((tipo, valor))
            if ln is None:
                ln = por_chave[(tipo, valor)] = Linha(tipo, valor, generica=valor_generico(tipo, valor))
            cel = ln.celulas.get(idx)
            if cel is None:
                ln.celulas[idx] = Celula(primeiro, ultimo, detalhe)
            else:   # a mesma conta com o valor repetido: fica o intervalo maior
                cel.primeiro = min(d for d in (cel.primeiro, primeiro) if d) if (cel.primeiro or primeiro) else None
                cel.ultimo = max(d for d in (cel.ultimo, ultimo) if d) if (cel.ultimo or ultimo) else None
    resultado = list(por_chave.values())
    if ordem == "nome":
        pos = {t: i for i, t in enumerate(ORDEM_NOME_TIPOS)}
        return sorted(resultado, key=lambda ln: (pos.get(ln.tipo, 99), ln.valor.upper()))
    com_data = sorted((ln for ln in resultado if ln.mais_recente), key=lambda ln: ln.mais_recente,
                      reverse=recentes_primeiro)
    return com_data + [ln for ln in resultado if not ln.mais_recente]   # sem data vai para o fim


@dataclass
class LinhaVoz:
    parceiro: str                     # Steam da outra conta com voz parecida
    rotulo: str                       # nick/login se conhecido, senão o fim do Steam
    no_scan: bool                     # a outra conta também está nas contas varridas
    pares: dict = field(default_factory=dict)   # índice da conta -> par (score, smurf, categorizado, hwid, ip, data)

    @property
    def bate(self):
        return self.no_scan or len(self.pares) >= 2

    @property
    def melhor(self):
        notas = [p["score"] for p in self.pares.values() if p.get("score") is not None]
        return min(notas) if notas else 9


def linhas_voz(contas):
    """Uma linha por conta que tem voz parecida com alguma das varridas. Bate (verde) quando a outra conta também foi
    varrida ou quando duas contas varridas têm voz parecida com ela. Mais fortes primeiro."""
    indice = {p.get("steam_id"): i for i, p in enumerate(contas)}
    logins = {c["steam"]: c.get("conta", "") for p in contas for c in (p.get("emac") or {}).get("contas", [])}
    por_parceiro = {}
    for i, p in enumerate(contas):
        for par in p.get("voz") or []:
            por_parceiro.setdefault(par["parceiro"], {})[i] = par
    linhas_ = []
    for parceiro, pares in por_parceiro.items():
        no_scan = parceiro in indice
        nome = (_nick_conta(contas[indice[parceiro]]) if no_scan else logins.get(parceiro)) or f"…{parceiro[-6:]}"
        linhas_.append(LinhaVoz(parceiro, nome, no_scan, pares))
    return sorted(linhas_, key=lambda ln: (not ln.bate, ln.melhor))


def _nick_conta(p):
    return p.get("nick") if p.get("nick") not in (None, "", "-") else p.get("steam_id", "?")


def voz_resumo(p):
    """(texto, dica, confirmados): "3 pares", "nada" ou "—" (não deu para ler)."""
    voz = p.get("voz")
    if voz is None:
        return "—", None, 0
    if not voz:
        return "nada detectado", None, 0
    confirmados = sum(1 for v in voz if v.get("smurf"))
    dica = "\n".join(f"{v['parceiro']}  ·  similaridade {v['score']:.3f}" + ("  ·  smurf confirmado" if v.get("smurf") else "")
                     for v in voz[:30] if v.get("score") is not None)
    return f"{len(voz)} par" + ("es" if len(voz) > 1 else ""), dica or None, confirmados


def status_voz(par):
    """Situação do par na categorização dos staffs do EMAC."""
    if par.get("smurf"):
        return "smurf confirmado"
    return "não é smurf" if par.get("categorizado") else "aguardando"


def contagem_batem(contas):
    """Quantas linhas batem em cada filtro (vai nos botões do filtro)."""
    cont = {chave: sum(1 for ln in linhas(contas, chave) if ln.bate) for chave, _ in FILTROS if chave != "voz"}
    cont["voz"] = sum(1 for ln in linhas_voz(contas) if ln.bate)
    return cont


def vinculos(contas):
    """Pares de contas que dividem Windows, hardware (não genérico) ou nome de PC, do vínculo mais forte ao mais fraco."""
    pares = {}
    for filtro in ("windows", "hardware", "pc"):
        for ln in linhas(contas, filtro):
            if not ln.bate:
                continue
            idxs = sorted(ln.celulas)
            for a_pos, a in enumerate(idxs):
                for b in idxs[a_pos + 1:]:
                    par = pares.setdefault((a, b), {"a": a, "b": b, "windows": 0, "hardware": 0, "pcs": []})
                    if filtro == "windows":
                        par["windows"] += 1
                    elif filtro == "hardware":
                        par["hardware"] += 1
                    else:
                        par["pcs"].append(ln.valor)
    return sorted(pares.values(), key=lambda p: (-p["windows"], -len(p["pcs"]), -p["hardware"]))


def conta_steam(p):
    """Login da Steam da própria conta (coluna 'Conta' da aba Contas do EMAC), se houver."""
    proprio = p.get("steam_id")
    return next((c.get("conta", "") for c in (p.get("emac") or {}).get("contas", []) if c.get("steam") == proprio), "")


def ban_resumo(p):
    """(rótulo, data, dica) do banimento da conta; None se não está banida."""
    if not p.get("banido"):
        return None
    rotulo = p.get("motivo_ban") or "Banido"
    data = fmt_data(parse_data(p.get("ban_data"))) if p.get("ban_data") else ""
    partes = [p.get("ban_detalhe") or rotulo]
    if p.get("ban_data"):
        partes.append(f"Em {p['ban_data']}" + (f" até {p['ban_ate']}" if p.get("ban_ate") else ""))
    if p.get("ban_por"):
        partes.append(f"Por (admin GC) {p['ban_por']}")
    return rotulo, (data if data != "—" else ""), "\n".join(partes)


def resumo_ligadas(contas, hoje=None, meses=3):
    """Contas ligadas (aba "Contas" do EMAC) às contas varridas e quantas já foram lidas.

    O "grupo" são as contas varridas mais todas as que o EMAC liga a elas, sem repetir. Devolve dict: grupo, recentes
    (do grupo, com acesso nos últimos `meses` meses do calendário, como as partidas), lidas (colunas), pendentes (do
    grupo ainda não lidas), pendentes_recentes e sugestao (limite que leria todas as recentes: lidas + pendentes_recentes)."""
    hoje = hoje or datetime.now()
    mes, ano = hoje.month - (meses - 1), hoje.year
    while mes < 1:
        mes, ano = mes + 12, ano - 1
    corte = datetime(ano, mes, 1)
    lidas_ids = {p.get("steam_id") for p in contas}
    pool = {}
    for p in contas:
        for c in (p.get("emac") or {}).get("contas", []):
            if c.get("steam"):
                dt = parse_data(c.get("ultimo"))
                antigo = pool.get(c["steam"])
                if antigo is None or (dt and (antigo is False or antigo < dt)):
                    pool[c["steam"]] = dt if dt else (antigo or False)
    for p in contas:   # a própria conta conta como "acessou" no último login lido do perfil
        pool.setdefault(p.get("steam_id"), parse_data((p.get("emac") or {}).get("ultimo_login")) or False)
    recentes = {s for s, dt in pool.items() if dt and dt >= corte}
    pendentes = {s for s in pool if s not in lidas_ids}
    pend_rec = pendentes & recentes
    return {"grupo": len(pool), "recentes": len(recentes), "lidas": len(contas), "pendentes": len(pendentes),
            "pendentes_recentes": len(pend_rec), "sugestao": len(contas) + len(pend_rec), "meses": meses}


def resumo_texto(contas):
    """Texto pronto para colar (observação, relatório): as contas, o que elas dividem e a voz. Só dados, sem links de áudio."""
    linhas_ = [f"Contas analisadas: {len(contas)}"]
    for p in contas:
        ban = ban_resumo(p)
        partes = [f"GC {p.get('gc_id')}", f"Steam {p.get('steam_id')}"]
        if ban:
            partes.append(f"BANIDA {ban[0]}" + (f" em {ban[1]}" if ban[1] else ""))
        meses = partidas_ultimos_meses(p, 3)
        if meses:
            partes.append("partidas " + ", ".join(f"{m} {n}" for m, n in meses))
        linhas_.append(f"- {_nick_conta(p)}: " + " | ".join(partes))
    for filtro, titulo in (("windows", "Windows em comum"), ("hardware", "Hardware em comum"), ("pc", "Nome de PC em comum")):
        batem = [ln for ln in linhas(contas, filtro) if ln.bate]
        if not batem:
            continue
        linhas_.append("")
        linhas_.append(titulo + ":")
        for ln in batem[:40]:
            quem = ", ".join(f"{_nick_conta(contas[i])} ({fmt_data(c.ultima)})" for i, c in sorted(ln.celulas.items()))
            linhas_.append(f"- {ROTULOS_TIPO.get(ln.tipo, ln.tipo) if filtro == 'hardware' else ''} {curto(ln.tipo, ln.valor)}: {quem}".replace("-  ", "- "))
    voz = [ln for ln in linhas_voz(contas) if ln.bate]
    if voz:
        linhas_.append("")
        linhas_.append("Voz parecida (EMAC):")
        for ln in voz:
            quem = ", ".join(f"{_nick_conta(contas[i])} {p['score']:.3f} ({status_voz(p)})" for i, p in sorted(ln.pares.items())
                             if p.get("score") is not None)
            linhas_.append(f"- {ln.rotulo}: {quem}")
    return "\n".join(linhas_)


def fmt_data(dt):
    return dt.strftime("%d/%m/%Y") if dt else "—"


def encurtar(valor, inicio=10, fim=8):
    """ID longo em uma linha legível: começo…fim (o valor inteiro fica na dica e pode ser copiado)."""
    valor = str(valor or "")
    return valor if len(valor) <= inicio + fim + 1 else f"{valor[:inicio]}…{valor[-fim:]}"


def partidas_por_mes(p):
    """[(MM/AAAA, quantidade)] das partidas do perfil admin ("10/2026 - 7 partidas jogadas")."""
    saida = []
    for texto in p.get("partidas_lista") or []:
        m = re.search(r"(\d{2}/\d{4})\D+(\d+)", str(texto))
        if m:
            saida.append((m.group(1), int(m.group(2))))
    return saida


def curto(tipo, valor):
    """Identificador reduzido para ler de relance (o valor inteiro fica na dica): Windows = metade do código."""
    v = str(valor or "").strip()
    if tipo == "WINDOWS":
        return v[:max(len(v) // 2, 6)].upper()           # metade do código: dá para reconhecer sem ocupar a linha toda
    if tipo in ("RAM", "MOTHERBOARD"):
        m = re.search(r"SERIAL:\s*([^,)]*)", v.upper())
        marca = v.split("@")[0].split("(")[0].strip()
        if m and m.group(1).strip():
            return f"{marca[:26]} · {m.group(1).strip()[:12]}"
    if tipo in ("MAC", "MODEM MAC", "PC"):
        return v
    return v if len(v) <= 34 else v[:32] + "…"


MESES_ABREV = ("Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez")


def partidas_ultimos_meses(p, n=3, hoje=None):
    """[(rótulo, partidas)] dos `n` últimos meses do calendário (0 quando o mês não aparece); [] se a lista não veio."""
    por_mes = dict(partidas_por_mes(p))
    if not por_mes:
        return []
    hoje = hoje or datetime.now()
    saida, ano, mes = [], hoje.year, hoje.month
    for _ in range(n):
        saida.append((f"{MESES_ABREV[mes - 1]}/{str(ano)[2:]}", por_mes.get(f"{mes:02d}/{ano}", 0)))
        mes -= 1
        if mes == 0:
            mes, ano = 12, ano - 1
    return saida
