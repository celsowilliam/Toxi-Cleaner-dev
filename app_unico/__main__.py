"""`python -m app_unico`: abre a janela do app único (passo 0).

Opções: `--navegador` abre no navegador padrão em vez da janela (desenvolvimento); `--sem-janela` só sobe o servidor.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import threading

from . import config, logs, replay_exe, voz_exe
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


ARQUIVO_PASTA_CLASSICO = "pasta_classico.txt"      # ao lado do .exe: uma linha com a pasta de dados do Clássico


def apontar_dados_do_classico(pasta_do_exe: str) -> str:
    """Só no executável. Devolve "ok", "sem_arquivo" ou "invalida". Sem arquivo ou inválida: os dados ficam ao lado do
    .exe (o histórico do Clássico não aparece). A pasta precisa ser local, absoluta e ter o config.json do ToxiBot. Nunca
    vem de variável de ambiente."""
    from modulos.toxi import caminhos
    try:
        with open(os.path.join(pasta_do_exe, ARQUIVO_PASTA_CLASSICO), encoding="utf-8-sig") as f:
            pasta = f.readline().strip().strip('"')
    except FileNotFoundError:
        return "sem_arquivo"
    except (OSError, UnicodeDecodeError):
        return "invalida"
    rede = pasta.startswith(os.sep * 2) or pasta.startswith("//")
    if not pasta or rede or not os.path.isabs(pasta) or not os.path.isfile(os.path.join(pasta, "config.json")):
        return "invalida"
    caminhos.definir_raiz_dados(pasta)
    return "ok"


def diagnostico(pasta_saida: str, dados_classico: str) -> int:
    """`--diagnostico`: carrega as seções e confere o build, sem porta, janela, mutex, rede ou dado de jogador."""
    registro = carregar_secoes()
    estatico = os.path.isfile(os.path.join(config.PASTA_ESTATICO, "index.html"))
    try:
        import webview  # noqa: F401  (a janela)
        janela = True
    except Exception:
        janela = False
    ok = estatico and janela and not registro.falhas
    linhas = [f"congelado: {bool(getattr(sys, 'frozen', False))}",
              f"acoes reais ligadas: {config.ACOES_REAIS_LIGADAS}",
              f"tela (estatico): {'ok' if estatico else 'FALTA'}",
              f"pywebview: {'ok' if janela else 'ERRO'}",
              f"dados do classico: {dados_classico}",
              f"secoes: {', '.join(sorted(registro.modulos))}",
              f"falhas: {', '.join(registro.falhas) or 'nenhuma'}",
              "RESULTADO: " + ("OK" if ok else "FALHAS")]
    os.makedirs(pasta_saida, exist_ok=True)
    with open(os.path.join(pasta_saida, "diagnostico_unico.txt"), "w", encoding="utf-8") as f:
        f.write(chr(10).join(linhas) + chr(10))
    return 0 if ok else 1


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == [voz_exe.OPCAO]:          # modo dedicado do exe: antes de argparse, mutex, log e seções
        return voz_exe.filho(argv[1:]) if replay_exe.congelado() else 2
    ap = argparse.ArgumentParser(prog="app_unico")
    ap.add_argument("--navegador", action="store_true", help="abre no navegador padrão (desenvolvimento)")
    ap.add_argument("--sem-janela", action="store_true", help="só sobe o servidor")
    ap.add_argument("--diagnostico", action="store_true", help="confere o build, grava diagnostico_unico.txt e sai")
    args = ap.parse_args(argv)
    dados_classico = "nao_se_aplica"
    if getattr(sys, "frozen", False):                      # antes de carregar qualquer seção
        dados_classico = apontar_dados_do_classico(os.path.dirname(sys.executable))
    if args.diagnostico:
        return diagnostico(os.path.join(config.pasta_dados(), "logs"), dados_classico)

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
        if dados_classico != "nao_se_aplica":
            log.info("dados do Clássico: %s", dados_classico)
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
