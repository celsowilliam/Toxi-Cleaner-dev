import pytest
from modulos.garga import core

STEAM = "76561198012345678"


@pytest.mark.parametrize("entrada,esperado", [
    (STEAM, STEAM),
    (f"https://steamcommunity.com/profiles/{STEAM}", STEAM),
    (f"steamcommunity.com/profiles/{STEAM}/", STEAM),
    ("1234567", "1234567"),
    ("https://gamersclub.com.br/player/1234567", "1234567"),
    ("https://gamersclub.com.br/admins/membros/view/1234567", "1234567"),
])
def test_as_quatro_formas_de_entrada_do_scanner(entrada, esperado):
    """Steam64, URL da Steam, ID da GC e URL da GC valem como entrada (regra do dono, 11/12)."""
    assert core.extrair_id_limpo(entrada) == esperado
