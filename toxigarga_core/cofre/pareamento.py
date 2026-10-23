"""Pareamento do PC com a equipe: URL, anon key e CÓDIGO ÚNICO DA EQUIPE no cofre DPAPI, mais quem é o admin.

O Celso entrega uma STRING DE PAREAMENTO (a mesma para toda a equipe): ``TG1.<base64url(json)>`` com ``u`` (URL do
Supabase), ``k`` (anon key, pública por desenho) e ``c`` (código da equipe). Cada admin cola a string UMA vez, informa o
seu GCID (4 a 8 dígitos) e o nome; o app valida no servidor (``equipe_validar``) e só então grava no cofre. Nada disso
fica no repositório nem no executável, e a string/o código nunca vão para log. Não há identificação do PC: o que o
servidor registra é o admin (GCID + nome). Quando o dono rotaciona o código, o PC passa a receber "acesso negado" e o
admin cola a string nova.
"""
from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from .segredos import CofreSegredos
from .servidor_equipe import servidor_equipe

ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # o mesmo de tools/gerar_codigo_equipe.py (sem 0/O/1/I)
TAMANHO_CODIGO = 20

PREFIXO = "TG1."
NOME_URL = "SUPABASE_URL"
NOME_CHAVE = "SUPABASE_KEY"
NOME_CODIGO = "EQUIPE_CODIGO"
NOME_PERFIL = "EQUIPE_PERFIL"   # {"gcid", "nome"} informados pelo admin (não é segredo)


class ErroPareamento(Exception):
    """Mensagem sem o conteúdo da string/código."""


class ErroFormatoCodigo(ErroPareamento):
    """O que foi digitado não tem o formato do código da equipe (nem é uma string TG1.)."""


class ErroServidorNaoConfigurado(ErroPareamento):
    """O app não sabe a URL/anon key do servidor (ver servidor_equipe.py)."""


class ErroSemInternet(ErroPareamento):
    """Não deu para falar com o servidor."""


@dataclass(frozen=True)
class ConfigEquipe:
    url: str
    chave: str
    codigo: str = field(repr=False)
    gcid: str = ""
    nome: str = ""

    def __repr__(self) -> str:
        return f"ConfigEquipe(url={self.url!r}, gcid={self.gcid!r})"


def montar_string(url: str, chave_anon: str, codigo: str) -> str:
    bruto = json.dumps({"u": url, "k": chave_anon, "c": codigo}, separators=(",", ":")).encode("utf-8")
    return PREFIXO + base64.urlsafe_b64encode(bruto).decode("ascii").rstrip("=")


def ler_string(texto: str):
    """Devolve (url, chave_anon, codigo) ou levanta ErroPareamento (sem eco do conteúdo)."""
    texto = (texto or "").strip()
    if not texto.startswith(PREFIXO):
        raise ErroPareamento("string de pareamento inválida (deve começar com TG1.)")
    corpo = texto[len(PREFIXO):]
    try:
        dados = json.loads(base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)))
        url, chave, codigo = str(dados["u"]).strip(), str(dados["k"]).strip(), str(dados["c"]).strip()
    except Exception:
        raise ErroPareamento("string de pareamento corrompida") from None
    if not url.startswith("https://") or not chave or len(codigo) < 16 or any(c.isspace() for c in codigo):
        raise ErroPareamento("string de pareamento com campos inválidos")
    return url, chave, codigo


def _mensagem_http(status: int) -> str:
    """Mensagem útil para uma resposta HTTP inesperada do servidor (sem chave nem código)."""
    if status == 404:
        return ("o servidor não tem a função da equipe (HTTP 404): confira a URL e se a migration 0003 foi aplicada "
                "neste projeto")
    if status in (401, 403):
        return f"o servidor recusou a chave do app (HTTP {status}): confira a URL e a anon key configuradas"
    if status >= 500 or status in (408, 425, 429):
        return f"servidor da equipe indisponível agora (HTTP {status}): tente de novo em instantes"
    return f"o servidor respondeu HTTP {status} em vez da validação: confira a URL e a anon key configuradas"


def normalizar_codigo(texto: str) -> str:
    """Código digitado -> ``XXXXX-XXXXX-XXXXX-XXXXX``. Aceita minúsculas, sem hífens, com espaços/hífens soltos.
    Levanta ErroFormatoCodigo (sem eco do conteúdo) se não forem exatamente 20 caracteres do alfabeto do código."""
    limpo = "".join(c for c in str(texto or "") if not c.isspace() and c not in "-–—_").upper()
    if len(limpo) != TAMANHO_CODIGO or any(c not in ALFABETO for c in limpo):
        raise ErroFormatoCodigo("formato do código inválido: são 20 letras e números, como XXXXX-XXXXX-XXXXX-XXXXX")
    return "-".join(limpo[i:i + 5] for i in range(0, TAMANHO_CODIGO, 5))


def resolver_entrada(texto: str, servidor=None):
    """(url, chave, codigo) a partir do que o admin digitou: string TG1. (traz tudo) ou só o código (URL/anon key vêm
    da configuração do app)."""
    texto = (texto or "").strip()
    if texto.upper().startswith(PREFIXO.upper()):
        limpo = "".join(texto.split())
        return ler_string(PREFIXO + limpo[len(PREFIXO):])     # base64url não tem espaços: quebras de linha coladas somem
    codigo = normalizar_codigo(texto)
    srv = (servidor or servidor_equipe)()
    if srv is None:
        raise ErroServidorNaoConfigurado(
            "este app ainda não sabe o endereço do servidor da equipe (veja docs/ROTACAO_CODIGO.md, 'Configurar o app')")
    return srv[0], srv[1], codigo


def validar_identidade(gcid: str, nome: str):
    """(gcid, nome) normalizados ou ErroPareamento. Mesma regra do servidor: GCID 4 a 8 dígitos; nome 1 a 80."""
    from ..history.equipe import gcid_valido, nome_valido

    gcid, nome = str(gcid or "").strip(), str(nome or "").strip()
    if not gcid_valido(gcid):
        raise ErroPareamento("GCID inválido: use só números (4 a 8 dígitos)")
    if not nome_valido(nome):
        raise ErroPareamento("informe o seu nome (até 80 caracteres)")
    return gcid, nome


def carregar(cofre: Optional[CofreSegredos] = None) -> Optional[ConfigEquipe]:
    """Configuração pareada, ou None se este PC ainda não foi pareado (código + GCID + nome)."""
    cofre = cofre or CofreSegredos()
    url, chave, codigo = cofre.ler(NOME_URL), cofre.ler(NOME_CHAVE), cofre.ler(NOME_CODIGO)
    p = perfil(cofre)
    if not (url and chave and codigo and p and p.get("gcid") and p.get("nome")):
        return None
    return ConfigEquipe(url=url, chave=chave, codigo=codigo, gcid=p["gcid"], nome=p["nome"])


def parear(texto: str, gcid: str, nome: str, cofre: Optional[CofreSegredos] = None,
           validar: Optional[Callable[[str, str, str, str, str], dict]] = None) -> dict:
    """Valida string + identidade no servidor e grava no cofre. Devolve {gcid, nome}.

    ``validar(url, chave, codigo, gcid, nome)`` (padrão: ``ClienteEquipe.validar``). Se falhar, NADA é gravado.
    """
    cofre = cofre or CofreSegredos()
    url, chave, codigo = resolver_entrada(texto)
    gcid, nome = validar_identidade(gcid, nome)
    if validar is None:
        from ..history import ClienteEquipe

        def validar(u, k, c, g, n):  # noqa: E306
            return ClienteEquipe(u, k, c, g, n).validar()

    try:
        validar(url, chave, codigo, gcid, nome)
    except Exception as e:
        motivo = getattr(e, "erro", "")
        if motivo == "acesso_negado":
            raise ErroPareamento("o servidor recusou este código da equipe (confira se é o atual)") from None
        if motivo in ("gcid_invalido", "nome_invalido"):
            raise ErroPareamento("o servidor não aceitou o GCID/nome informados") from None
        texto_erro = str(e)
        http = re.match(r"HTTP (\d{3})", texto_erro)
        if http:
            raise ErroPareamento(_mensagem_http(int(http.group(1)))) from None
        if "rede indisponivel" in texto_erro:
            raise ErroSemInternet("sem conexão com a internet ou servidor fora do ar: tente de novo") from None
        if type(e).__name__ == "LimiteExcedido":
            raise ErroPareamento("muitas tentativas seguidas: aguarde um pouco e tente de novo") from None
        if "resposta inválida" in texto_erro:
            raise ErroPareamento("o endereço configurado não respondeu como o servidor da equipe: confira a URL") from None
        raise ErroPareamento(f"não foi possível validar com o servidor ({type(e).__name__})") from None
    cofre.guardar(NOME_URL, url)
    cofre.guardar(NOME_CHAVE, chave)
    cofre.guardar(NOME_CODIGO, codigo)
    cofre.guardar(NOME_PERFIL, json.dumps({"gcid": gcid, "nome": nome}, ensure_ascii=False))
    return {"gcid": gcid, "nome": nome}


def perfil(cofre: Optional[CofreSegredos] = None) -> Optional[dict]:
    """{gcid, nome} guardados no pareamento (para a interface mostrar quem está conectado)."""
    bruto = (cofre or CofreSegredos()).ler(NOME_PERFIL)
    if not bruto:
        return None
    try:
        return json.loads(bruto)
    except ValueError:
        return None


def desparear(cofre: Optional[CofreSegredos] = None) -> None:
    """Remove o código e a identidade deste PC (a rotação do código é feita pelo dono, no servidor)."""
    cofre = cofre or CofreSegredos()
    for nome in (NOME_CODIGO, NOME_PERFIL):
        cofre.remover(nome)
