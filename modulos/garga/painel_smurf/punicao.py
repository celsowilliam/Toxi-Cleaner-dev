"""Punir pelo Painel de Smurf: a página só PEDE; quem executa é o app Garga, pelo mesmo caminho da tela Smurf
(`_iniciar_enforcement`: mesmos contadores, planilha, login e travas).

Regras (ação real e sem volta: na dúvida, não executa e não grava nada):
- a página NUNCA manda IDs de conta: manda letras ("A é o smurf, B é a principal"). O servidor traduz para as contas a
  partir do que ele mesmo leu (`EstadoPar`), então o pop-up e a punição falam das mesmas contas;
- dois passos: `preparar` valida tudo e devolve o resumo com um pedido de uso único e validade curta; `confirmar` só
  executa esse pedido, uma vez, se as contas continuam as mesmas;
- smurf já banido, Admin GC que não deu para ler, conta mal lida ou leitura em andamento: recusa;
- sem a ponte do app ligada (`ponte=None`), nada é executado.
"""
import logging
import re
import secrets
import threading
import time
from datetime import datetime, timedelta

log = logging.getLogger("garga.painel_smurf")

LETRAS = "ABCDEF"
DECISOES = ("punir_principal", "sem_punir_principal", "nao_punir")
VALIDADE_PEDIDO_SEG = 120
MAX_PEDIDOS = 8
TRAVA_DUPLO_CLIQUE_SEG = 15        # depois de aceitar uma execução, nenhuma outra entra por este tempo
JA_PUNIDO_SEG = 30 * 60            # contas de uma punição aceita: nenhum pedido novo para elas por este tempo
LEITURA_MAX_SEG = 5 * 60           # confirmar só com as contas envolvidas lidas há até 5 min
CAMPOS_COMPARADOS = ("decisao", "steams", "modo", "main_id", "smurfs_ids", "nivel", "main_inativa", "so_observacao")
_STEAM = re.compile(r"\d{17}")


def _eh_letra(x, letras):
    """Exatamente UMA letra do quadro. Sem isso `"AB" in "AB"` e `None in "AB"` enganam a checagem."""
    return isinstance(x, str) and len(x) == 1 and x in letras


def _conta(foto, letra):
    return (foto.get("contas") or {}).get(letra) or {}


def _nome(foto, letra):
    return (_conta(foto, letra).get("emac") or {}).get("nick") or f"Conta {letra}"


MSG_OUTRA_ABA = ("O par desta aba não é o que o app leu por último (outra aba abriu outro par). "
                 "Abra o par de novo nesta aba e decida.")


def par_da_pagina_confere(corpo, steams):
    """A página manda os Steams que está MOSTRANDO. O estado lido no servidor é um só para todas as abas: sem esta
    conferência, o botão de uma aba punia ou marcava o par que outra aba abriu depois."""
    pagina = corpo.get("steams") if isinstance(corpo, dict) else None
    return isinstance(pagina, list) and all(isinstance(x, str) for x in pagina) and list(pagina) == list(steams)


def montar_pedido(corpo, foto, niveis, nivel_padrao=None):
    """Valida o pedido da página contra o estado lido pelo servidor. Devolve (pedido, resumo) ou levanta ValueError com
    a frase para mostrar. `pedido` é o que o app executa; `resumo` é o que o pop-up mostra."""
    decisao = corpo.get("decisao")
    if decisao not in DECISOES:
        raise ValueError("Escolha o que fazer: punir a principal, sem punir a principal ou não punir.")
    steams = list(foto.get("steams") or [])
    if foto.get("estado") != "pronto" or len(steams) < 2 or not all(_STEAM.fullmatch(str(s)) for s in steams):
        raise ValueError("Espere a leitura das contas terminar (todas precisam estar lidas) antes de decidir.")
    if not par_da_pagina_confere(corpo, steams):
        raise ValueError(MSG_OUTRA_ABA)
    letras = LETRAS[:len(steams)]

    do_painel = foto.get("id") is not None       # par da lista de pares de voz (o Comparar contas não tem par no EMAC)
    if decisao == "nao_punir":
        return ({"decisao": decisao, "steams": steams},
                {"decisao": decisao, "titulo": "Não punir", "linhas": [], "avisos": [],
                 "mensagem": "Nenhuma conta será alterada." + (
                     ' O par sai da lista e é marcado "Não" (não é smurf) no EMAC.' if do_painel else "")})

    principal = corpo.get("principal")
    smurfs = corpo.get("smurfs")
    if not _eh_letra(principal, letras):
        raise ValueError("Escolha qual é a conta principal.")
    if not isinstance(smurfs, list) or not smurfs:
        raise ValueError("Escolha pelo menos uma conta smurf.")
    if not all(_eh_letra(x, letras) for x in smurfs) or len(set(smurfs)) != len(smurfs):
        raise ValueError("As contas smurf escolhidas são inválidas.")
    if principal in smurfs:
        raise ValueError("A conta principal não pode ser também smurf.")

    envolvidas = [principal, *smurfs]
    for letra in envolvidas:
        if not _conta(foto, letra).get("emac"):
            raise ValueError(f"A conta {letra} não foi lida direito (EMAC). Use Reler antes de punir.")
    for letra in smurfs:
        admin = _conta(foto, letra).get("admin")
        if admin is None:
            raise ValueError(f"Não consegui ler o Admin GC da conta {letra}, então não sei se ela já está banida. "
                             "Use Reler antes de punir.")
        if admin.get("banido") is True:
            raise ValueError(f"A conta {letra} já está banida.")

    # "Só observação": a smurf é banida e a principal recebe SÓ a observação (passou de 1 mês). Vale o mesmo modo do
    # motor que "Sem punir a principal": nenhum cartão, ban ou alerta na principal.
    so_obs, quer_inativa = corpo.get("so_observacao", False), corpo.get("principal_inativa", False)
    if not isinstance(so_obs, bool) or not isinstance(quer_inativa, bool):
        raise ValueError("Opções da principal inválidas.")
    if so_obs and quer_inativa:
        raise ValueError('Escolha só uma opção: "só observação" ou "principal inativa (vira alerta)".')
    if so_obs and decisao != "punir_principal":
        raise ValueError("Opções da principal inválidas.")
    punir = decisao == "punir_principal" and not so_obs
    nivel = None
    if punir:
        validos = {str(v) for v, _ in niveis}
        nivel = str(corpo.get("nivel") or nivel_padrao or "")
        if nivel not in validos:
            raise ValueError("Escolha o nível de punição da principal.")
    inativa = quer_inativa if punir else False
    rotulo_nivel = dict((str(v), r) for v, r in niveis).get(nivel, "")

    avisos = []
    if (_conta(foto, principal).get("admin") or {}).get("banido") is True:
        avisos.append(f"A conta principal {principal} já está banida.")
    linhas = []
    for letra in letras:
        steam = steams[letras.index(letra)]
        if letra == principal:
            if punir:
                acao = f"Punir: cartão {rotulo_nivel}" + (" (inativa: alerta)" if inativa else "")
            else:
                acao = ("Principal: só observação (sem punição, cartão ou alerta)" if so_obs
                        else "Sem punição: só uma observação com o link das secundárias")
            papel = "principal"
        elif letra in smurfs:
            papel, acao = "smurf", "Banir (permaban automático)"
        else:
            papel, acao = "fora", "Não será alterada"
        linhas.append({"letra": letra, "nick": _nome(foto, letra), "steam": steam, "papel": papel, "acao": acao})

    pedido = {
        "decisao": decisao, "steams": steams,
        "modo": "smurf" if punir else "smurf_sem_punicao",
        "main_id": steams[letras.index(principal)],
        "smurfs_ids": [steams[letras.index(x)] for x in smurfs],
        "nivel": nivel, "main_inativa": inativa, "so_observacao": so_obs,
    }
    resumo = {"decisao": decisao, "titulo": ("Punir a principal" if punir else
                                              "Principal: só observação" if so_obs else "Sem punir a principal"),
              "linhas": linhas, "avisos": avisos,
              "mensagem": "A ação é executada no site da GC e não pode ser desfeita." + (
                  ' Quando terminar com as smurfs banidas, o par é marcado "Sim" no EMAC e sai da lista.'
                  if do_painel else "")}
    return pedido, resumo


def idade_leitura(lido_em, agora):
    """'HH:MM:SS' (hora da leitura de verdade, guardada com a conta) -> segundos até `agora`. None se não der para ler.
    Leitura "no futuro" é de ontem (virou a meia-noite)."""
    try:
        h = datetime.strptime(str(lido_em), "%H:%M:%S").time()
    except (TypeError, ValueError):
        return None
    lido = datetime.combine(agora.date(), h)
    if lido > agora:
        lido -= timedelta(days=1)
    return (agora - lido).total_seconds()


class Punicao:
    """Pedidos de punição do Painel. `ponte` é o app: opcoes(), pode_executar(), executar(pedido), execucao()."""

    def __init__(self, ponte=None, relogio=time.monotonic, agora=datetime.now):
        self.ponte = ponte
        self._relogio = relogio
        self._agora = agora
        # steam -> (instante, "HH:MM") das punições aceitas. SÓ NA MEMÓRIA: reabrir o app apaga a barreira de 30 min
        # (ressalva do Cyber). O registro compartilhado de ações aplicadas do app novo (Atlas) cobre isso.
        self._punidas = {}
        self._trava = threading.Lock()
        self._pedidos = {}              # token -> {"pedido", "criado"}
        self._travado_ate = 0.0
        self.ultimo_pedido = None       # o último aceito pelo app (o servidor vigia o fim para marcar no EMAC)

    # ---------------------------------------------------------------- leitura
    def opcoes(self):
        if self.ponte is None:
            return {"ligado": False, "niveis": [], "nivel_padrao": None, "execucao": None}
        o = self.ponte.opcoes()
        return {"ligado": True, "niveis": [{"valor": v, "rotulo": r} for v, r in o["niveis"]],
                "nivel_padrao": o.get("nivel_padrao"), "execucao": self.ponte.execucao()}

    # ---------------------------------------------------------------- passo 1: preparar
    def preparar(self, corpo, foto):
        if self.ponte is None:
            return 501, {"ok": False, "erro": "A punição pelo Painel não está ligada neste app."}
        o = self.ponte.opcoes()
        try:
            pedido, resumo = montar_pedido(corpo, foto, o["niveis"], o.get("nivel_padrao"))
        except ValueError as e:
            return 400, {"ok": False, "erro": str(e)}
        ja = self._ja_punida(pedido)
        if ja:
            return 409, {"ok": False, "erro": ja}
        if pedido["decisao"] == "nao_punir":
            log.info("Painel de Smurf: par marcado como não punir (nenhuma conta alterada)")
            return 200, {"ok": True, "sem_acao": True, "resumo": resumo}
        agora = self._relogio()
        token = secrets.token_urlsafe(24)
        with self._trava:
            self._pedidos = {t: p for t, p in self._pedidos.items() if agora - p["criado"] <= VALIDADE_PEDIDO_SEG}
            while len(self._pedidos) >= MAX_PEDIDOS:
                self._pedidos.pop(next(iter(self._pedidos)))
            self._pedidos[token] = {"pedido": pedido, "corpo": dict(corpo), "criado": agora}
        return 200, {"ok": True, "token": token, "validade_seg": VALIDADE_PEDIDO_SEG, "resumo": resumo}

    # ---------------------------------------------------------------- passo 2: confirmar
    def confirmar(self, corpo, foto):
        if self.ponte is None:
            return 501, {"ok": False, "erro": "A punição pelo Painel não está ligada neste app."}
        token = corpo.get("token")
        agora = self._relogio()
        with self._trava:
            if agora < self._travado_ate:
                return 409, {"ok": False, "erro": "Já existe uma punição em andamento. Espere terminar."}
            guardado = self._pedidos.pop(token, None) if isinstance(token, str) else None     # uso único
            if guardado is None or agora - guardado["criado"] > VALIDADE_PEDIDO_SEG:
                return 410, {"ok": False, "erro": "Este pedido expirou. Decida de novo para ver o resumo."}
            pedido = guardado["pedido"]
            if not par_da_pagina_confere(corpo, pedido["steams"]):
                return 409, {"ok": False, "erro": MSG_OUTRA_ABA}
            if foto.get("estado") != "pronto" or list(foto.get("steams") or []) != pedido["steams"]:
                return 409, {"ok": False, "erro": "As contas mudaram desde o resumo. Decida de novo."}
            erro = self._revalidar(guardado, foto)
            if erro:
                return 409, {"ok": False, "erro": erro}
            pode, motivo = self.ponte.pode_executar()
            if not pode:
                return 409, {"ok": False, "erro": motivo}
            self._travado_ate = agora + TRAVA_DUPLO_CLIQUE_SEG       # antes de entregar ao app: duplo clique não passa
            try:
                aceito, motivo = self.ponte.executar(pedido)
            except Exception:
                log.exception("Painel de Smurf: a ponte do app falhou ao aceitar a punição")
                aceito, motivo = False, "O app não conseguiu iniciar a punição. Nada foi aplicado."
            if not aceito:
                self._travado_ate = 0.0
                return 409, {"ok": False, "erro": motivo}
            self.ultimo_pedido = pedido
            instante, hora = self._relogio(), self._agora().strftime("%H:%M")
            for steam in [pedido["main_id"], *pedido["smurfs_ids"]]:
                self._punidas[steam] = (instante, hora)
        log.info("Painel de Smurf: punição aceita pelo app (modo %s, %d smurf(s))", pedido["modo"],
                 len(pedido["smurfs_ids"]))
        return 202, {"ok": True}

    def execucao(self):
        return (self.ponte.execucao() if self.ponte is not None else None)

    # ---------------------------------------------------------------- travas extras (revisão do Cyber)
    def _ja_punida(self, pedido):
        """Frase de recusa se alguma conta do pedido entrou numa punição aceita há menos de 30 min. A ficha na tela
        não muda depois de punir (o smurf continua "não banido" nela): sem isto, dava para punir o par de novo."""
        agora = self._relogio()
        with self._trava:
            self._punidas = {s: v for s, v in self._punidas.items() if agora - v[0] <= JA_PUNIDO_SEG}
            horas = [self._punidas[s][1] for s in pedido.get("steams") or [] if s in self._punidas]
        if horas:
            return f"Este par já foi punido às {min(horas)}. Não dá para punir de novo agora."
        return None

    def _revalidar(self, guardado, foto):
        """No confirmar: refaz o pedido com a ficha ATUAL e exige o mesmo pedido do resumo, com as contas envolvidas
        lidas há até 5 min. Chamar com a trava."""
        o = self.ponte.opcoes()
        try:
            novo, _ = montar_pedido(guardado["corpo"], foto, o["niveis"], o.get("nivel_padrao"))
        except ValueError as e:
            return f"{e} Decida de novo."
        velho = guardado["pedido"]
        if any(novo.get(k) != velho.get(k) for k in CAMPOS_COMPARADOS):
            return "As contas mudaram desde o resumo. Decida de novo."
        agora = self._agora()
        letras = LETRAS[:len(velho["steams"])]
        for steam in [velho["main_id"], *velho["smurfs_ids"]]:
            letra = letras[velho["steams"].index(steam)]
            idade = idade_leitura(_conta(foto, letra).get("lido_em"), agora)
            if idade is None or idade > LEITURA_MAX_SEG:
                return f"A leitura da conta {letra} tem mais de 5 minutos. Use Reler e decida de novo."
        agora_m = self._relogio()
        for steam in [velho["main_id"], *velho["smurfs_ids"]]:
            v = self._punidas.get(steam)
            if v and agora_m - v[0] <= JA_PUNIDO_SEG:
                return f"Este par já foi punido às {v[1]}. Não dá para punir de novo agora."
        return None
