"""Banco sem a função do último dia limpo não é erro na tela."""
import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.toxicidade_dia import api
from toxigarga_core.history.erros import ErroPermanente


@pytest.mark.parametrize("frase,status,codigo", [("HTTP 404: x", 409, "sem_ultimo_dia"), ("HTTP 401: x", 503, "nao_consegui_ler")])
def test_404_nao_vira_falha(monkeypatch, frase, status, codigo):
    def falha():
        raise ErroPermanente(frase)
    monkeypatch.setitem(api._fontes, "ultimo", falha)
    with pytest.raises(ErroDeRota) as e:
        api.ultimo({})
    assert (e.value.status, e.value.codigo) == (status, codigo)
