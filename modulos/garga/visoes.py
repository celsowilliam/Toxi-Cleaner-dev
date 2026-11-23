"""Visões do Garga Intel para a janela única (contrato `criar_visoes(page, ctx)`).

Não toca em janela, tema, título nem faz page.add: só devolve controles. O dono da janela
é app/shell.py; o main() standalone (main.py) segue funcionando como rollback.

Visões: Scanner, Punição (garga.enforcement), Registros (+ `garga.config`, painel da página
Configurações com o Modo Fantasma, `secao_config=True`, sem scroll/expand nem título próprio).

Punição é um grupo do menu (Smurf, Compartilhamento, Toxicidade e Alerta). O formulário é um só: a visão
garga.enforcement tem a tela e as outras usam `tela_de` para abri-la já no tipo certo.
"""
import flet as ft

from . import historico_equipe
from .main import GargaApp

try:  # contrato do shell (app/contexto.py)
    from app.contexto import Visao
except ImportError:  # pragma: no cover - fora do app unificado
    from dataclasses import dataclass
    from typing import Any, Callable, Optional

    @dataclass
    class Visao:
        id: str
        rotulo: str
        icone: Any
        controle: ft.Control
        ao_mostrar: Optional[Callable[[], None]] = None
        ao_fechar: Optional[Callable[[], None]] = None
        ocupado: Optional[Callable[[], bool]] = None
        acao: Optional[Callable[[], None]] = None
        secao_config: bool = False
        dica: str = ""
        grupo_menu: str = ""
        icone_grupo: Any = None
        tela_de: str = ""
        aba_de: str = ""
        rotulo_aba: str = ""
        icone_aba: Any = None
        ordem_aba: int = 0
        badge: Optional[Callable[[], Optional[int]]] = None


GRUPO_PUNICAO = "Punição"
TELA_PUNICAO = "garga.enforcement"


def criar_visoes(page: ft.Page, ctx=None):
    """Constrói o Garga e devolve as visões. `ctx` (Contexto do shell) é só guardado; a fila de
    histórico/nuvem segue em nucleo.py (iniciada pelo shell ou pelo main())."""
    from .core import configurar_logs
    configurar_logs()   # no app unificado ninguém mais ligava o log: erros das automações ficavam sem rastro
    app = GargaApp(page, ctx)
    fechar = app.encerrar  # idempotente: pode ser chamado por qualquer visão
    historico = historico_equipe.construir(page)

    visao_da_categoria = {"Smurf": TELA_PUNICAO, "Compartilhamento": "garga.compartilhamento",
                          "Toxicidade": "garga.toxicidade", "Alerta": "garga.alerta"}

    def ir_para_tipo(categoria):
        """Abre o tipo no formulário. Com a punição rodando, o tipo não troca (SeletorTipo.travado) e o menu volta
        para o item do tipo em execução: o realce não pode apontar um tipo e a tela rodar outro."""
        atual = app.cb_modo.titulo.value
        app.cb_modo.ir_para(categoria)
        if app.cb_modo.titulo.value == atual and categoria != atual and app.ocupado_enforcement():
            navegar = getattr(ctx, "navegar", None)
            if navegar and visao_da_categoria.get(atual):
                navegar(visao_da_categoria[atual])

    def tipo_de_punicao(vid, categoria, icone, dica):
        return Visao(vid, categoria, icone, ft.Container(), ao_mostrar=lambda: ir_para_tipo(categoria),
                     tela_de=TELA_PUNICAO, grupo_menu=GRUPO_PUNICAO, icone_grupo=ft.Icons.GAVEL, dica=dica)

    def abrir_painel_smurf():
        from .painel_smurf import servidor
        try:
            servidor.abrir_no_navegador(invisivel=lambda: bool(app.chk_invisivel.value),
                                       punir=app.ponte_punicao_painel())
        except Exception:
            import logging
            logging.getLogger("garga.painel_smurf").exception("Não abriu o Painel de Smurf")

    def fechar_painel_smurf():
        from .painel_smurf import servidor
        servidor.encerrar()

    visoes = [
        Visao("garga.scanner", "Scanner", ft.Icons.RADAR, app.controle_scanner(),
              ao_fechar=fechar, ocupado=app.ocupado_scanner, dica="Varredura OSINT e análise de hardware"),
        # Item de ação: abre o navegador em 127.0.0.1. Ler é direto; punir só pede ao app (pop-up de confirmação na página)
        Visao("garga.painel_smurf", "Painel de Smurf", ft.Icons.OPEN_IN_BROWSER_ROUNDED, ft.Container(),
              acao=abrir_painel_smurf, ao_fechar=fechar_painel_smurf,
              dica="Pares de voz do EMAC por intervalo, no navegador"),
        Visao(TELA_PUNICAO, "Smurf", ft.Icons.PERSON_OFF_ROUNDED, app.controle_enforcement(),
              ao_mostrar=lambda: ir_para_tipo("Smurf"), ao_fechar=fechar, ocupado=app.ocupado_enforcement,
              grupo_menu=GRUPO_PUNICAO, icone_grupo=ft.Icons.GAVEL, dica="Banir smurfs e inverter punição"),
        tipo_de_punicao("garga.compartilhamento", "Compartilhamento", ft.Icons.PEOPLE_ROUNDED, "Punir contas compartilhadas"),
        tipo_de_punicao("garga.toxicidade", "Toxicidade", ft.Icons.WARNING_AMBER_ROUNDED, "Cartão ou ban por toxicidade"),
        tipo_de_punicao("garga.alerta", "Alerta", ft.Icons.MAIL_OUTLINE_ROUNDED, "Mandar alerta ao jogador"),
        Visao("garga.registros", "Registros", ft.Icons.FOLDER_OPEN, app.controle_registros(),
              ao_fechar=fechar, dica="Placar na nuvem, sessão e links"),
        # O histórico da equipe é aba da página "Histórico" do shell (sem item próprio no menu).
        Visao("garga.historico", "Histórico da equipe", ft.Icons.HISTORY, historico.controle, ao_mostrar=historico.ao_mostrar,
              dica="Quem baniu e quem puniu quem (nuvem, toda a equipe)",
              aba_de="historico", rotulo_aba="Equipe", icone_aba=ft.Icons.GROUPS_ROUNDED, ordem_aba=3),
        Visao("garga.config", "Garga Intel", ft.Icons.TUNE, app.controle_modo_fantasma(),
              ao_fechar=fechar, secao_config=True, dica="Modo Fantasma do robô do Garga"),
    ]
    app.iniciar_servicos()
    return visoes
