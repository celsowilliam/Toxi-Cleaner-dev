"""Registro de rotas das seções (contrato completo em app_unico/LEIAME.md).

Cada seção é uma pasta `app_unico/secoes/<secao>/` com um `api.py` que expõe DOIS dicionários (ambos opcionais):

    ROTAS_LER  = {"nome_da_rota": funcao}     # leitura; token de escopo `ler`
    ROTAS_AGIR = {"nome_da_rota": funcao}     # AÇÃO REAL; até o passo 8 o servidor responde 501 e NÃO chama a função
    ROTAS_LOCAIS = {"nome_da_rota": funcao}   # escrita SÓ NESTE PC (fila, demo, veredito, voz); token `ler`, sem chave.
                                              # Só as seções de SECOES_COM_ESCRITA_LOCAL. GC, planilha, Drive, apagar e punir NÃO.
                                              # Exceção conhecida: o `replay/veredito` também vai ao quadro do time, como no Clássico.

e cada função tem a forma `def rota_x(params: dict) -> dict` (puras: sem HTTP, sem token, sem log de dado de jogador).
URL: POST /api/<secao>/<nome_da_rota> com JSON no corpo (o objeto vira `params`).
"""
from __future__ import annotations

import importlib
import logging
import pkgutil
import re
from typing import Callable, Dict, List, Optional, Tuple

log = logging.getLogger("app_unico.contrato")

NOME_VALIDO = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
SECOES_COM_ESCRITA_LOCAL = frozenset({"replay", "config_toxi", "config_garga", "conta",
                                       "atualizacao"})   # lista fechada: seção nova aqui passa pelo Cyber


class ErroDeRota(Exception):
    """A função da seção levanta isto para devolver um erro previsto. `codigo` é curto e SEM dado de jogador."""

    def __init__(self, status: int, codigo: str):
        super().__init__(codigo)
        self.status, self.codigo = int(status), str(codigo)


class Registro:
    def __init__(self):
        self._rotas: Dict[Tuple[str, str], Tuple[str, Callable]] = {}
        self.falhas: List[str] = []          # seções que não carregaram (só o nome da seção e o tipo do erro)
        self.modulos: Dict[str, object] = {}  # seção -> módulo `api` (para os ganchos opcionais, como `definir_indice`)

    def ligar_indice(self, indice) -> List[str]:
        """Gancho opcional: toda seção cujo `api.py` tem `definir_indice(indice)` recebe o índice de arquivos do servidor (regra B).
        Quem chama é o servidor, ao subir. Devolve as seções ligadas; erro de uma seção não derruba as outras."""
        ligadas = []
        for secao, modulo in self.modulos.items():
            gancho = getattr(modulo, "definir_indice", None)
            if not callable(gancho):
                continue
            try:
                gancho(indice)
                ligadas.append(secao)
            except Exception as e:
                log.warning("seção %s recusou o índice de arquivos (%s)", secao, type(e).__name__)
        return ligadas

    def encerrar(self) -> None:
        """Gancho opcional: toda seção cujo `api.py` tem `encerrar()` é chamada quando o servidor para."""
        for secao, modulo in self.modulos.items():
            gancho = getattr(modulo, "encerrar", None)
            if not callable(gancho):
                continue
            try:
                gancho()
            except Exception as e:
                log.warning("seção %s não encerrou (%s)", secao, type(e).__name__)

    def adicionar(self, secao: str, ler: Optional[dict] = None, agir: Optional[dict] = None,
                  locais: Optional[dict] = None) -> None:
        if not NOME_VALIDO.match(secao):
            raise ValueError("nome de seção inválido")
        if locais and secao not in SECOES_COM_ESCRITA_LOCAL:
            raise ValueError("seção sem escrita local")
        novas = {}                       # tudo ou nada: seção recusada não deixa rota pela metade
        for escopo, rotas in (("ler", ler or {}), ("agir", agir or {}), ("local", locais or {})):
            for nome, funcao in rotas.items():
                if not NOME_VALIDO.match(str(nome)) or not callable(funcao):
                    raise ValueError("rota inválida")
                if (secao, nome) in self._rotas or (secao, nome) in novas:
                    raise ValueError("rota duplicada")
                novas[(secao, nome)] = (escopo, funcao)
        self._rotas.update(novas)

    def buscar(self, secao: str, rota: str) -> Optional[Tuple[str, Callable]]:
        return self._rotas.get((secao, rota))

    def listar(self) -> List[Tuple[str, str, str]]:
        return sorted((s, r, e) for (s, r), (e, _) in self._rotas.items())


def carregar_secoes(pacote: str = "app_unico.secoes") -> Registro:
    """Descobre `app_unico/secoes/<secao>/api.py`. Uma seção que falha ao importar NÃO derruba o app: fica em `falhas`."""
    reg = Registro()
    base = importlib.import_module(pacote)
    for info in pkgutil.iter_modules(base.__path__):
        if not info.ispkg:
            continue
        try:
            api = importlib.import_module(f"{pacote}.{info.name}.api")
        except ModuleNotFoundError as e:
            if e.name == f"{pacote}.{info.name}.api":        # seção sem api.py ainda: normal
                continue
            reg.falhas.append(info.name)
            log.warning("seção %s não carregou (%s)", info.name, type(e).__name__)
            continue
        except Exception as e:
            reg.falhas.append(info.name)
            log.warning("seção %s não carregou (%s)", info.name, type(e).__name__)
            continue
        try:
            reg.adicionar(info.name, getattr(api, "ROTAS_LER", None), getattr(api, "ROTAS_AGIR", None),
                          getattr(api, "ROTAS_LOCAIS", None))
            reg.modulos[info.name] = api
        except ValueError as e:
            reg.falhas.append(info.name)
            log.warning("seção %s com rotas inválidas (%s)", info.name, e)
    return reg
