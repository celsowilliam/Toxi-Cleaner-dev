"""Configuracao em camadas: defaults < arquivo < variaveis de ambiente.

- Um ``Config`` por aplicacao, criado explicitamente (sem globals de import).
- Chaves vivem em namespaces por modulo (``garga``, ``toxi``, ...).
- Variavel de ambiente: ``<PREFIXO><MODULO>__<CHAVE>`` (padrao
  ``TOXIGARGA_GARGA__SHEET_ID``), em maiusculas. Nomes legados podem ser
  declarados em ``aliases`` (ex.: ``SUPABASE_URL``) sem copiar valores.
- Pasta de dados comum com uma subpasta por modulo (``pasta_modulo``);
  ``pastas_modulo`` permite manter uma pasta ja existente (compatibilidade).
- Segredos nao ficam no arquivo de configuracao: use as variaveis de ambiente
  (ou o ``.env`` carregado pelo projeto) e o modulo ``secrets``.
"""
from __future__ import annotations

import copy
import json
import logging
import os
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

log = logging.getLogger("toxigarga.config")

_AUSENTE = object()
PREFIXO_ENV_PADRAO = "TOXIGARGA_"

Leitor = Callable[[], Optional[Mapping[str, Any]]]


def _coagir(valor: str, modelo: Any) -> Any:
    """Converte texto do ambiente para o tipo do valor padrao (quando houver)."""
    try:
        if isinstance(modelo, bool):
            return valor.strip().lower() in ("1", "true", "sim", "yes", "on")
        if isinstance(modelo, int):
            return int(valor)
        if isinstance(modelo, float):
            return float(valor)
    except ValueError:
        log.warning("Valor de ambiente incompativel com o tipo esperado; mantendo texto")
    return valor


def _ler_json(caminho: Path) -> Dict[str, Any]:
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception:
        log.exception("Falha ao ler o arquivo de configuracao %s", caminho)
        return {}


class ModuloConfig:
    """Visao de um namespace (ex.: ``config.modulo("garga")``)."""

    def __init__(self, config: "Config", nome: str) -> None:
        self._config = config
        self.nome = nome

    def get(self, chave: str, padrao: Any = None) -> Any:
        return self._config.get(self.nome, chave, padrao)

    def __getitem__(self, chave: str) -> Any:
        valor = self._config.get(self.nome, chave, _AUSENTE)
        if valor is _AUSENTE:
            raise KeyError(f"{self.nome}.{chave}")
        return valor

    def __contains__(self, chave: str) -> bool:
        return self._config.get(self.nome, chave, _AUSENTE) is not _AUSENTE

    def como_dict(self) -> Dict[str, Any]:
        return self._config.como_dict(self.nome)

    @property
    def pasta(self) -> Path:
        return self._config.pasta_modulo(self.nome)


class Config:
    def __init__(
        self,
        defaults: Optional[Mapping[str, Mapping[str, Any]]] = None,
        arquivo: Optional[os.PathLike] = None,
        leitores: Optional[Mapping[str, Leitor]] = None,
        env: Optional[Mapping[str, str]] = None,
        prefixo_env: str = PREFIXO_ENV_PADRAO,
        aliases: Optional[Mapping[Tuple[str, str], str]] = None,
        pasta_dados: Optional[os.PathLike] = None,
        pastas_modulo: Optional[Mapping[str, os.PathLike]] = None,
    ) -> None:
        """
        defaults: {"garga": {"sheet_id": "..."}}
        arquivo: JSON {"garga": {...}, "toxi": {...}} (camada acima dos defaults)
        leitores: {"garga": callable} - le um dict de um modulo de onde estiver
            (ex.: preferencias cifradas); entra na camada de arquivo, depois do JSON.
        env: mapeamento de ambiente (padrao os.environ); injetavel em testes.
        aliases: {("garga", "supabase_url"): "SUPABASE_URL"} para nomes legados.
        """
        self._defaults = copy.deepcopy(dict(defaults or {}))
        self._arquivo_caminho = Path(arquivo) if arquivo else None
        self._leitores = dict(leitores or {})
        self._env = os.environ if env is None else env
        self._prefixo = prefixo_env
        self._aliases = dict(aliases or {})
        self._pasta_dados = Path(pasta_dados) if pasta_dados else Path.home() / "ToxiGargaData"
        self._pastas_modulo = {k: Path(v) for k, v in (pastas_modulo or {}).items()}
        self._arquivo: Dict[str, Dict[str, Any]] = {}
        self.recarregar()

    # -- camadas ---------------------------------------------------------
    def recarregar(self) -> None:
        """Relê o arquivo e os leitores (os defaults e o ambiente nao mudam)."""
        camada: Dict[str, Dict[str, Any]] = {}
        if self._arquivo_caminho:
            for modulo, valores in _ler_json(self._arquivo_caminho).items():
                if isinstance(valores, dict):
                    camada.setdefault(modulo, {}).update(valores)
        for modulo, leitor in self._leitores.items():
            try:
                valores = leitor()
                if isinstance(valores, Mapping):
                    camada.setdefault(modulo, {}).update(valores)
            except Exception:
                log.exception("Falha ao ler as preferencias do modulo %s", modulo)
        self._arquivo = camada

    def _nome_env(self, modulo: str, chave: str) -> str:
        return f"{self._prefixo}{modulo}__{chave}".upper()

    def _do_env(self, modulo: str, chave: str) -> Any:
        for nome in (self._nome_env(modulo, chave), self._aliases.get((modulo, chave))):
            if nome and nome in self._env and self._env[nome] != "":
                return self._env[nome]
        return _AUSENTE

    def get(self, modulo: str, chave: str, padrao: Any = None) -> Any:
        bruto = self._do_env(modulo, chave)
        if bruto is not _AUSENTE:
            modelo = self._defaults.get(modulo, {}).get(chave)
            return _coagir(bruto, modelo)
        if chave in self._arquivo.get(modulo, {}):
            return self._arquivo[modulo][chave]
        if chave in self._defaults.get(modulo, {}):
            return copy.deepcopy(self._defaults[modulo][chave])
        return padrao

    def modulo(self, nome: str) -> ModuloConfig:
        return ModuloConfig(self, nome)

    def como_dict(self, modulo: str) -> Dict[str, Any]:
        chaves = set(self._defaults.get(modulo, {})) | set(self._arquivo.get(modulo, {}))
        return {c: self.get(modulo, c) for c in sorted(chaves)}

    # -- pastas de dados --------------------------------------------------
    @property
    def pasta_dados(self) -> Path:
        return self._pasta_dados

    def pasta_modulo(self, modulo: str) -> Path:
        pasta = self._pastas_modulo.get(modulo, self._pasta_dados / modulo)
        pasta.mkdir(parents=True, exist_ok=True)
        return pasta
