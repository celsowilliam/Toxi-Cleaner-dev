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

URL_REGEX = re.compile(r"https?://[^\s)\]\"'>]+", re.IGNORECASE)


def extrair_links(texto_provas: str):
    if not texto_provas:
        return []
    return URL_REGEX.findall(texto_provas)


RE_DEMO = re.compile(r"\bdemos?\b|\.dem\b|demos\.gamersclub", re.IGNORECASE)


# --- regra de links do app novo (Celso, 07/12; decisão 24). O Clássico segue em `classificar_provas`. ---
# sites conhecidos de print/vídeo: o domínio (e subdomínios), nunca "aparece em algum lugar do endereço"
CONFIAVEIS = ("youtube.com", "youtu.be", "drive.google.com", "docs.google.com", "imgur.com", "medal.tv", "streamable.com",
              "twitch.tv", "gyazo.com", "prnt.sc", "prntscr.com", "lightshot.com", "tiktok.com", "steamcommunity.com",
              "steampowered.com", "steamusercontent.com", "discord.com", "discord.gg", "discordapp.com", "discordapp.net")
ENCURTADORES = ("bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "v.gd", "cutt.ly", "rebrand.ly", "shorturl.at", "ow.ly",
                "tiny.cc", "rb.gy", "t.ly", "s.id", "encurtador.com.br", "abre.ai", "shorte.st", "adf.ly", "grabify.link",
                "iplogger.org", "iplogger.com", "linktr.ee")
# domínios verdadeiros (ou conhecidos) com a marca no nome: não são imitação
OFICIAIS = ("steampowered.com", "steamcommunity.com", "steamstatic.com", "steamusercontent.com", "steamdb.info",
            "steamrep.com", "steamid.io", "discord.com", "discord.gg", "discordapp.com", "discordapp.net", "discord.media",
            "gamersclub.com.br", "gamersclub.gg")
MARCAS = ("steam", "stearn", "steancom", "gamersclub", "gamerclub", "gamesclub", "discord", "discrod", "dlscord")
RE_ARQUIVO = re.compile(r"\.(exe|msi|bat|cmd|scr|ps1|vbs|js|jar|lnk|apk|hta|zip|rar|7z|tar|gz|iso)$", re.IGNORECASE)


def _do(host: str, dominios) -> bool:
    return any(host == d or host.endswith("." + d) for d in dominios)


def _partes(link: str):
    # o navegador trata "\" como "/": sem isto "https://mal.com\@youtube.com" pareceria YouTube
    u = urlsplit(link.strip().rstrip(".,;").replace("\\", "/"))
    return u, (u.hostname or "").rstrip(".").lower()


def link_perigoso(link: str) -> bool:
    try:
        u, host = _partes(link)
    except ValueError:
        return True
    if "\\" in link or not host or "@" in u.netloc or "%" in host or not host.isascii() or any(p.startswith("xn--") for p in host.split(".")):
        return True
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        if re.fullmatch(r"(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+))*", host):     # IP escrito de outro jeito
            return True
    if _do(host, ENCURTADORES):
        return True
    if any(RE_ARQUIVO.search(unquote(x)) for x in [u.path.rstrip("/"), *(v for _, v in parse_qsl(u.query))]):
        return True
    if _do(host, OFICIAIS) or _do(host, CONFIAVEIS):
        return False
    nome = host.replace("-", "").replace(".", "").replace("0", "o").replace("1", "l").replace("vv", "w")
    return any(m in nome for m in MARCAS)


def classificar_links(texto_provas: str, whitelist_dominios, blacklist_padroes):
    """Perigoso: inválido. Confiável: válido. Desconhecido sem sinal de perigo: revisão. Perigoso JUNTO de confiável:
    revisão (na dúvida, não grava). Sem link ou só não-prova (partida, perfil da GC): inválido, como antes."""
    links = extrair_links(texto_provas)
    if not links:
        return {"status": "invalido", "motivo": "Nenhum link encontrado no campo Provas.", "links": []}
    confiaveis = tuple(CONFIAVEIS) + tuple(d.lower() for d in whitelist_dominios)
    tipos = set()
    for link in links:
        if link_perigoso(link):
            tipos.add("perigoso")
        elif _do(_partes(link)[1], confiaveis):
            tipos.add("confiavel")
        elif any(p.lower() in link.lower() for p in blacklist_padroes):
            tipos.add("nao_prova")
        else:
            tipos.add("desconhecido")
    if "perigoso" in tipos and "confiavel" not in tipos:
        status, motivo = "invalido", "Link perigoso no campo Provas. Não abra."
    elif "perigoso" in tipos:
        status, motivo = "ambiguo", "Há um link perigoso junto de um confiável. Não abra o suspeito; revise."
    elif "confiavel" in tipos:
        status, motivo = "valido", "Contém link de evidência reconhecido."
    elif "desconhecido" in tipos:
        status, motivo = "ambiguo", "Link de site desconhecido. Revisão manual necessária."
    else:
        status, motivo = "invalido", "Todos os links encontrados são apenas link de partida/perfil/busca, não prova real."
    return {"status": status, "motivo": motivo, "links": links, "perigoso": "perigoso" in tipos}


def sem_prova_ou_so_demo(texto_provas: str, whitelist_dominios, blacklist_padroes) -> bool:
    """Decisões 23 e 24: Inválido assim em antijogo/toxicidade notifica: DEMO, sem link válido ou link perigoso. Site
    desconhecido sem perigo não notifica."""
    r = classificar_links(texto_provas, whitelist_dominios, blacklist_padroes)
    return bool(RE_DEMO.search(texto_provas or "") or r["status"] == "invalido" or r.get("perigoso") and r["status"] != "valido")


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
