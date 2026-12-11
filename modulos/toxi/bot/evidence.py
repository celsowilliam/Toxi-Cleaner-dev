"""
Decide se o campo "Provas" de um report é:
  - "invalido"  -> sem link nenhum, ou só link(s) da blacklist (ex: só link
                   da partida/perfil da própria GamersClub, ou google.com)
  - "valido"    -> tem pelo menos um link de domínio conhecido de vídeo/print/áudio
  - "ambiguo"   -> tem link(s), mas nenhum bate com whitelist nem blacklist
                   (nesse caso o bot NUNCA decide sozinho, sempre pula o report
                   e marca para revisão manual)

Importante: a regra é sobre o texto do campo "Provas", não sobre o campo
"Link da Partida" (que é outro campo, separado, e nunca conta como prova).
"""
import ipaddress
import re
from urllib.parse import parse_qsl, unquote, urlsplit

from modulos.toxi import analise_report

URL_REGEX = re.compile(r"https?://[^\s)\]\"'>]+", re.IGNORECASE)


def extrair_links(texto_provas: str):
    if not texto_provas:
        return []
    return URL_REGEX.findall(texto_provas)


RE_DEMO = re.compile(r"\bdemos?\b|\.dem\b|demos\.gamersclub", re.IGNORECASE)


RE_DEMO = re.compile(r"\bdemos?\b|\.dem\b|demos\.gamersclub", re.IGNORECASE)


# --- regra de links do app novo (Celso, 07/12; decisão 24). O Clássico segue em `classificar_provas`. ---
# "perigoso" grava e notifica sozinho: só o que é certo. O resto que cheira mal é "suspeito": revisão manual, sem
# notificar. O app só abre o confiável.
# sites conhecidos de print/vídeo: o domínio (e subdomínios), nunca "aparece em algum lugar do endereço"
CONFIAVEIS = ("youtube.com", "youtu.be", "drive.google.com", "docs.google.com", "imgur.com", "medal.tv", "streamable.com",
              "twitch.tv", "gyazo.com", "prnt.sc", "prntscr.com", "lightshot.com", "tiktok.com", "steamcommunity.com",
              "steampowered.com", "steamusercontent.com", "discord.com", "discord.gg", "discordapp.com", "discordapp.net")
ESPIOES = ("grabify.link", "iplogger.org", "iplogger.com")      # só servem para pegar o IP de quem abre
ENCURTADORES = ("bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "v.gd", "cutt.ly", "rebrand.ly", "shorturl.at", "ow.ly",
                "tiny.cc", "rb.gy", "t.ly", "s.id", "encurtador.com.br", "abre.ai", "shorte.st", "adf.ly")   # gente honesta usa
# domínios verdadeiros com uma marca no nome: não são imitação
OFICIAIS = ("s.team", "discord.co", "gamersclub.com", "steamstatic.com", "steamdb.info", "steamrep.com", "steamid.io", "discord.media", "discord.js.org",
            "gamersclub.com.br", "gamersclub.gg", "google.com", "google.com.br", "googleusercontent.com", "goo.gle")
# imitação certa (perigoso): o nome do domínio É a marca (Steam, Gamers Club, Discord) fora do domínio verdadeiro
MARCAS_CERTAS = ("steamcommunity", "steampowered", "gamersclub", "discord", "discordapp")
# imitação possível (suspeito)
MARCAS = ("steam", "stearn", "gamersclub", "gamerclub", "gamesclub", "discord", "discrod", "dlscord", "youtube", "yout",
          "google", "imgur", "lightshot", "twitch", "medal")
RE_EXECUTAVEL = re.compile(r"\.(exe|msi|bat|cmd|scr|ps1|vbs|jar|lnk|apk|hta)$", re.IGNORECASE)
RE_PACOTE = re.compile(r"\.(zip|rar|7z|tar|gz|iso|js)$", re.IGNORECASE)
RE_ENDERECO = re.compile(r"^\s*((https?:)?[/\\]{2}|[a-z0-9-]+(\.[a-z0-9-]+)+[/?])", re.IGNORECASE)
REPASSES = ("/redirect", "/linkfilter", "/url", "/away", "/out")


def _do(host: str, dominios) -> bool:
    return any(host == d or host.endswith("." + d) for d in dominios)


def _partes(link: str):
    link = link.strip().rstrip(".,;")
    if not re.match(r"https?://", link, re.IGNORECASE):
        link = "https://" + link.lstrip("/")
    # o navegador trata "\" como "/": sem isto "https://mal.com\@youtube.com" pareceria YouTube
    u = urlsplit(link.replace("\\", "/"))
    return u, (u.hostname or "").rstrip(".").lower()


def _desfarce(nome: str) -> str:
    return nome.replace("0", "o").replace("1", "l").replace("3", "e").replace("rn", "m").replace("vv", "w")


def _nome_do_dominio(host: str) -> str:
    partes = host.split(".")
    if len(partes) > 2 and len(partes[-1]) == 2 and partes[-2] in ("com", "net", "org", "co"):
        return partes[-3]
    return partes[-2] if len(partes) > 1 else partes[0]


def _imita_com_certeza(host: str) -> bool:
    nome = _nome_do_dominio(host)
    if nome.replace("-", "") in MARCAS_CERTAS or _desfarce(nome.replace("-", "")) in MARCAS_CERTAS:
        return True
    return any(p != _desfarce(p) and _desfarce(p) in MARCAS_CERTAS + ("steam",) for p in nome.split("-"))


def classe_link(link: str, whitelist_dominios=()) -> str:
    """"perigoso", "suspeito", "confiavel" ou "desconhecido"."""
    try:
        u, host = _partes(link)
    except ValueError:
        return "suspeito"
    if not host:
        return "suspeito"
    if "\\" in link or "@" in u.netloc or "%" in host or not host.isascii() or any(p.startswith("xn--") for p in host.split(".")):
        return "perigoso"
    try:
        ipaddress.ip_address(host)
        return "perigoso"
    except ValueError:
        if re.fullmatch(r"(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+))*", host):     # IP escrito de outro jeito
            return "perigoso"
    if _do(host, ESPIOES):
        return "perigoso"
    if _do(host, ENCURTADORES):
        return "suspeito"
    confiavel = _do(host, CONFIAVEIS + tuple(d.lower() for d in whitelist_dominios))
    valores = [v for _, v in parse_qsl(u.query)]
    nomes = [re.split(r"[;?#]", unquote(unquote(x)))[0].rstrip("/. ") for x in [u.path, *valores]]
    if any(RE_EXECUTAVEL.search(n) for n in nomes):
        return "suspeito" if confiavel else "perigoso"
    if any(RE_PACOTE.search(n) for n in nomes):
        return "suspeito"
    # site que repassa para outro endereço (youtube.com/redirect, linkfilter da Steam): não vale pelo nome do site
    if u.path.rstrip("/").lower().endswith(REPASSES) or any(
            RE_ENDERECO.match(unquote(v)) and not _do(_partes_seguras(unquote(v)), CONFIAVEIS) for v in valores):
        return "suspeito"
    if confiavel:
        return "confiavel"
    if _do(host, OFICIAIS):
        return "desconhecido"
    if _imita_com_certeza(host):
        return "perigoso"
    nome = _desfarce(host.replace("-", "").replace(".", ""))
    return "suspeito" if any(m in nome for m in MARCAS) else "desconhecido"


def _partes_seguras(link: str) -> str:
    try:
        u, host = _partes(link.strip())
    except ValueError:
        return ""
    return "" if "@" in u.netloc else host


def _e_da_gamersclub(link: str) -> bool:
    try:
        _, host = _partes(link)
    except ValueError:
        return False
    return _do(host, ("gamersclub.com.br", "gamersclub.com", "gamersclub.gg"))


def classificar_links(texto_provas: str, whitelist_dominios, blacklist_padroes):
    """Só perigoso (ou perigoso e não-prova): inválido. Qualquer mistura com perigoso, e qualquer suspeito ou
    desconhecido sem confiável: revisão. Confiável sem nada suspeito: válido. Sem link ou só não-prova: inválido.
    Os links são os MESMOS que a tela mostra, com ou sem https://."""
    links = analise_report.extrair_links(texto_provas)
    if not links:
        return {"status": "invalido", "motivo": "Nenhum link encontrado no campo Provas.", "links": []}
    tipos = set()
    for link in links:
        classe = classe_link(link, whitelist_dominios)
        if classe == "desconhecido" and (any(p.lower() in link.lower() for p in blacklist_padroes) or _e_da_gamersclub(link)):
            classe = "nao_prova"          # demo e link da própria GC (partida, perfil, busca) não são prova (Celso, 10/12)
        tipos.add(classe)
    if "perigoso" in tipos and tipos <= {"perigoso", "nao_prova"}:
        status, motivo = "invalido", "Link perigoso no campo Provas. Não abra."
    elif "perigoso" in tipos or "suspeito" in tipos:
        status, motivo = "ambiguo", "Há link perigoso ou suspeito. Não abra; revise."
    elif "confiavel" in tipos:
        status, motivo = "valido", "Contém link de evidência reconhecido."
    elif "desconhecido" in tipos:
        status, motivo = "ambiguo", "Link de site desconhecido. Revisão manual necessária."
    else:
        status, motivo = "invalido", "Todos os links encontrados são apenas link de partida/perfil/busca, não prova real."
    return {"status": status, "motivo": motivo, "links": links}


def sem_prova_ou_so_demo(texto_provas: str, whitelist_dominios, blacklist_padroes) -> bool:
    """Decisões 23 e 24: Inválido assim em antijogo/toxicidade notifica: DEMO, sem link válido ou só link perigoso. Em
    dúvida (revisão manual) nunca notifica."""
    status = classificar_links(texto_provas, whitelist_dominios, blacklist_padroes)["status"]
    return status == "invalido" or status == "valido" and bool(RE_DEMO.search(texto_provas or ""))


def classificar_provas(texto_provas: str, whitelist_dominios, blacklist_padroes):
    links = extrair_links(texto_provas)

    if not links:
        return {"status": "invalido", "motivo": "Nenhum link encontrado no campo Provas.", "links": []}

    tem_link_whitelist = False
    tem_link_desconhecido = False
    detalhes = []

    for link in links:
        link_lower = link.lower()

        eh_blacklist = any(padrao.lower() in link_lower for padrao in blacklist_padroes)
        eh_whitelist = any(dominio.lower() in link_lower for dominio in whitelist_dominios)

        if eh_whitelist:
            tem_link_whitelist = True
            detalhes.append(f"{link} -> reconhecido como prova válida")
        elif eh_blacklist:
            detalhes.append(f"{link} -> reconhecido como não-prova (blacklist)")
        else:
            tem_link_desconhecido = True
            detalhes.append(f"{link} -> domínio desconhecido, precisa revisão manual")

    if tem_link_whitelist:
        return {
            "status": "valido",
            "motivo": "Contém link de evidência reconhecido.",
            "links": links,
            "detalhes": detalhes,
        }

    if tem_link_desconhecido:
        return {
            "status": "ambiguo",
            "motivo": "Contém link(s) em domínio não configurado. Revisão manual necessária.",
            "links": links,
            "detalhes": detalhes,
        }

    # todos os links encontrados batem com a blacklist
    return {
        "status": "invalido",
        "motivo": "Todos os links encontrados são apenas link de partida/perfil/busca, não prova real.",
        "links": links,
        "detalhes": detalhes,
    }


# 10/12: racismo sem link/prova não é invalidado na limpeza: passa como válido, sem marcar nada e sem notificar, e vai
# para a checagem manual do staff. Palavras inteiras (sem pegar "preto" dentro de outra palavra). A lista é do Celso aprovar.
_LEET = str.maketrans({"4": "a", "3": "e", "1": "i", "0": "o", "5": "s", "@": "a", "$": "s"})
# Lista aprovada pelo Celso (11/12). Palavras inteiras, sem acento nem maiúscula, com número no lugar de letra (m4c4c0).
# Falso positivo só custa uma olhada a mais: o report passa como válido e vai para a checagem manual.
_PALAVRAS_RACISMO = (
    r"racis(?:mo|ta|tas|tices?)", r"racial", r"preconceito\s+racial",
    r"macac[oa]s?", r"gorilas?", r"volta\s+pra\s+(?:selva|africa|senzala)", r"senzala", r"monkey",
    r"pret[oa]s?", r"pretinh[oa]s?", r"negr[oa]s?", r"neg[aã]o", r"negona", r"neguinh[oa]s?",
    r"crioul[oa]s?", r"criol[oa]s?", r"escravo", r"escrava", r"feitor", r"capitao\s+do\s+mato",
    r"nigg(?:er|a|as|ers)", r"n[-\s]?word", r"nword",
    r"japa", r"bugre", r"indi[oa]\s+de\s+merda", r"judeu", r"nordestin[oa]s?", r"paraiba",
)
RE_RACISMO = re.compile(r"\b(?:" + "|".join(_PALAVRAS_RACISMO) + r")\b", re.IGNORECASE)


def _sem_acento(texto: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def tem_palavra_de_racismo(descricao: str) -> bool:
    texto = _sem_acento(descricao or "").lower()
    return bool(RE_RACISMO.search(texto) or RE_RACISMO.search(texto.translate(_LEET)))


def racismo_sem_prova(descricao: str, texto_provas: str) -> bool:
    """Descrição com palavra de racismo e prova sem nenhum link de verdade (vazia ou só a palavra demo)."""
    if not tem_palavra_de_racismo(descricao):
        return False
    return not extrair_links(texto_provas or "")
