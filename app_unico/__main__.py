"""`python -m app_unico`: abre a janela do app único (passo 0).

Opções: `--navegador` abre no navegador padrão em vez da janela (desenvolvimento); `--sem-janela` só sobe o servidor;
`--toxi-punir app|classico` troca quem aplica a punição do Toxi neste PC e sai.
"""
from __future__ import annotations

import argparse
import logging
import os
import re
import sys
import threading
import time

from toxigarga_core.history import conta as conta_do_trabalho

from . import avisos_planilha, config, logs, pedido_veredito, replay_exe, replay_servidor, sem_console, voz_exe
from .arquivos import IndiceArquivos
from .casca import Casca, abrir_no_navegador_padrao
from .contrato import carregar_secoes
from .instancia import InstanciaUnica
from .porta import PortaIndisponivel, escolher_porta
from .secoes.historico import api as historico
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


PASTA_DO_CLASSICO = os.path.join(config.RAIZ_REPOSITORIO, "..", "ToxiBot")      # rodando pelo código, neste PC


def apontar_dados_do_codigo() -> str:
    """Rodando pelo código, os reports, o "já punido", as preferências e o perfil do navegador são os do ToxiBot ao lado,
    não os da pasta do app (que não tem histórico). Sem essa pasta, ficam na própria."""
    from modulos.toxi import caminhos
    pasta = os.path.realpath(PASTA_DO_CLASSICO)
    if not os.path.isfile(os.path.join(pasta, "config.json")):
        return "nao_se_aplica"
    caminhos.definir_raiz_dados(pasta)
    return "ok"


def pode_agir(dados_classico: str) -> bool:
    """No .exe, só com a pasta do Clássico certa: sem ela o "já punido" e as fichas seriam outros arquivos (R1)."""
    return config.ACOES_REAIS_LIGADAS and dados_classico in ("ok", "nao_se_aplica")


def ligar_acoes(servidor, tokens, dados_classico: str = "nao_se_aplica") -> None:
    """Passo 8c: entrega ao servidor o único caminho real (`toxi.punir`). Não abre navegador nem muda o dono do tipo."""
    if pode_agir(dados_classico):
        from . import caminho_novo
        servidor.fluxo = caminho_novo.montar_fluxo(tokens)


def dono_toxi_punir(novo: str = None) -> str:
    """Lê (e, com `novo`, grava) quem aplica `toxi.punir` NESTE PC: "novo", "classico" ou "ilegivel"."""
    from toxigarga_core.acoes.registro import RegistroAcoes, RegistroIndisponivel
    try:
        registro = RegistroAcoes()
        if novo is not None:
            registro.definir_dono("toxi.punir", novo)
        return registro.dono("toxi.punir")
    except RegistroIndisponivel:
        return "ilegivel"


def trocar_dono(para: str, pasta_saida: str, dados_classico: str = "nao_se_aplica") -> int:
    """`--toxi-punir app|classico`: a chave deste PC. Só roda quando alguém pede; abrir o app nunca troca. Voltar ao
    Clássico vale sempre."""
    quer = "novo" if para == "app" else "classico"
    dono = "ilegivel" if quer == "novo" and not pode_agir(dados_classico) else dono_toxi_punir(quer)
    if dono == quer:
        texto = "Punir (Toxi) neste PC: " + ("APP NOVO" if quer == "novo" else "CLASSICO")
    else:
        texto = "NAO TROQUEI: registro de acoes ilegivel, acoes desligadas ou pasta do Classico nao encontrada"
    os.makedirs(pasta_saida, exist_ok=True)
    with open(os.path.join(pasta_saida, "dono_toxi_punir.txt"), "w", encoding="ascii") as f:
        f.write(texto + chr(10))
    if sys.stdout is not None:                             # no .exe sem console não há saída
        print(texto)
    return 0 if dono == quer else 1


def chave(tipo: str, para: str, pasta_saida: str, dados_classico: str = "nao_se_aplica") -> int:
    """`--chave TIPO|todos classico|app`. O padrão já é o app novo; `classico` é a volta de emergência e `app` a desfaz.
    Ação em andamento barra a troca; "incerta" barra só a ida para o app (o Clássico já recusa repeti-la)."""
    from toxigarga_core.acoes import donos
    from toxigarga_core.acoes.registro import RegistroAcoes, RegistroIndisponivel
    tipos = sorted(donos.PODE_SER_DO_APP) if tipo == "todos" else [tipo]
    linhas, falhou = [], False
    if tipo == "todos" and para == "classico":
        try:                                             # volta de emergência: só o que de fato está com o app
            registro = RegistroAcoes()
            tipos += sorted(t for t in donos.SO_PELO_NOME if registro.dono(t) == "novo")
        except RegistroIndisponivel:
            tipos += sorted(donos.SO_PELO_NOME)
    # "ambos" só onde o programa antigo também reserva antes de gravar (o Devolver RP antigo não reserva)
    permitidos = donos.PODE_SER_DO_APP if para == "ambos" else donos.PODE_SER_DO_APP | donos.SO_PELO_NOME
    if not set(tipos) <= permitidos or para not in ("app", "classico", "ambos"):
        linhas, falhou, tipos = ["NAO TROQUEI: use todos|" + "|".join(sorted(donos.PODE_SER_DO_APP))
                                 + " e app|classico|ambos"], True, []
    quer = {"app": "novo", "ambos": "ambos"}.get(para, "classico")
    for t in tipos:
        motivo = ""
        if quer != "classico" and not pode_agir(dados_classico):
            motivo = "acoes desligadas ou pasta do Classico nao encontrada"
        else:
            try:
                registro = RegistroAcoes()
                if registro.tem_pendente(t, com_incertas=quer != "classico"):
                    motivo = "ha acao em andamento ou incerta deste tipo; resolva antes"
                else:
                    registro.definir_dono(t, quer)
                    if registro.dono(t) != quer:
                        motivo = "a troca nao ficou gravada"
            except RegistroIndisponivel:
                motivo = "registro de acoes ilegivel"
        falhou |= bool(motivo)
        linhas.append(f"{t}: NAO TROQUEI: {motivo}" if motivo else
                      f"{t} neste PC: " + {"novo": "APP NOVO", "ambos": "AMBOS"}.get(quer, "CLASSICO"))
    texto = chr(10).join(linhas)
    os.makedirs(pasta_saida, exist_ok=True)
    with open(os.path.join(pasta_saida, "chave.txt"), "w", encoding="ascii") as f:
        f.write(texto + chr(10))
    if sys.stdout is not None:
        print(texto)
    return 1 if falhou else 0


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
              f"dono de toxi.punir neste PC: {dono_toxi_punir()}",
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
    ap.add_argument("--toxi-punir", choices=("app", "classico"), help="quem aplica a punição do Toxi neste PC, e sai")
    ap.add_argument("--chave", nargs=2, metavar=("TIPO", "DONO"), help="DONO = app, classico ou ambos, neste PC, e sai")
    args = ap.parse_args(argv)
    dados_classico = "nao_se_aplica"
    if getattr(sys, "frozen", False):                      # antes de carregar qualquer seção
        dados_classico = apontar_dados_do_classico(os.path.dirname(sys.executable))
    else:
        dados_classico = apontar_dados_do_codigo()
    if args.toxi_punir:
        return trocar_dono(args.toxi_punir, os.path.join(config.pasta_dados(), "logs"), dados_classico)
    if args.chave:
        return chave(args.chave[0], args.chave[1], os.path.join(config.pasta_dados(), "logs"), dados_classico)
    if args.diagnostico:
        return diagnostico(os.path.join(config.pasta_dados(), "logs"), dados_classico)

    sem_console.aplicar()                                     # nenhum filho abre janela preta
    inst = InstanciaUnica()
    if not inst.adquirir():                                   # A5: segunda abertura só traz a janela para a frente
        inst.avisar_a_primeira()
        inst.liberar()
        return 0
    try:
        logs.configurar(os.path.join(config.pasta_dados(), "logs"))
        antes = [time.perf_counter()]

        def mediu(etapa: str) -> None:                        # quanto cada passo da abertura leva, no log
            agora = time.perf_counter()
            log.info("abertura: %s %.2fs", etapa, agora - antes[0])
            antes[0] = agora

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
        mediu("porta")
        servidor, tokens = montar(porta)
        mediu("seções e servidor")
        conta_do_trabalho.ligar(conta_do_trabalho.Conta())  # sem login, as chamadas à equipe seguem iguais
        mediu("conta da equipe")
        ligar_acoes(servidor, tokens, dados_classico)
        servidor.iniciar()
        mediu("ações e escuta")
        replay_servidor.iniciar()                            # um software só: o Replay sobe junto, oculto
        avisos_planilha.vigiar()                             # avisa o fim de cada gravação na planilha
        pedido_veredito.iniciar()                            # "abrir veredito" do replay no navegador vem para o app
        if config.IMPORTAR_REPLAY_AO_ABRIR:                  # passo 5: em segundo plano, só lê a origem do Replay
            partida_dados.importar_ao_abrir()
        mediu("tarefas de fundo")
        aquecimento = threading.Timer(3.0, historico.aquecer)  # o que ficou para depois da janela
        aquecimento.daemon = True
        aquecimento.start()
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
            replay_servidor.encerrar()
            servidor.parar()
        return 0
    finally:
        inst.liberar()


if __name__ == "__main__":
    sys.exit(main())
