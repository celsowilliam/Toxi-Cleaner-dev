"""Login com a conta Google da GC (Supabase Auth, PKCE) e o acesso de cada pessoa (docs/core/login_0008.md).

O app NUNCA vê senha nem código de verificação: o login acontece no navegador do sistema e volta para 127.0.0.1 com um
código de uso único. A sessão fica no cofre DPAPI deste PC. Nada daqui vai para log (nem e-mail, nem token).
Quem decide é o servidor (migration 0008/0009); a regra local só evita agir sem permissão.
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import secrets
import threading
import time
import urllib.parse
import webbrowser
from typing import Callable, Optional

from ..cofre.pareamento import NOME_CHAVE, NOME_URL
from ..cofre.segredos import CofreSegredos
from ..cofre.servidor_equipe import servidor_equipe
from .nuvem import transporte_urllib

PORTA_VOLTA = 8774                    # a URL de retorno cadastrada no Supabase
ESPERA_LOGIN_S = 300
VALIDADE_CACHE_S = 12 * 3600
DOMINIO = "gamersclub.com.br"
NOME_SESSAO, NOME_ACESSO = "CONTA_SESSAO", "CONTA_ACESSO"


class ErroConta(Exception):
    def __init__(self, codigo: str):
        super().__init__(codigo)
        self.codigo = codigo


class Conta:
    def __init__(self, cofre=None, servidor: Optional[Callable] = None, transporte=transporte_urllib,
                 agora: Callable[[], float] = time.time, porta: int = PORTA_VOLTA):
        self._cofre_dado, self._servidor, self._transporte = cofre, servidor or servidor_equipe, transporte
        self._agora, self._porta = agora, porta
        self._trava = threading.RLock()

    # -- guardado neste PC ----------------------------------------------------------------------------
    @property
    def _cofre(self):
        if self._cofre_dado is None:
            self._cofre_dado = CofreSegredos()
        return self._cofre_dado

    def _ler(self, nome: str) -> Optional[dict]:
        try:
            valor = self._cofre.ler(nome)
            dados = json.loads(valor) if valor else None
        except Exception:
            return None
        return dados if isinstance(dados, dict) else None

    def email(self) -> str:
        return str((self._ler(NOME_SESSAO) or {}).get("email") or "")

    def sair(self) -> None:
        with self._trava:
            for nome in (NOME_SESSAO, NOME_ACESSO):
                self._cofre.remover(nome)

    # -- servidor -------------------------------------------------------------------------------------
    def _endereco(self):
        """(url, chave) do servidor. Sem os do programa, valem os que a conexão da equipe guardou no cofre deste PC."""
        servidor = self._servidor()
        if servidor is not None or self._servidor is not servidor_equipe:
            return servidor
        try:
            url, chave = self._cofre.ler(NOME_URL), self._cofre.ler(NOME_CHAVE)
        except Exception:
            return None
        url = str(url or "").strip().rstrip("/")
        return (url, str(chave)) if url.startswith("https://") and chave else None

    def configurado(self) -> bool:
        return self._endereco() is not None

    def _post(self, caminho: str, corpo: dict, portador: str = "") -> tuple:
        servidor = self._endereco()
        if servidor is None:
            raise ErroConta("servidor_nao_configurado")
        url, chave = servidor
        cab = {"apikey": chave, "Authorization": f"Bearer {portador or chave}", "Content-Type": "application/json"}
        try:
            status, texto = self._transporte("POST", url + caminho, cab, json.dumps(corpo).encode("utf-8"), 20.0)
            return status, json.loads(texto or "{}")
        except Exception:
            raise ErroConta("sem_conexao") from None

    def _guardar(self, r: dict) -> None:
        try:
            sessao = {"acesso": r["access_token"], "renovar": r["refresh_token"], "vence": self._agora() + float(r["expires_in"]),
                      "email": str(r["user"]["email"]).lower()}
        except (KeyError, TypeError, ValueError):
            raise ErroConta("resposta_estranha") from None
        if not sessao["email"].endswith("@" + DOMINIO):
            raise ErroConta("conta_fora_do_dominio")
        self._cofre.guardar(NOME_SESSAO, json.dumps(sessao))

    def token(self) -> Optional[str]:
        """O token da pessoa, renovado se preciso; None se não deu."""
        try:
            return self._token()
        except ErroConta:
            return None

    def _token(self) -> str:
        """`sem_conexao` (renovar não alcançou o servidor) é diferente de `sem_login`: só o 1º deixa valer a cópia."""
        with self._trava:
            s = self._ler(NOME_SESSAO)
            if not s:
                raise ErroConta("sem_login")
            if float(s.get("vence") or 0) - 60 > self._agora():
                return str(s.get("acesso"))
            status, r = self._post("/auth/v1/token?grant_type=refresh_token", {"refresh_token": s.get("renovar")})
            if status == 429 or status >= 500:
                raise ErroConta("sem_conexao")
            if status != 200:
                raise ErroConta("sem_login")
            self._guardar(r)
            return str((self._ler(NOME_SESSAO) or {}).get("acesso"))

    def rpc(self, nome: str, **params) -> dict:
        token = self._token()
        status, r = self._post("/rest/v1/rpc/" + nome, params, token)
        if status == 404:
            raise ErroConta("banco_sem_acessos")          # a 0008 ainda não foi aplicada
        if status != 200 or not isinstance(r, dict):
            raise ErroConta("acesso_negado" if status in (401, 403) else "sem_conexao")
        if r.get("ok") is not True:
            raise ErroConta(str(r.get("erro") or "acesso_negado"))
        return r

    def acesso(self, ao_vivo: bool) -> Optional[dict]:
        """{email, dono, principal, funcoes}. `ao_vivo` (ação real) nunca usa a cópia guardada. None = negado."""
        with self._trava:
            try:
                r = self.rpc("meu_acesso")
            except ErroConta as e:
                if e.codigo != "sem_conexao":
                    self._cofre.remover(NOME_ACESSO)
                    return None
                return None if ao_vivo else self._do_cache()
            visto = {k: r.get(k) for k in ("email", "dono", "principal", "funcoes")}
            self._cofre.guardar(NOME_ACESSO, json.dumps({**visto, "visto": self._agora()}))
            return visto

    def _do_cache(self) -> Optional[dict]:
        c = self._ler(NOME_ACESSO)
        if not c or not self.email() or c.get("email") != self.email():
            return None
        idade = self._agora() - float(c.get("visto") or 0)
        if not 0 <= idade <= VALIDADE_CACHE_S:                 # relógio voltado também descarta
            return None
        return {k: c.get(k) for k in ("email", "dono", "principal", "funcoes")}

    # -- login ----------------------------------------------------------------------------------------
    def entrar(self, abrir: Callable[[str], object] = webbrowser.open, espera: float = ESPERA_LOGIN_S) -> None:
        """Abre o navegador do sistema e espera a volta. Quem digita é a pessoa."""
        servidor = self._endereco()
        if servidor is None:
            raise ErroConta("servidor_nao_configurado")
        verificador = secrets.token_urlsafe(64)
        desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode("ascii")).digest()).decode("ascii").rstrip("=")
        caminho = "/volta/" + secrets.token_urlsafe(24)       # o "state": só a volta deste pedido é aceita
        recebido: dict = {}

        class Volta(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                partes = urllib.parse.urlsplit(self.path)
                if partes.path != caminho or recebido:
                    self.send_response(404)
                    self.end_headers()
                    return
                recebido["codigo"] = (urllib.parse.parse_qs(partes.query).get("code") or [""])[0]
                corpo = "<meta charset=utf-8><p>Pronto. Pode fechar esta aba e voltar ao app.</p>".encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

        try:
            escuta = http.server.HTTPServer(("127.0.0.1", self._porta), Volta)
        except OSError:
            raise ErroConta("porta_ocupada") from None
        try:
            volta = f"http://127.0.0.1:{escuta.server_address[1]}{caminho}"
            abrir(servidor[0] + "/auth/v1/authorize?" + urllib.parse.urlencode(
                {"provider": "google", "redirect_to": volta, "code_challenge": desafio, "code_challenge_method": "s256",
                 "hd": DOMINIO}))
            fim = time.monotonic() + espera
            while not recebido and time.monotonic() < fim:
                escuta.timeout = max(0.05, min(1.0, fim - time.monotonic()))
                escuta.handle_request()
        finally:
            escuta.server_close()
        if not recebido:
            raise ErroConta("login_nao_feito")
        if not recebido["codigo"]:
            raise ErroConta("login_recusado")
        status, r = self._post("/auth/v1/token?grant_type=pkce", {"auth_code": recebido["codigo"], "code_verifier": verificador})
        if status != 200:
            raise ErroConta("login_recusado")
        with self._trava:
            self._cofre.remover(NOME_ACESSO)
            self._guardar(r)


# -- quem assina as chamadas à equipe ----------------------------------------------------------------
_ativa: Optional[Conta] = None


def ligar(conta: Conta) -> None:
    """O app liga na abertura. Sem isso (testes, programas antigos) as chamadas seguem como sempre."""
    global _ativa
    _ativa = conta


def portador(chave_anon: str) -> str:
    """Token da pessoa logada, ou a chave pública (o comportamento de hoje)."""
    try:
        return (_ativa.token() if _ativa else None) or chave_anon
    except Exception:
        return chave_anon
