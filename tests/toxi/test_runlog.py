"""Log persistido da execução: uma linha por evento, sem dados pessoais, nunca derruba o robô."""
import os
import queue

from modulos.toxi.bot.runlog import FilaComRegistro, LogExecucao, limpar_mensagem, linha_do_evento


def test_resultado_registra_so_numero_status_e_original():
    linha = linha_do_evento(("resultado", "185712", "Inválido - Duplicado ❌", "texto das provas https://x/y", "Tóxico, Racismo",
                             "12345", "NickDoJogador", 185711))
    assert linha == "resultado | report=#185712 | status=Inválido - Duplicado ❌ | original=#185711"
    for proibido in ("provas", "https", "Tóxico", "12345", "NickDoJogador"):
        assert proibido not in linha


def test_contadores_e_fim_com_motivo():
    assert linha_do_evento(("total_encontrado", 39, 87)) == "total_encontrado | 39 | 87"
    assert linha_do_evento(("contador", 5)) == "contador | 5"
    assert linha_do_evento(("fim", 48, 87, "parada pelo usuário")) == "fim | 48 | 87 | parada pelo usuário"
    assert linha_do_evento(("login_necessario",)) == "login_necessario"


def test_mensagens_ficam_em_uma_linha_curta_sem_motivo_da_ia():
    msg = "Report #1: hack/smurf, mas a IA encontrou toxicidade -> Revisão Manual. o jogador disse coisas horríveis sobre fulano"
    assert limpar_mensagem(msg).endswith("Revisão Manual.") and "fulano" not in limpar_mensagem(msg)
    tb = "❌ ERRO CRÍTICO DETALHADO NO BOT:\nTraceback (most recent call last):\n  File x\nValueError: algo falhou"
    assert limpar_mensagem(tb) == "❌ ERRO CRÍTICO DETALHADO NO BOT: … ValueError: algo falhou"
    assert len(limpar_mensagem("a" * 1000)) == 240 and "\n" not in limpar_mensagem("a\n\nb")


def test_fila_grava_uma_linha_por_evento_e_repassa(tmp_path):
    log = LogExecucao(str(tmp_path / "logs"))
    log.abrir()
    real = queue.Queue()
    fila = FilaComRegistro(real, log)
    fila.put(("log", "Acessando reports pendentes..."))
    fila.put(("total_encontrado", 3, 3))
    fila.put(("resultado", "10", "válido ✅", "provas", "tags", "p", "nick", None))
    assert real.qsize() == 3 and fila.qsize() == 3  # repassa para a fila real
    linhas = open(log.caminho, encoding="utf-8").read().splitlines()
    assert len(linhas) == 3 and os.path.basename(log.caminho).startswith("execucao_")
    assert linhas[0].endswith("| log | Acessando reports pendentes...") and "| resultado | report=#10 | status=válido ✅" in linhas[2]


def test_falha_ao_gravar_nao_levanta(tmp_path):
    arquivo = tmp_path / "bloqueado"
    arquivo.write_text("x")
    log = LogExecucao(str(arquivo / "logs"))  # pasta impossível (pai é um arquivo)
    log.abrir()
    real = queue.Queue()
    FilaComRegistro(real, log).put(("log", "oi"))
    assert real.qsize() == 1 and log.caminho is None
