"""Seção `conta`: entrar com o Google da GC e, para o dono, os acessos de cada pessoa. Quem decide é o servidor (0008).

Mudar acesso é ROTAS_LOCAIS (token `ler` + Origin): o que protege é a função do banco, que confere quem está logado.
Nada vai para log (nem e-mail).
"""
import threading

from app_unico import config
from app_unico.contrato import ErroDeRota
from toxigarga_core.history import conta as contas

_trava = threading.Lock()
_estado = {"conta": None, "entrando": None, "erro": ""}


def _conta():
    if _estado["conta"] is None:
        _estado["conta"] = contas._ativa or contas.Conta()
    return _estado["conta"]


def _campos(params, *nomes) -> None:
    if not isinstance(params, dict) or set(params) != set(nomes):
        raise ErroDeRota(400, "campos_invalidos")


def _chamar(nome, **params):
    try:
        return _conta().rpc(nome, **params)
    except contas.ErroConta as e:
        raise ErroDeRota(409, e.codigo) from None


def estado(params: dict) -> dict:
    _campos(params)
    c = _conta()
    entrando = _estado["entrando"] is not None and _estado["entrando"].is_alive()
    email = c.email()
    visto = c.acesso(ao_vivo=False) if email and not entrando else None
    return {"configurado": c.configurado(), "entrando": entrando, "email": email, "erro": _estado["erro"],
            "liberado": visto is not None, "dono": bool(visto and visto.get("dono")),
            "principal": bool(visto and visto.get("principal")), "funcoes": list((visto or {}).get("funcoes") or []),
            "bloqueio": config.BLOQUEIO_POR_PESSOA_LIGADO}


def entrar(params: dict) -> dict:
    _campos(params)
    with _trava:
        if _estado["entrando"] is not None and _estado["entrando"].is_alive():
            return {"entrando": True}
        c = _conta()
        _estado["erro"] = ""

        def esperar():
            try:
                c.entrar()
            except contas.ErroConta as e:
                _estado["erro"] = e.codigo
            except Exception:
                _estado["erro"] = "login_falhou"

        _estado["entrando"] = threading.Thread(target=esperar, daemon=True)
        _estado["entrando"].start()
    return {"entrando": True}


def sair(params: dict) -> dict:
    _campos(params)
    _conta().sair()
    return {"saiu": True}


def membros(params: dict) -> dict:
    _campos(params)
    return {"membros": _chamar("membros_listar").get("membros") or []}


def _email(params) -> str:
    v = params.get("email")
    if not isinstance(v, str) or not 3 < len(v) <= 120 or "@" not in v:
        raise ErroDeRota(400, "email_invalido")
    return v.strip().lower()


def _sim(params, campo) -> bool:
    if not isinstance(params.get(campo), bool):
        raise ErroDeRota(400, "campos_invalidos")
    return params[campo]


def membro(params: dict) -> dict:
    _campos(params, "email", "ativo")
    _chamar("membro_definir", p_email=_email(params), p_ativo=_sim(params, "ativo"))
    return {"feito": True}


def permissao(params: dict) -> dict:
    _campos(params, "email", "funcao", "ligada")
    _chamar("permissao_definir", p_email=_email(params), p_funcao=str(params["funcao"]), p_ligada=_sim(params, "ligada"))
    return {"feito": True}


def dono(params: dict) -> dict:
    _campos(params, "email", "ligado")
    _chamar("dono_definir", p_email=_email(params), p_ligado=_sim(params, "ligado"))
    return {"feito": True}


ROTAS_LER = {"estado": estado, "membros": membros}
ROTAS_LOCAIS = {"entrar": entrar, "sair": sair, "membro": membro, "permissao": permissao, "dono": dono}
ROTAS_AGIR = {}
