"""Aviso de dia limpo: só conta execução COMPLETA de limpeza do nosso software (lida do runlog)."""
from modulos.toxi.bot.runlog import ultima_limpeza_completa

DIA = "01/10/2026"


def _log(pasta, nome, linhas):
    (pasta / nome).write_text("\n".join(linhas) + "\n", encoding="utf-8")


def _inicio(data=DIA, extra=""):
    return f"2026-10-02 10:00:00 | inicio | data={data} | modo=automatico | qtd_max=todos | navegador=edge | staff=Celso{extra}"


def test_limpeza_completa_devolve_quem_e_quando(tmp_path):
    _log(tmp_path, "execucao_2026-10-02_10-00-00.log", [
        _inicio(), "2026-10-02 10:05:00 | log | ✅ Processo concluído! Total: 12", "2026-10-02 10:05:01 | fim | 12 | 12 | "])
    assert ultima_limpeza_completa(str(tmp_path), DIA) == ("Celso", "02/10/2026 10:05")


def test_outro_dia_ou_sem_logs_e_nao_limpo(tmp_path):
    assert ultima_limpeza_completa(str(tmp_path), DIA) is None
    assert ultima_limpeza_completa(str(tmp_path / "nao_existe"), DIA) is None
    _log(tmp_path, "execucao_a.log", [_inicio("03/10/2026"), "2026-10-02 10:05:00 | log | ✅ Processo concluído! Total: 1", "2026-10-02 10:05:01 | fim | 1 | 1 | "])
    assert ultima_limpeza_completa(str(tmp_path), DIA) is None


def test_execucao_interrompida_nao_conta(tmp_path):
    for i, motivo in enumerate(["parada pelo usuário", "quantidade máxima", "erro"]):
        _log(tmp_path, f"execucao_{i}.log", [_inicio(), "2026-10-02 10:05:00 | log | ✅ Processo concluído! Total: 3", f"2026-10-02 10:05:01 | fim | 3 | 9 | {motivo}"])
    _log(tmp_path, "execucao_9.log", [_inicio(), "2026-10-02 10:05:01 | fim | 0 | 0"])  # parou antes (ex.: login)
    assert ultima_limpeza_completa(str(tmp_path), DIA) is None


def test_analise_e_teste_nao_contam_como_limpeza(tmp_path):
    fim = ["2026-10-02 10:05:00 | log | ✅ Processo concluído! Total: 3", "2026-10-02 10:05:01 | fim | 3 | 3 | "]
    _log(tmp_path, "execucao_a.log", [_inicio(extra=" | acao=analisar")] + fim)
    _log(tmp_path, "execucao_b.log", [_inicio(extra=" | teste=1")] + fim)
    assert ultima_limpeza_completa(str(tmp_path), DIA) is None


def test_dia_sem_pendentes_conta_e_a_ultima_vence(tmp_path):
    _log(tmp_path, "execucao_2026-10-02_09-00-00.log", [_inicio().replace("staff=Celso", "staff=Ana"),
         "2026-10-02 09:01:00 | log | ⚠ Nenhum report pendente para a data 01/10/2026.", "2026-10-02 09:01:01 | fim | 0 | 0"])
    assert ultima_limpeza_completa(str(tmp_path), DIA) == ("Ana", "02/10/2026 09:01")
    _log(tmp_path, "execucao_2026-10-02_10-00-00.log", [_inicio(), "2026-10-02 10:05:00 | log | ✅ Processo concluído! Total: 2", "2026-10-02 10:05:01 | fim | 2 | 2 | "])
    assert ultima_limpeza_completa(str(tmp_path), DIA)[0] == "Celso"


def test_log_antigo_sem_staff_nao_inventa_nome(tmp_path):
    ini = "2026-10-02 10:00:00 | inicio | data=01/10/2026 | modo=manual | qtd_max=todos | navegador=edge"
    _log(tmp_path, "execucao_a.log", [ini, "2026-10-02 10:05:00 | log | ✅ Processo concluído! Total: 2", "2026-10-02 10:05:01 | fim | 2 | 2 | "])
    assert ultima_limpeza_completa(str(tmp_path), DIA) == ("", "02/10/2026 10:05")
