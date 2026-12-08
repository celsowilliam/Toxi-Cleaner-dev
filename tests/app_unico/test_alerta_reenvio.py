"""Alerta é só mensagem: pode ser reenviado à mesma conta no mesmo dia. As punições continuam uma vez por dia."""
from app_unico import caminho_garga


class _Pedido:
    def __init__(self, modalidade):
        self.resumo = {"modalidade": modalidade}


def test_alerta_tem_chave_nova_a_cada_envio():
    assert caminho_garga.chave(_Pedido("alerta")) != caminho_garga.chave(_Pedido("alerta"))


def test_punicao_continua_com_chave_do_dia():
    assert caminho_garga.chave(_Pedido("toxicidade")) == caminho_garga.chave(_Pedido("toxicidade"))
