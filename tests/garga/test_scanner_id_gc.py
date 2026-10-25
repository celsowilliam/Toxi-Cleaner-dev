"""ID da GC no Scanner: o painel admin revela a Steam e só então o EMACLAB (hardware) é consultado."""
import asyncio
import queue

from modulos.garga import core


def test_id_da_gc_consulta_o_emaclab_depois_do_admin_que_revela_a_steam():
    w = core.GargaWorker(["2266405"], queue.Queue(), None, True, 3, False)
    ordem = []

    async def admin(pagina, jogador, worker_id, lock):
        ordem.append("admin")
        jogador["steam_id"] = "76561199086262103"

    async def emaclab(pagina, jogador, worker_id, lock, enfileirar):
        ordem.append("emaclab")
        jogador["hw"] = {"WINDOWS": ["ABC123"]}

    async def voz(pagina, jogador, worker_id, lock):
        ordem.append("voz")

    w._consultar_admin_gc, w._consultar_emaclab, w._consultar_voz = admin, emaclab, voz
    asyncio.run(w._processar_id(None, 1, "2266405", set(), asyncio.Queue(), None))
    assert ordem == ["admin", "emaclab", "voz"]
    assert w.fila.get_nowait()[0] == "progresso"
    assert w.fila.get_nowait()[1]["hw"] == {"WINDOWS": ["ABC123"]}


def test_id_steam_continua_emaclab_primeiro_e_sem_repetir():
    w = core.GargaWorker(["76561199086262103"], queue.Queue(), None, True, 3, False)
    ordem = []

    async def admin(pagina, jogador, worker_id, lock):
        ordem.append("admin")

    async def emaclab(pagina, jogador, worker_id, lock, enfileirar):
        ordem.append("emaclab")
        jogador["gc_id"] = "2266405"
        jogador["nick"] = "x"

    async def voz(pagina, jogador, worker_id, lock):
        pass

    w._consultar_admin_gc, w._consultar_emaclab, w._consultar_voz = admin, emaclab, voz
    asyncio.run(w._processar_id(None, 1, "76561199086262103", set(), asyncio.Queue(), None))
    assert ordem == ["emaclab", "admin"]


def test_scanner_toma_o_navegador_do_leitor_de_nick_em_vez_de_falhar(monkeypatch):
    """O leitor de nick da Análise segura o perfil por conveniência: o Scanner o faz soltar e segue."""
    import threading
    monkeypatch.setattr(core, "ESPERA_LIBERAR_NAVEGADOR", 3.0)
    assert core._lock_navegador.acquire(blocking=False)          # alguém (o leitor de nick) está com o perfil
    soltou = []

    def soltar():
        soltou.append(1)
        threading.Timer(0.2, core._liberar_navegador).start()

    monkeypatch.setattr(core, "LIBERADORES_NAVEGADOR", [soltar])
    fila = queue.Queue()
    try:
        assert core._tentar_reservar_navegador(fila) is True and soltou and fila.empty()
    finally:
        core._liberar_navegador()


def test_sem_liberador_e_com_perfil_ocupado_continua_avisando(monkeypatch):
    monkeypatch.setattr(core, "ESPERA_LIBERAR_NAVEGADOR", 0.5)
    monkeypatch.setattr(core, "LIBERADORES_NAVEGADOR", [])
    assert core._lock_navegador.acquire(blocking=False)
    fila = queue.Queue()
    try:
        assert core._tentar_reservar_navegador(fila) is False and "em andamento" in fila.get_nowait()[1]
    finally:
        core._liberar_navegador()
