from modulos.toxi.bot import evidence


def test_racismo_sem_link_passa():
    assert evidence.racismo_sem_prova("ele chamou de macaco no chat", "")
    assert evidence.racismo_sem_prova("Foi racista", "demo da partida")


def test_com_link_nao_passa():
    assert not evidence.racismo_sem_prova("racista", "https://imgur.com/a/abc")


def test_palavra_dentro_de_outra_nao_pega():
    for texto in ("ele pretextou lag", "negociou o round", "antijogo, entregou o round", "japanês no time", "racionou a grana"):
        assert not evidence.racismo_sem_prova(texto, ""), texto


def test_lista_aprovada_pelo_celso():
    for texto in ("chamou de preto", "falou pretinho no chat", "disse negro fedido", "criolo", "CRIOULA", "neguinho", "negão do time",
                  "m4c4c0 no chat", "N1GGER", "volta pra África", "volta pra senzala", "ele é gorila", "japa de merda", "racial"):
        assert evidence.racismo_sem_prova(texto, ""), texto


def test_acento_e_maiusculas_nao_atrapalham():
    assert evidence.racismo_sem_prova("Disse que o NEGÃO sabia", "demo")
