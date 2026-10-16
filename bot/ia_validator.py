import json
import logging
import os

from google import genai
from google.genai import types

log = logging.getLogger(__name__)

# A chave é lida do ambiente (variável GEMINI_API_KEY), nunca fica no código.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
MODELO = "gemini-2.5-flash"

SYSTEM_INSTRUCTION = """
Você é um auditor de elite para denúncias em uma plataforma de jogos online (CS / eSports).
Sua única missão é auditar denúncias que foram pré-classificadas como "Hack" ou "Smurf" para garantir que acusações de toxicidade ou condutas antidesportivas graves NÃO sejam ignoradas.

DIRETRIZES E REGRAS DE DECISÃO:
1. SE O ÚNICO ASSUNTO for acusação de Smurf (conta secundária, conta comprada, nível alto em conta nova) OU Hack/Cheat (xiter, wallhack, aimbot, kicker) sem qualquer outra infração -> O resultado é "INVALIDO_SMURF_HACK".
2. SE HOUVER QUALQUER MENÇÃO ou indício de:
   - Toxicidade verbal, xingamentos, ofensas diretas, insultos;
   - Discurso de ódio, racismo, homofobia, xenofobia, machismo;
   - Antijogo (trolling, entregar posições, se matar de propósito, amigão no time adversário, doando arma/C4);
   - Ameaças ou assédio;
   -> O resultado DEVE SER "VALIDO_POR_TOXICIDADE" (pois o jogador precisa ser punido pela infração comportamental, independente da acusação de smurf/hack).

FORMATO DE SAÍDA EXIGIDO:
Retorne ESTRITAMENTE um JSON válido com o seguinte formato:
{
    "decisao": "INVALIDO_SMURF_HACK" ou "VALIDO_POR_TOXICIDADE",
    "motivo": "Explicação curta e direta do motivo da decisão em português"
}
"""

# Em caso de falha (sem chave, sem rede, resposta inválida), a decisão cai em
# INDISPONIVEL: a IA não respondeu; o robô usa só a regra local (hack/smurf sem toxicidade).
# invalidado automaticamente.
_FALLBACK_HUMANO = "INDISPONIVEL"


def _fallback(motivo: str) -> dict:
    log.warning("IA indisponível, encaminhando para revisão humana: %s", motivo)
    return {"decisao": _FALLBACK_HUMANO, "motivo": f"Falha na consulta da IA: {motivo}"}


def audit_smurf_hack_report(tipo_report: str, descricao_report: str) -> dict:
    """
    Audita se um report marcado como Hack/Smurf possui infrações adicionais
    (ex: toxicidade, racismo, antijogo) que tornam o report VÁLIDO.
    """
    if not GEMINI_API_KEY:
        return _fallback("variável de ambiente GEMINI_API_KEY não definida")

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)

        prompt_usuario = (
            "Analise o seguinte report pré-filtrado:\n"
            f"- Tipo do Report declarado: {tipo_report}\n"
            f'- Descrição da Denúncia: "{descricao_report}"'
        )

        # Temperatura baixa para decisões mais determinísticas; JSON forçado na saída.
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.1,
            response_mime_type="application/json",
        )

        response = client.models.generate_content(
            model=MODELO,
            contents=prompt_usuario,
            config=config,
        )

        dados = json.loads(response.text)
        if dados.get("decisao") not in ("INVALIDO_SMURF_HACK", "VALIDO_POR_TOXICIDADE"):
            return _fallback(f"decisão desconhecida: {dados.get('decisao')!r}")
        return dados

    except Exception as e:  # rede, quota, JSON inválido, etc.
        return _fallback(str(e))
