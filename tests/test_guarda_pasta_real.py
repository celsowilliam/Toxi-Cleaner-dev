"""A guarda vale: escrever nas pastas reais é recusado e anotado; os caminhos de `~` caem na pasta descartável."""
import os

import pytest

from tests import guarda_pasta_real as guarda


def test_escrever_na_pasta_real_e_recusado_e_anotado():
    alvo = os.path.join(guarda.PROIBIDAS[0], "nao_pode.tmp")
    antes = len(guarda.tentativas)
    with pytest.raises(PermissionError):
        open(alvo, "w")
    assert len(guarda.tentativas) == antes + 1 and not os.path.exists(alvo)
    del guarda.tentativas[antes:]                      # esta tentativa era o próprio teste


def test_o_historico_dos_testes_fica_fora_do_perfil_real():
    from modulos.garga import core
    assert not guarda._proibido(core.LOCAL_HISTORY_FILE) and not guarda._proibido(os.path.expanduser("~/GargaIntelData/x"))
