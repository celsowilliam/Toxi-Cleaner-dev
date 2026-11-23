"""Ponte entre o Painel de Smurf e o app Garga para punir. O Painel só PEDE (`punicao.Punicao`); aqui o pedido vira o
mesmo `cfg` da tela Smurf e o app executa pelo caminho de sempre (`GargaApp._iniciar_enforcement`): mesmos contadores,
planilha, login e travas. Nada aqui fala com o site da GC.

O pedido não executa direto: vira o evento ("punicao_painel", cfg) na fila do app, tratado na thread da interface como
qualquer outro evento. `GargaApp._ev_punicao_painel` chama `registrar_inicio`/`registrar_recusa` desta ponte."""
import threading
import time

from .. import core


class PonteApp:
    def __init__(self, app):
        self.app = app
        self._trava = threading.Lock()
        self._ultima = None         # {"estado": "aceita"|"executando"|"recusada", "mensagem", "alvos": [...ids]}

    # ---------------------------------------------------------------- o que o Painel consulta
    def opcoes(self):
        return {"niveis": list(core.NIVEIS_PUNICAO), "nivel_padrao": str(self.app.cb_nivel.value or "")}

    def pode_executar(self):
        if not self.app._admin_id():
            return False, "Preencha o ID Admin no app Garga (tela Smurf) para poder punir."
        if self.app.ocupado_enforcement():
            return False, "Já tem uma punição rodando no app."
        return True, ""

    def execucao(self):
        with self._trava:
            ultima = dict(self._ultima) if self._ultima else None
        if ultima is None:
            return None
        em_curso = bool(self.app.ocupado_enforcement()) and ultima["estado"] == "executando"
        alvos = []
        for id_, (estado, detalhe) in list(self.app.status_alvos.items()):
            if id_ in ultima["alvos"]:
                alvos.append({"id": id_, "estado": estado, "detalhe": detalhe or ""})
        return {"estado": ultima["estado"], "mensagem": ultima.get("mensagem", ""), "em_curso": em_curso,
                "alvos": alvos, "modo": ultima.get("modo")}

    # ---------------------------------------------------------------- o que o Painel pede
    def executar(self, pedido):
        """Entrega o pedido ao app (assíncrono). Devolve (aceito, motivo)."""
        punir = pedido["modo"] == "smurf"
        if punir and pedido.get("so_observacao"):      # contradição: na dúvida, nada é executado
            return False, "Pedido inválido: a principal só recebe observação. Nada foi aplicado."
        cfg = {
            "modo": core.MODO_SMURF if punir else core.MODO_SMURF_SEM_PUNICAO,
            "admin_id": self.app._admin_id(),
            "prova": "",
            "nivel_punicao": pedido["nivel"] or str(self.app.cb_nivel.value or ""),
            "main_inativa": punir and bool(pedido["main_inativa"]),     # sem punir, nunca vira alerta
            "punir_principal": punir,
            "invisivel": bool(self.app.chk_invisivel.value),
            "main_id": pedido["main_id"],
            "smurfs_ids": list(pedido["smurfs_ids"]),
            "obs_principal": "", "obs_smurfs": "", "nivel_por_alvo": {}, "toxicidade": {},
        }
        if not cfg["admin_id"]:
            return False, "Preencha o ID Admin no app Garga (tela Smurf) para poder punir."
        with self._trava:
            self._ultima = {"estado": "aceita", "mensagem": "", "modo": pedido["modo"], "instante": time.monotonic(),
                            "alvos": [*cfg["smurfs_ids"], cfg["main_id"]]}
        self.app.fila.put(("punicao_painel", cfg))
        return True, ""

    # ---------------------------------------------------------------- chamados pelo app (thread da interface)
    def registrar_inicio(self, cfg):
        with self._trava:
            if self._ultima is not None:
                self._ultima["estado"] = "executando"

    def registrar_recusa(self, mensagem):
        with self._trava:
            if self._ultima is not None:
                self._ultima.update(estado="recusada", mensagem=mensagem)
