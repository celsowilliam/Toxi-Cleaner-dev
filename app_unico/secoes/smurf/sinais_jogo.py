"""Faixa "Jogo" do Smurf único: sinais tirados das partidas de lobby das contas. PURO: recebe listas já lidas, não abre nada.

Cada sinal devolve {"id", "rotulo", "estado", ...}; `estado` é "sim", "nao" ou "nao_consegui_ler". Sinal sem leitura (lista
ausente, partida mal formada, conta sem nenhuma partida na janela) NUNCA vira "nao": vira "nao_consegui_ler", porque "nunca
jogaram juntos" sem ter lido as partidas seria falso.

- jogaram_juntos: o mesmo ID de partida nas duas contas, nos últimos 4 meses (janela do pedido do Celso).
- mesmo_horario_partidas_diferentes: as duas contas jogando AO MESMO TEMPO em partidas diferentes. Uma pessoa só não joga
  duas partidas ao mesmo tempo: indica duas pessoas (compartilhamento de conta), e não a mesma pessoa em duas contas.
- uma_acaba_outra_comeca: uma conta termina e a outra começa em minutos (a mesma pessoa trocando de conta).

A leitura em si (`partidas.ler_partidas`) e o cruzamento de horários (`partidas.cruzar`) são do Painel e entram por import.
Dado de terceiros (times, jogadores) nunca passa por aqui: só ID de partida e horário.
"""
import calendar
from datetime import datetime

from modulos.garga.painel_smurf import partidas

MESES_JANELA = 4
SIM, NAO, SEM_LEITURA = "sim", "nao", "nao_consegui_ler"
FORCAS = ("nenhum", "fraco", "medio", "forte")          # quanto o sinal reforça a suspeita de smurf ou de compartilhamento


def com_forca(sinal, forca, porque):
    """Põe `forca` e `porque` (1 frase curta, sem nick, ID nem Steam) no sinal."""
    assert forca in FORCAS
    return {**sinal, "forca": forca, "porque": porque}


def resumo_da_faixa(sinais):
    """{forca, porque} do par: a maior força entre os sinais, com o porquê do primeiro que a tem. Tudo sem leitura: nenhum."""
    lidos = [s for s in sinais if s.get("estado") in (SIM, NAO)]
    if not lidos:
        return {"forca": "nenhum", "porque": "Não consegui ler esta faixa."}
    melhor = max(lidos, key=lambda s: FORCAS.index(s["forca"]))
    return {"forca": melhor["forca"], "porque": melhor["porque"]}


def _menos_meses(data, meses):
    indice = data.year * 12 + (data.month - 1) - meses
    ano, mes = divmod(indice, 12)
    dia = min(data.day, calendar.monthrange(ano, mes + 1)[1])
    return data.replace(year=ano, month=mes + 1, day=dia)


def _na_janela(lista, hoje, meses):
    """Partidas cujo início está nos últimos `meses` meses. ValueError se a lista faltar ou uma partida vier sem id ou
    sem início válido."""
    if not isinstance(lista, list):
        raise ValueError("lista de partidas ausente")
    corte = _menos_meses(hoje, meses)
    saida = []
    for p in lista:
        try:
            inicio = datetime.strptime(p["inicio"], "%Y-%m-%dT%H:%M:%S")
            str(p["id"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("partida inválida") from None
        if corte <= inicio <= hoje:
            saida.append(p)
    return saida


def _sem_leitura(sinal_id, rotulo, motivo):
    return com_forca({"id": sinal_id, "rotulo": rotulo, "estado": SEM_LEITURA, "motivo": motivo}, "nenhum",
                     f"Não consegui ler: {motivo}.")


def _preparar(partidas_a, partidas_b, hoje, meses):
    a, b = _na_janela(partidas_a, hoje, meses), _na_janela(partidas_b, hoje, meses)
    if not a and not b:
        raise ValueError("nenhuma partida na janela")
    return a, b


def jogaram_juntos(partidas_a, partidas_b, hoje, meses=MESES_JANELA):
    rotulo = f"Jogaram juntos nos últimos {meses} meses"
    try:
        a, b = _preparar(partidas_a, partidas_b, hoje, meses)
    except ValueError as e:
        return _sem_leitura("jogaram_juntos", rotulo, str(e))
    juntas = sorted({str(p["id"]) for p in a} & {str(p["id"]) for p in b})
    sinal = {"id": "jogaram_juntos", "rotulo": rotulo, "estado": SIM if juntas else NAO, "partidas": juntas,
             "total": len(juntas), "meses": meses}
    if juntas:      # a mesma pessoa não joga com a própria outra conta: afasta smurf
        return com_forca(sinal, "nenhum", f"Jogaram juntos {len(juntas)} vez(es): não parecem a mesma pessoa.")
    return com_forca(sinal, "medio", f"Nunca jogaram juntos nos últimos {meses} meses, como duas contas da mesma pessoa.")


def mesmo_horario_partidas_diferentes(partidas_a, partidas_b, hoje, meses=MESES_JANELA):
    rotulo = "Mesmo horário em partidas diferentes (compartilhamento de conta)"
    try:
        a, b = _preparar(partidas_a, partidas_b, hoje, meses)
        cruz = partidas.cruzar(a, b)
    except ValueError as e:
        return _sem_leitura("mesmo_horario_partidas_diferentes", rotulo, str(e))
    sobrepostas = cruz["sobrepostas"]       # já sem as partidas que as duas contas jogaram juntas
    sinal = {"id": "mesmo_horario_partidas_diferentes", "rotulo": rotulo, "estado": SIM if sobrepostas else NAO,
             "sobrepostas": sobrepostas, "total": len(sobrepostas),
             "minutos_juntos": round(sum(s["minutos_juntos"] for s in sobrepostas), 1),
             # partida sem horário de fim não entra na conta: a resposta "não" vale só para as que têm fim
             "partidas_sem_fim": len(cruz["sem_fim"]), "meses": meses}
    if not sobrepostas:
        return com_forca(sinal, "nenhum", "Nunca jogaram ao mesmo tempo em partidas diferentes.")
    forca = "forte" if len(sobrepostas) >= 2 else "medio"
    return com_forca(sinal, forca, f"Jogaram ao mesmo tempo em partidas diferentes ({len(sobrepostas)} vez(es)): duas pessoas usando as contas.")


def uma_acaba_outra_comeca(partidas_a, partidas_b, hoje, meses=MESES_JANELA):
    rotulo = "Uma conta termina e a outra começa em minutos"
    try:
        a, b = _preparar(partidas_a, partidas_b, hoje, meses)
        cruz = partidas.cruzar(a, b)
    except ValueError as e:
        return _sem_leitura("uma_acaba_outra_comeca", rotulo, str(e))
    seq = cruz["sequencias"]
    sinal = {"id": "uma_acaba_outra_comeca", "rotulo": rotulo, "estado": SIM if seq else NAO, "sequencias": seq,
             "total": len(seq), "meses": meses}
    if not seq:
        return com_forca(sinal, "nenhum", "Nenhuma conta começa logo depois de a outra terminar.")
    return com_forca(sinal, "forte" if len(seq) >= 3 else "medio",
                     f"Uma conta começa minutos depois de a outra terminar ({len(seq)} vez(es)): uma pessoa trocando de conta.")


def faixa_jogo(partidas_a, partidas_b, hoje, meses=MESES_JANELA):
    """A faixa 'Jogo' de um par de contas: os três sinais, na ordem em que o staff lê."""
    sinais = [jogaram_juntos(partidas_a, partidas_b, hoje, meses),
              mesmo_horario_partidas_diferentes(partidas_a, partidas_b, hoje, meses),
              uma_acaba_outra_comeca(partidas_a, partidas_b, hoje, meses)]
    return {"faixa": "jogo", "meses": meses, **resumo_da_faixa(sinais), "sinais": sinais}


def faixa_jogo_do_resultado(foto_cruzamento, hoje, meses=MESES_JANELA):
    """Da foto do `EstadoCruzamento` (resultado com `partidas` por letra) para a faixa de cada par de contas. Sem resultado
    pronto, devolve 'nao_consegui_ler' e nenhum par."""
    foto = foto_cruzamento or {}
    resultado = foto.get("resultado") if foto.get("estado") == "pronto" else None
    por_letra = (resultado or {}).get("partidas") or {}
    letras = list((resultado or {}).get("contas") or [])
    if len(letras) < 2:
        return {"estado": SEM_LEITURA, "porque": "Ainda não li as partidas das contas.", "pares": []}
    pares = []
    for i, x in enumerate(letras):
        for y in letras[i + 1:]:
            pares.append({"a": x, "b": y, **faixa_jogo(por_letra.get(x), por_letra.get(y), hoje, meses)})
    return {"estado": "pronto", "pares": pares}
