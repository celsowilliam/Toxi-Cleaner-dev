"""O formulário de punição do Garga e a decisão do Painel de Smurf, validados e guardados como um RASCUNHO.

Mesmas regras de `modulos/garga/main.py` (`_ler_config_banimento` e `_config_*`) e de `painel_smurf/punicao.montar_pedido`.
Nada aqui abre navegador nem executa: o resultado é um rascunho imutável, com um identificador opaco (`c_...`). A ação só
existe depois, por `/api/acao/preparar` e `/api/acao/confirmar`, que recebem o identificador e as letras, nunca as contas.

Valor fora da lista fechada (nível, motivo, alerta, modalidade) é recusado: nunca há padrão silencioso.
Nada vai para log. Os rascunhos ficam só na memória deste processo.
"""
from __future__ import annotations

import copy
import hashlib
import re
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Mapping, Optional, Tuple

from app_unico.contrato import ErroDeRota
from modulos.garga import core
from modulos.garga.alertas import ALERTAS, ROTULOS_OBSERVACAO
from modulos.garga.painel_smurf import punicao

# um caractere por conta (o resto do código conta com isso): A-Z, a-z e letras gregas
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz" + "".join(map(chr, range(0x3B1, 0x3CA))) + "ΓΔΘΛΞΠΣΦΨΩБГДЖЗИЙЛПЦЧШЭЮЯ"[:100 - 52 - 25]
MAX_CONTAS = 12                      # limite por pedido no app (o Garga antigo não tinha limite)
MAX_ALERTA = 100                     # alerta só manda mensagem: o Celso pediu até 100
VALIDADE_S = 30 * 60
MAX_RASCUNHOS = 20
DECISAO = "aplicar"                  # a única decisão: o que fazer está todo no rascunho
GARGA, SMURF = "garga.punir", "smurf.punir"
_SEP = re.compile(r"[\s,;\-]+")      # o mesmo `separar_tokens` do Garga
_CHAVE_MARCA = secrets.token_bytes(16)
MAX = {"obs": 1000, "prova": 500, "descricao": 1000, "assunto": 200, "texto": 4000, "ids": 6000}

# (id, nome, explicação, tipo de ação, modo do motor): os mesmos nomes do seletor antigo
MODALIDADES = (
    ("smurf", "Smurf e punir a principal", "Bane as smurfs e dá cartão na conta principal.", SMURF, core.MODO_SMURF),
    ("smurf_sem_punicao", "Smurf sem punir a principal", "Bane as smurfs. A principal só recebe uma observação.",
     SMURF, core.MODO_SMURF_SEM_PUNICAO),
    ("inversao", "Inverter punição", "Desbane a conta punida, dá cartão nela e bane a outra como smurf.", SMURF,
     core.MODO_INVERSAO),
    ("compartilhamento", "Compartilhamento de conta", "Dá cartão nas contas que compartilharam o acesso.", GARGA,
     core.MODO_COMPARTILHAMENTO),
    ("toxicidade", "Toxicidade", "Dá cartão ou ban por algo que o jogador disse ou fez.", GARGA, core.MODO_TOXICIDADE),
    ("alerta", "Alerta", "Manda uma mensagem ao jogador, sem punição.", GARGA, core.MODO_ALERTA),
)
CAMPOS = {                            # campos do corpo, além de modalidade, admin_id e invisivel
    "smurf": ("principal", "smurfs", "obs_principal", "obs_smurfs", "nivel", "principal_inativa", "motivo_ban"),
    "smurf_sem_punicao": ("principal", "smurfs", "obs_principal", "obs_smurfs", "motivo_ban"),
    "inversao": ("conta_atual", "contas_novas", "observacao", "nivel", "principal_inativa", "motivo_ban"),
    "compartilhamento": ("contas", "observacao", "nivel"),
    "toxicidade": ("reportante", "partida", "motivo_id", "descricao", "prova", "jogadores", "motivo_ban", "nota_limpa"),
    "alerta": ("alerta", "assunto", "texto", "contas"),
}
CAMPOS_PAR = ("marca", "principal", "smurfs", "nivel", "principal_inativa", "so_observacao", "motivo_ban")
# o que a tela pré-seleciona em cada modalidade que bane; o pedido sempre manda o escolhido
MOTIVO_BAN_PADRAO = {"smurf": core.MOTIVO_SMURF, "smurf_sem_punicao": core.MOTIVO_SMURF, "inversao": core.MOTIVO_SMURF,
                     "toxicidade": core.MOTIVO_TOXICIDADE_BAN}


@dataclass(frozen=True)
class Rascunho:
    caso: str
    modalidade: str
    tipo: str
    cfg: Mapping            # o `cfg` do motor (os mesmos nomes de `GargaEnforcer`), com as contas como o staff digitou
    contas: Mapping         # letra -> conta que RECEBE gravação (Steam64 ou ID da GC)
    linhas: Tuple           # ({letra, papel, entrada, acao},) na ordem das letras
    textos: Mapping         # o que a confirmação mostra além das contas
    avisos: Tuple
    origem: str             # "manual" ou "par"
    criado: float


_rascunhos: Dict[str, Rascunho] = {}
_trava = threading.Lock()
_agora = time.time


def _erro(codigo: str, status: int = 400):
    raise ErroDeRota(status, codigo)


def _texto(corpo, campo, limite, obrigatorio="") -> str:
    v = corpo.get(campo, "")
    if not isinstance(v, str) or len(v) > MAX[limite]:
        _erro("campo_invalido")
    v = v.strip()
    if obrigatorio and not v:
        _erro(obrigatorio)
    return v


def _bool(corpo, campo) -> bool:
    v = corpo.get(campo, False)
    if not isinstance(v, bool):
        _erro("campo_invalido")
    return v


def _conta(texto, codigo="conta_invalida") -> str:
    limpo = core.extrair_id_limpo(texto)
    if not limpo:
        _erro(codigo)
    return limpo


def _contas(corpo, campo, vazio="contas_vazias") -> List[str]:
    bruto = _texto(corpo, campo, "ids", vazio)
    ids = [_conta(t) for t in _SEP.split(bruto) if t]
    if not ids:
        _erro(vazio)
    return ids


def _sem_repetir(ids):
    if len(set(ids)) != len(ids):
        _erro("conta_repetida")
    return ids


def _nivel(valor, com_ban=False) -> str:
    validos = [v for v, _ in core.NIVEIS_PUNICAO] + ([core.NIVEL_BAN] if com_ban else [])
    if not isinstance(valor, str) or valor not in validos:
        _erro("nivel_invalido")
    return valor


def _rotulo_nivel(nivel) -> str:
    if nivel == core.NIVEL_BAN:
        return "Ban permanente"
    return "Cartão " + dict(core.NIVEIS_PUNICAO)[nivel]


def _motivo_ban(corpo) -> str:
    v = corpo.get("motivo_ban", "")
    if v == "":
        _erro("motivo_ban_obrigatorio")
    if not isinstance(v, str) or v not in dict(core.MOTIVOS_BAN):
        _erro("motivo_ban_invalido")
    return v


def _base(modo, admin_id, invisivel) -> dict:
    return {"modo": modo, "admin_id": admin_id, "prova": "", "nivel_punicao": core.NIVEL_PADRAO, "main_inativa": False,
            "punir_principal": True, "invisivel": invisivel, "main_id": "", "smurfs_ids": [], "obs_principal": "",
            "obs_smurfs": "", "nivel_por_alvo": {}, "toxicidade": {}}


def _acao_principal(punir, nivel, inativa) -> str:
    if not punir:
        return "Principal: só observação (sem punição, cartão ou alerta)"
    return _rotulo_nivel(nivel) + (" (inativa: alerta)" if inativa else "")


# ----------------------------------------------------------------- uma modalidade por função
# cada uma devolve (cfg, [(conta, papel, ação)], textos, avisos), na ordem em que o motor grava

def _smurf(corpo, cfg, punir: bool):
    principal = _conta(_texto(corpo, "principal", "ids", "principal_vazia"), "principal_invalida")
    smurfs = _sem_repetir(_contas(corpo, "smurfs", "smurf_vazia"))
    if principal in smurfs:
        _erro("principal_e_smurf")
    nivel = _nivel(corpo.get("nivel")) if punir else core.NIVEL_PADRAO
    inativa = _bool(corpo, "principal_inativa") if punir else False
    cfg.update(main_id=principal, smurfs_ids=smurfs, punir_principal=punir, nivel_punicao=nivel, main_inativa=inativa,
               obs_principal=_texto(corpo, "obs_principal", "obs"), obs_smurfs="")          # a nota da smurf é só "Conta principal: <URL>"
    linhas = [(s, "smurf", "Banir (permaban automático)") for s in smurfs]
    linhas.append((principal, "principal", _acao_principal(punir, nivel, inativa)))
    return cfg, linhas, {"obs_principal": cfg["obs_principal"], "obs_smurfs": cfg["obs_smurfs"]}, []


def _inversao(corpo, cfg):
    atual = _conta(_texto(corpo, "conta_atual", "ids", "conta_atual_invalida"), "conta_atual_invalida")
    novas = _sem_repetir(_contas(corpo, "contas_novas", "conta_nova_vazia"))
    if atual in novas:
        _erro("principal_e_smurf")
    nivel = _nivel(corpo.get("nivel"))
    inativa = _bool(corpo, "principal_inativa")
    nota = _texto(corpo, "observacao", "obs")
    cfg.update(main_id=atual, smurfs_ids=novas, obs_principal=nota, nivel_punicao=nivel, main_inativa=inativa)
    linhas = [(atual, "principal", "Desbanir e " + _acao_principal(True, nivel, inativa))]
    linhas += [(s, "smurf", "Banir (permaban automático)") for s in novas]
    return cfg, linhas, {"observacao": nota}, []


def _compartilhamento(corpo, cfg):
    ids = _sem_repetir(_contas(corpo, "contas"))
    nivel = _nivel(corpo.get("nivel"))
    obs = _texto(corpo, "observacao", "obs")
    cfg.update(smurfs_ids=ids, obs_smurfs=obs, nivel_punicao=nivel)
    return cfg, [(i, "compartilhou", _rotulo_nivel(nivel)) for i in ids], {"observacao": obs}, []


def _toxicidade(corpo, cfg):
    reportante_txt = _texto(corpo, "reportante", "ids", "reportante_invalido")
    # vários denunciantes: só IDs da GC, separados por vírgula; um item errado e nada é montado
    varios = [t for t in re.split(r"[,;\s]+", reportante_txt) if t]
    extras = {}
    if len(varios) > 1:
        if not all(re.fullmatch(r"\d{4,8}", t) for t in varios):
            _erro("reportante_invalido")
        varios = list(dict.fromkeys(varios))
        reportante, reportante_txt = varios[0], ", ".join(varios)
        if len(varios) > 1:
            extras["reportantes"] = ",".join(varios)          # o campo do site no cartão; registro e histórico seguem com o 1º
    else:
        reportante = _conta(reportante_txt, "reportante_invalido")
    if core.eh_id_steam(reportante):
        _erro("toxicidade_so_id_gc")
    partida_txt = _texto(corpo, "partida", "ids")
    numeros = re.findall(r"\d+", partida_txt)
    if partida_txt and not numeros:
        _erro("partida_invalida")
    descricao = _texto(corpo, "descricao", "descricao", "descricao_vazia")
    if corpo.get("nota_limpa") is True:                       # cartão pelo report: a observação não repete quem denunciou
        extras["sem_reportante_na_nota"] = True
    prova = _texto(corpo, "prova", "prova", "prova_vazia")
    jogadores = corpo.get("jogadores")
    if not isinstance(jogadores, list) or not jogadores or len(jogadores) > MAX_CONTAS:
        _erro("jogadores_invalidos")
    alvos, niveis = [], {}
    for j in jogadores:
        if not isinstance(j, dict) or set(j) != {"conta", "nivel"} or not isinstance(j["conta"], str):
            _erro("jogadores_invalidos")
        alvo = _conta(j["conta"])
        if core.eh_id_steam(alvo):                          # Steam64 só se traduz pelo EMAC, que a toxicidade não usa
            _erro("toxicidade_so_id_gc")
        if alvo in niveis:
            _erro("conta_repetida")
        alvos.append(alvo)
        niveis[alvo] = _nivel(j["nivel"], com_ban=True)
    # o motivo de cartão só existe se alguém leva cartão; só ban vai sem ele (o site tem o próprio motivo de ban)
    motivo = ""
    if any(n != core.NIVEL_BAN for n in niveis.values()):
        motivo = corpo.get("motivo_id")
        if not isinstance(motivo, str) or motivo not in dict(core.MOTIVOS_PUNICAO):
            _erro("motivo_invalido")
    ban = {}
    if core.NIVEL_BAN in niveis.values():
        ban = {"motivo_ban": _motivo_ban(corpo)}
        # observação do ban, no formato da Análise: "<prova> - <o que falou> - <URL da partida> - <URL do reportante>"
        if "reportantes" in extras or not re.fullmatch(r"\d{4,8}", reportante):
            _erro("ban_um_reportante")
        if not numeros:
            _erro("ban_sem_partida")
        if not re.fullmatch(r"https?://\S+", prova.strip()):
            _erro("ban_prova_link")
        extras.update(partida_url=f"https://gamersclub.com.br/lobby/partida/{numeros[-1]}",
                      reportante_url=f"https://gamersclub.com.br/player/{reportante}")
    elif corpo.get("motivo_ban", "") != "":
        _erro("motivo_ban_sem_ban")
    cfg.update(ban)
    cfg.update(smurfs_ids=alvos, nivel_por_alvo=niveis, prova=prova, toxicidade={
        "motivo_id": motivo, "descricao": descricao, "partida_id": numeros[-1] if partida_txt else "",
        "partida_txt": partida_txt, "reportante_id": reportante, "reportante_txt": reportante_txt, **extras})
    textos = {"motivo": dict(core.MOTIVOS_PUNICAO).get(motivo, ""), "descricao": descricao, "prova": prova,
              "reportante": extras.get("reportantes", reportante), "partida": cfg["toxicidade"]["partida_id"], **ban}
    return cfg, [(a, "jogador", _rotulo_nivel(niveis[a])) for a in alvos], textos, []


# "Denúncia bem-sucedida" é só um agradecimento a quem denunciou: não vira observação na conta (nem print no Drive).
# Qualquer outro tipo, inclusive um novo que apareça, grava como sempre.
_SO_MENSAGEM = frozenset(a["nome"] for a in ALERTAS if a["chave"] in ("denuncia_ok", "denuncia_ok_smurfs"))


def sem_observacao(nome: str) -> bool:
    return nome in _SO_MENSAGEM


def _alerta(corpo, cfg):
    chave = corpo.get("alerta")
    padrao = next((a for a in ALERTAS if a["chave"] == chave), None)
    if padrao is None:
        _erro("alerta_invalido")
    # assunto e texto vazios = os do padrão; um só preenchido é edição pela metade (no antigo, os dois são obrigatórios)
    assunto, texto = _texto(corpo, "assunto", "assunto"), _texto(corpo, "texto", "texto")
    if bool(assunto) != bool(texto):
        _erro("mensagem_incompleta")
    editada = bool(assunto) and (assunto != padrao["assunto"].strip() or texto != padrao["texto"].strip())
    assunto, texto = (assunto, texto) if assunto else (padrao["assunto"], padrao["texto"])
    ids = list(dict.fromkeys(_contas(corpo, "contas")))
    cfg.update(smurfs_ids=ids, toxicidade={"nome": padrao["nome"], "obs": ROTULOS_OBSERVACAO.get(chave, padrao["nome"]),
                                           "assunto": assunto, "texto": texto, "sem_observacao": sem_observacao(padrao["nome"])})
    textos = {"mensagem": padrao["nome"] + (" (editada para este envio)" if editada else ""),
              "assunto": assunto, "texto": texto}
    return cfg, [(i, "jogador", "Enviar a mensagem") for i in ids], textos, []


# ----------------------------------------------------------------- Painel de Smurf (par aberto)
def marca_do_par(steams) -> str:
    """Identifica o par que o app leu, sem Steam: a tela devolve a marca da foto que está mostrando (duas abas)."""
    bruto = "|".join(str(s) for s in steams or []).encode("utf-8")
    return hashlib.blake2b(bruto, key=_CHAVE_MARCA, digest_size=16).hexdigest()


def _do_par(corpo, foto, cfg, modalidade, agora: datetime):
    steams = list(foto.get("steams") or [])
    if not steams or corpo.get("marca") != marca_do_par(steams):
        _erro("par_mudou", 409)
    pedido_pagina = {
        "decisao": "punir_principal" if modalidade == "smurf" or corpo.get("so_observacao") is True
                   else "sem_punir_principal",
        "steams": steams, "principal": corpo.get("principal"), "smurfs": corpo.get("smurfs"),
        "nivel": corpo.get("nivel"), "principal_inativa": corpo.get("principal_inativa", False),
        "so_observacao": corpo.get("so_observacao", False),
    }
    if modalidade == "smurf" and pedido_pagina["so_observacao"] is not True:
        _nivel(corpo.get("nivel"))
    try:
        pedido, resumo = punicao.montar_pedido(pedido_pagina, foto, core.NIVEIS_PUNICAO, None)
    except ValueError as e:                 # a frase do Painel é fixa e sem dado de jogador
        raise ErroDeRota(409, _codigo_do_painel(str(e))) from None
    if modalidade == "smurf_sem_punicao" and pedido["modo"] != "smurf_sem_punicao":
        _erro("modalidade_nao_confere")
    letras = punicao.LETRAS[:len(steams)]
    for steam in [pedido["main_id"], *pedido["smurfs_ids"]]:
        conta = (foto.get("contas") or {}).get(letras[steams.index(steam)]) or {}
        idade = punicao.idade_leitura(conta.get("lido_em"), agora)
        if idade is None or idade > punicao.LEITURA_MAX_SEG:
            _erro("leitura_velha", 409)
    punir = pedido["modo"] == "smurf"
    cfg.update(modo=core.MODO_SMURF if punir else core.MODO_SMURF_SEM_PUNICAO, main_id=pedido["main_id"],
               smurfs_ids=list(pedido["smurfs_ids"]), punir_principal=punir,
               nivel_punicao=pedido["nivel"] or core.NIVEL_PADRAO, main_inativa=punir and bool(pedido["main_inativa"]))
    linhas = [(s, "smurf", "Banir (permaban automático)") for s in pedido["smurfs_ids"]]
    linhas.append((pedido["main_id"], "principal",
                   _acao_principal(punir, cfg["nivel_punicao"], cfg["main_inativa"])))
    return cfg, linhas, {}, list(resumo["avisos"])


_FRASES = (("Admin GC", "admin_nao_lido"), ("já está banida", "smurf_ja_banida"), ("EMAC", "conta_nao_lida"),
           ("Espere a leitura", "leitura_em_andamento"), ("conta principal", "principal_invalida"),
           ("smurf", "smurf_invalida"), ("nível", "nivel_invalido"))


def _codigo_do_painel(frase: str) -> str:
    return next((codigo for trecho, codigo in _FRASES if trecho in frase), "pedido_invalido")


# ----------------------------------------------------------------- entrada
def criar(corpo: dict, foto_do_par=None) -> Rascunho:
    """Valida o corpo e guarda o rascunho. `foto_do_par()` só é chamada com `origem` = "par"."""
    modalidade = corpo.get("modalidade")
    achada = next((m for m in MODALIDADES if m[0] == modalidade), None)
    if achada is None:
        _erro("modalidade_invalida")
    origem = corpo.get("origem", "manual")
    if origem not in ("manual", "par") or (origem == "par" and modalidade not in ("smurf", "smurf_sem_punicao")):
        _erro("origem_invalida")
    campos = set(CAMPOS_PAR if origem == "par" else CAMPOS[modalidade])
    if set(corpo) - campos - {"modalidade", "origem", "admin_id", "invisivel"}:
        _erro("campos_invalidos")                       # campo a mais (steam, id, report...) é recusado
    admin = corpo.get("admin_id")
    if not isinstance(admin, str) or not re.fullmatch(r"\d{1,12}", admin.strip()):
        _erro("admin_invalido")
    cfg = _base(achada[4], admin.strip(), _bool(corpo, "invisivel"))
    if origem == "par":
        cfg, linhas, textos, avisos = _do_par(corpo, foto_do_par(), cfg, modalidade, datetime.now())
    elif modalidade in ("smurf", "smurf_sem_punicao"):
        cfg, linhas, textos, avisos = _smurf(corpo, cfg, modalidade == "smurf")
    else:
        monta = {"inversao": _inversao, "compartilhamento": _compartilhamento, "toxicidade": _toxicidade,
                 "alerta": _alerta}[modalidade]
        cfg, linhas, textos, avisos = monta(corpo, cfg)
    if modalidade in ("smurf", "smurf_sem_punicao", "inversao"):        # as três banem
        cfg["motivo_ban"] = _motivo_ban(corpo)
        textos = {**textos, "motivo_ban": cfg["motivo_ban"]}
    if len(linhas) > (MAX_ALERTA if modalidade == "alerta" else MAX_CONTAS):
        _erro("contas_demais")
    # o modo do par pode ser "sem punir" (só observação) mesmo pedido pela modalidade "smurf": vale o que será feito
    if origem == "par" and cfg["modo"] == core.MODO_SMURF_SEM_PUNICAO:
        achada = next(m for m in MODALIDADES if m[0] == "smurf_sem_punicao")
    numeradas = tuple({"letra": LETRAS[i], "papel": papel, "entrada": conta, "acao": acao}
                      for i, (conta, papel, acao) in enumerate(linhas))
    agora = _agora()
    r = Rascunho("c_" + secrets.token_urlsafe(18), achada[0], achada[3], cfg,
                 {x["letra"]: x["entrada"] for x in numeradas}, numeradas, textos, tuple(avisos), origem, agora)
    with _trava:
        for caso in [c for c, v in _rascunhos.items() if agora - v.criado > VALIDADE_S]:
            del _rascunhos[caso]
        while len(_rascunhos) >= MAX_RASCUNHOS:
            del _rascunhos[next(iter(_rascunhos))]
        _rascunhos[r.caso] = r
    return copy.deepcopy(r)


def buscar(caso: str) -> Optional[Rascunho]:
    """Cópia do rascunho ainda válido, ou None. Quem usa é o caminho de ação (cópia: ninguém altera o guardado)."""
    with _trava:
        r = _rascunhos.get(caso)
        if r is None or _agora() - r.criado > VALIDADE_S:
            return None
        return copy.deepcopy(r)


def limpar() -> None:
    with _trava:
        _rascunhos.clear()
