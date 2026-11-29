"""`python -m app_unico`: abre a janela do app único (passo 0).

Opções: `--navegador` abre no navegador padrão em vez da janela (desenvolvimento); `--sem-janela` só sobe o servidor.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import threading

from . import config, logs
from .arquivos import IndiceArquivos
from .casca import Casca, abrir_no_navegador_padrao
from .contrato import carregar_secoes
from .instancia import InstanciaUnica
from .porta import PortaIndisponivel, escolher_porta
from .secoes.partida_dados import api as partida_dados
from .servidor import Servidor
from .tokens import Tokens

log = logging.getLogger("app_unico")


def montar(porta: int, pasta_arquivos: str = None) -> tuple:
    """(servidor, tokens). Separado de `main` para os testes subirem o servidor sem janela."""
    registro = carregar_secoes()
    tokens = Tokens()
    indice = IndiceArquivos(pasta_arquivos or os.path.join(config.pasta_dados(), "arquivos"))
    return Servidor(porta, registro, tokens, indice), tokens


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="app_unico")
    ap.add_argument("--navegador", action="store_true", help="abre no navegador padrão (desenvolvimento)")
    ap.add_argument("--sem-janela", action="store_true", help="só sobe o servidor")
    args = ap.parse_args(argv)

    inst = InstanciaUnica()
    if not inst.adquirir():                                   # A5: segunda abertura só traz a janela para a frente
        inst.avisar_a_primeira()
        inst.liberar()
        return 0
    try:
        logs.configurar(os.path.join(config.pasta_dados(), "logs"))
        try:
            porta, aviso = escolher_porta()                  # A4
        except PortaIndisponivel as e:
            print(str(e), file=sys.stderr)
            return 2
        if aviso:
            print(aviso, file=sys.stderr)
            log.warning("porta reserva em uso")
        servidor, tokens = montar(porta)
        servidor.iniciar()
        if config.IMPORTAR_REPLAY_AO_ABRIR:                  # passo 5: em segundo plano, só lê a origem do Replay
            partida_dados.importar_ao_abrir()
        casca = Casca()
        url = servidor.url_abertura(tokens.nova_abertura())

        def reabrir() -> None:                               # 2ª abertura: chave nova de uso único, mesma janela
            casca.recarregar(servidor.url_abertura(tokens.nova_abertura()))

        inst.ouvir_reaberturas(reabrir)
        log.info("app aberto na porta %d", porta)
        try:
            if args.sem_janela:
                threading.Event().wait()
            elif args.navegador:
                abrir_no_navegador_padrao(url)
                threading.Event().wait()
            else:
                casca.abrir(url)
        except KeyboardInterrupt:
            pass
        finally:
            servidor.parar()
        return 0
    finally:
        inst.liberar()


if __name__ == "__main__":
    sys.exit(main())
