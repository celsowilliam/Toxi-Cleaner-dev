"""Faixa "Conta" do Smurf único: sinais tirados das fichas das contas (EMAC, perfil público e admin). PURO: recebe as fichas
já lidas (o bloco 'Conta' do `EstadoPar`, por letra) e devolve sinais com `forca` e `porque`.

Cada sinal: {"id", "rotulo", "estado": sim|nao|nao_consegui_ler, "forca": forte|medio|fraco|nenhum, "porque", ...}.
Sem leitura, o sinal é 'nao_consegui_ler' (nunca 'nao').

- hwid: hardware que as duas contas dividem. SÓ vale o que NÃO é genérico (`generico` False: serial de fábrica, "Default
  string", UUID zerado ficam de fora). UUID de sistema igual e não genérico basta para abrir o caso.
- email: o app NÃO lê e-mail (privacidade, lista branca de `contas.campos_da_conta`): o sinal sempre diz 'nao_consegui_ler'
  até o Celso decidir se a comparação pode ser feita só como "igual ou não", sem mostrar o endereço.
- nome_da_conta: nome da conta (login) e nome Steam iguais ou parecidos nas duas contas.
- conta_nova_wr_alto: conta criada há pouco tempo com muita vitória (padrão de smurf).
Nada de IP, e-mail ou nome de PC sai daqui.
"""
import re
from datetime import datetime

from modulos.garga.scanner_matriz import valor_generico

from .sinais_jogo import NAO, SEM_LEITURA, SIM, com_forca, resumo_da_faixa

IDADE_NOVA_FORTE_DIAS = 90
IDADE_NOVA_MEDIA_DIAS = 180


def _sem_leitura(sinal_id, rotulo, motivo):
    return com_forca({"id": sinal_id, "rotulo": rotulo, "estado": SEM_LEITURA, "motivo": motivo}, "nenhum",
                     f"Não consegui ler: {motivo}.")


def _emac(ficha):
    e = (ficha or {}).get("emac")
    return e if isinstance(e, dict) else None


# ------------------------------------------------------------------ HWID
def _hardware_nao_generico(emac):
    """{(tipo, valor)} do hardware não genérico da conta, mais o UUID de sistema não genérico como ('SYSTEM UUID', valor)."""
    achados = set()
    for tipo, itens in (emac.get("hardware") or {}).items():
        for item in itens or []:
            valor = str((item or {}).get("valor") or "").strip().upper()
            if valor and not (item or {}).get("generico"):
                achados.add((str(tipo).upper(), valor))
    for uuid in emac.get("system_uuids") or ([emac["system_uuid"]] if emac.get("system_uuid") else []):
        valor = str(uuid or "").strip().upper()
        if valor and not valor_generico("SYSTEM UUID", valor):
            achados.add(("SYSTEM UUID", valor))
    return achados


def _tem_hardware(emac):
    return bool(emac.get("hardware")) or any(str(u or "").strip() for u in [emac.get("system_uuid"), *(emac.get("system_uuids") or [])])


def hwid(ficha_a, ficha_b):
    rotulo = "HWID em comum (só o que não é genérico)"
    ea, eb = _emac(ficha_a), _emac(ficha_b)
    if ea is None or eb is None:
        return _sem_leitura("hwid", rotulo, "falta a leitura do EMAC de uma das contas")
    if not (ea.get("hardware") or ea.get("system_uuid") or ea.get("system_uuids")) \
            or not (eb.get("hardware") or eb.get("system_uuid") or eb.get("system_uuids")):
        return _sem_leitura("hwid", rotulo, "uma das contas veio sem hardware no EMAC")
    comuns = _hardware_nao_generico(ea) & _hardware_nao_generico(eb)
    tipos = sorted({t for t, _ in comuns})
    sinal = {"id": "hwid", "rotulo": rotulo, "estado": SIM if comuns else NAO, "tipos_em_comum": tipos, "total": len(comuns)}
    if not comuns:
        return com_forca(sinal, "nenhum", "Nenhum hardware não genérico em comum.")
    if "SYSTEM UUID" in tipos:
        return com_forca(sinal, "forte", "Mesmo UUID de sistema (não genérico) nas duas contas: o mesmo computador.")
    if len(comuns) >= 3:
        return com_forca(sinal, "forte", f"{len(comuns)} componentes não genéricos iguais nas duas contas.")
    return com_forca(sinal, "medio", f"{len(comuns)} componente(s) não genérico(s) igual(is) nas duas contas.")


# ------------------------------------------------------------------ e-mail
def email(ficha_a, ficha_b):
    """Mesmo e-mail nas duas contas. O sinal só diz sim ou não: o endereço aparece na tabela da tela, nunca aqui."""
    rotulo = "E-mail em comum"
    ea, eb = _emac(ficha_a), _emac(ficha_b)
    if ea is None or eb is None:
        return _sem_leitura("email", rotulo, "falta a leitura do EMAC de uma das contas")
    x, y = str(ea.get("email") or "").strip().lower(), str(eb.get("email") or "").strip().lower()
    if not x or not y:
        return _sem_leitura("email", rotulo, "uma das contas veio sem e-mail no EMAC")
    sinal = {"id": "email", "rotulo": rotulo, "estado": SIM if x == y else NAO}
    if x == y:
        return com_forca(sinal, "forte", "O mesmo e-mail nas duas contas.")
    return com_forca(sinal, "nenhum", "E-mails diferentes.")


# ------------------------------------------------------------------ nomes
def _normal(texto):
    return re.sub(r"[^a-z0-9]", "", str(texto or "").lower())


def _nome_da_conta(ficha):
    e = _emac(ficha) or {}
    steam = (ficha or {}).get("steam")
    return next((c.get("conta") for c in e.get("contas") or [] if c.get("steam") == steam and c.get("conta")), "")


def _parecidos(a, b):
    x, y = _normal(a), _normal(b)
    if len(x) < 4 or len(y) < 4:
        return "nao"
    if x == y:
        return "igual"
    return "parecido" if (x in y or y in x) and min(len(x), len(y)) >= 5 else "nao"


def nome_da_conta(ficha_a, ficha_b):
    rotulo = "Nome da conta ou da Steam igual ou parecido"
    ea, eb = _emac(ficha_a), _emac(ficha_b)
    if ea is None or eb is None:
        return _sem_leitura("nome_da_conta", rotulo, "falta a leitura do EMAC de uma das contas")
    pares = {"conta": _parecidos(_nome_da_conta(ficha_a), _nome_da_conta(ficha_b)),
             "steam": _parecidos(ea.get("nome_steam"), eb.get("nome_steam"))}
    if not any(_normal(x) for x in (_nome_da_conta(ficha_a), _nome_da_conta(ficha_b), ea.get("nome_steam"), eb.get("nome_steam"))):
        return _sem_leitura("nome_da_conta", rotulo, "nenhuma das contas mostra nome")
    sinal = {"id": "nome_da_conta", "rotulo": rotulo, "estado": SIM if any(v != "nao" for v in pares.values()) else NAO,
             "conta": pares["conta"], "steam": pares["steam"]}          # só "igual|parecido|nao": o nome em si não sai
    if "igual" in pares.values():
        onde = "da conta" if pares["conta"] == "igual" else "da Steam"
        return com_forca(sinal, "medio", f"O nome {onde} é igual nas duas contas.")
    if "parecido" in pares.values():
        return com_forca(sinal, "fraco", "O nome de uma conta contém o da outra.")
    return com_forca(sinal, "nenhum", "Os nomes não se parecem.")


# ------------------------------------------------------------------ conta nova com WR alto
def _data(texto):
    for formato in ("%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(texto).strip()[:19 if "%H" in formato else 10], formato)
        except ValueError:
            continue
    return None


def _wr(ficha):
    perfil = (ficha or {}).get("perfil_publico") or {}
    v, d = perfil.get("vitorias"), perfil.get("derrotas")
    if not isinstance(v, int) or not isinstance(d, int) or v + d == 0:
        return None, 0
    return v / (v + d), v + d


def conta_nova_wr_alto(fichas_por_letra, hoje):
    """`fichas_por_letra`: {'A': ficha, 'B': ficha}. Avalia cada conta; o sinal do par mostra as letras que se encaixam."""
    rotulo = "Conta nova com taxa de vitória alta"
    avaliadas = {}
    for letra, ficha in fichas_por_letra.items():
        criada = _data(((ficha or {}).get("admin") or {}).get("membro_desde"))
        wr, partidas = _wr(ficha)
        if criada is None or wr is None:
            continue
        avaliadas[letra] = ((hoje - criada).days, wr, partidas)
    if not avaliadas:
        return _sem_leitura("conta_nova_wr_alto", rotulo, "falta a data de criação ou as vitórias de uma das contas")
    fortes = [l for l, (dias, wr, n) in avaliadas.items() if dias <= IDADE_NOVA_FORTE_DIAS and wr >= 0.70 and n >= 20]
    medias = [l for l, (dias, wr, n) in avaliadas.items()
              if l not in fortes and dias <= IDADE_NOVA_MEDIA_DIAS and wr >= 0.60 and n >= 10]
    sinal = {"id": "conta_nova_wr_alto", "rotulo": rotulo, "estado": SIM if fortes or medias else NAO,
             "contas": sorted(fortes + medias), "lidas": sorted(avaliadas)}
    if fortes:
        return com_forca(sinal, "forte", f"Conta {', '.join(sorted(fortes))} com menos de {IDADE_NOVA_FORTE_DIAS} dias e 70% ou mais de vitórias.")
    if medias:
        return com_forca(sinal, "medio", f"Conta {', '.join(sorted(medias))} com menos de {IDADE_NOVA_MEDIA_DIAS} dias e 60% ou mais de vitórias.")
    return com_forca(sinal, "nenhum", "Nenhuma conta é nova e ganha muito.")


# ------------------------------------------------------------------ faixa
def faixa_conta(letra_a, ficha_a, letra_b, ficha_b, hoje):
    sinais = [hwid(ficha_a, ficha_b), email(ficha_a, ficha_b), nome_da_conta(ficha_a, ficha_b),
              conta_nova_wr_alto({letra_a: ficha_a, letra_b: ficha_b}, hoje)]
    return {"faixa": "conta", **resumo_da_faixa(sinais), "sinais": sinais}


def faixa_conta_do_estado(foto_par, hoje):
    """Da foto do `EstadoPar`: uma faixa por par de contas lidas. Sem leitura pronta: 'nao_consegui_ler' e nenhum par."""
    foto = foto_par or {}
    contas = foto.get("contas") or {}
    letras = sorted(contas)
    if foto.get("estado") != "pronto" or len(letras) < 2:
        return {"estado": SEM_LEITURA, "porque": "Ainda não li as contas.", "pares": []}
    pares = []
    for i, x in enumerate(letras):
        for y in letras[i + 1:]:
            pares.append({"a": x, "b": y, **faixa_conta(x, contas[x], y, contas[y], hoje)})
    return {"estado": "pronto", "pares": pares}


def faixa_voz(porque):
    """Faixa Voz sem comparação para mostrar: 'nao_consegui_ler' e o porquê (a tela mostra a faixa mesmo assim)."""
    return {"estado": SEM_LEITURA, "porque": porque, "pares": []}
