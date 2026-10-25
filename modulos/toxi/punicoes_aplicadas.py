"""Memória do que já foi aplicado em cada report (cartão, ban ou alerta), guardada ao lado do app.

Serve para barrar a punição em duplicidade: se o staff concluir de novo um report em que o jogador já recebeu a punição
(porque a tela ficou aberta, a etapa final falhou e ele tentou outra vez, etc.), a aplicação avisa e não repete.
Só conta o que o motor confirmou como concluído. Vale para este PC; o arquivo é pequeno e nunca guarda segredo.
"""
import json
import os
import threading
from datetime import datetime

from modulos.toxi.caminhos import raiz_dados

ARQUIVO = "punicoes_aplicadas.json"
_trava = threading.Lock()


def _caminho():
    return os.path.join(raiz_dados(), ARQUIVO)


def _ler():
    try:
        with open(_caminho(), "r", encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}   # sem arquivo ou ilegível: começa vazio (nunca trava a aplicação)


def consultar(report_id):
    """{id do jogador: {"acao", "quando", "quem"}} do que já foi aplicado neste report."""
    with _trava:
        return dict(_ler().get(str(report_id), {}))


def registrar(report_id, jogador_id, acao, quem="", agora=None):
    """Anota que `acao` (ex.: 'C2', 'Ban', 'Alerta') foi aplicada em `jogador_id` neste report. Nunca levanta."""
    try:
        with _trava:
            dados = _ler()
            dados.setdefault(str(report_id), {})[str(jogador_id)] = {
                "acao": str(acao), "quem": str(quem or ""), "quando": (agora or datetime.now()).strftime("%d/%m/%Y %H:%M")}
            caminho = _caminho()
            temporario = caminho + ".tmp"
            with open(temporario, "w", encoding="utf-8") as f:
                json.dump(dados, f, ensure_ascii=False, indent=1)
            os.replace(temporario, caminho)   # troca atômica: um corte de luz não deixa o arquivo pela metade
    except OSError:
        pass
