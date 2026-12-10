from modulos.toxi.bot import evidence


def test_racismo_sem_link_passa():
    assert evidence.racismo_sem_prova("ele chamou de macaco no chat", "")
    assert evidence.racismo_sem_prova("Foi racista", "demo da partida")


def test_com_link_nao_passa():
    assert not evidence.racismo_sem_prova("racista", "https://imgur.com/a/abc")


def test_palavra_dentro_de_outra_nao_pega():
    assert not evidence.racismo_sem_prova("ele jogou no mapa preto e branco", "")
    assert not evidence.racismo_sem_prova("antijogo, entregou o round", "")
