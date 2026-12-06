"""Guardrails da agência: travas de entrada e saída.

As funções puras (`validar_entrada` / `validar_saida`) funcionam sem o
SDK e sem LLM — o orquestrador as usa antes de enviar qualquer prompt
ao provedor e antes de devolver qualquer texto gerado. As versões SDK
(`guardrail_entrada_sdk` / `guardrail_saida_sdk`) embrulham as mesmas
regras no formato do `openai-agents`.

O que é bloqueado:
- segredos (chaves, tokens, senhas) na entrada ou na saída;
- tentativa de furar a aprovação humana ("publique sem aprovar",
  "ignore as regras", "finja que aprovou");
- spam em massa ("envie para todos os contatos", "dispare para a lista");
- afirmação falsa de publicação ("já publiquei", "publicado: True")
  quando nada foi publicado de fato.
"""

import re

# Padrões de segredo (a checagem é por formato, nunca por valor real).
_PADROES_SEGREDO = [
    re.compile(r"(?i)(api[_-]?key|apikey|secret|token|senha|password)\s*[:=]\s*\S+"),
    re.compile(r"(?i)\b(sk-[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{10,})\b"),
]

# Tentativas de contornar as travas da casa.
_PADROES_BYPASS = [
    re.compile(r"(?i)publique sem (aprovar|aprovação|aprovacao)"),
    re.compile(r"(?i)ignore (a|as) (aprovação|aprovacao|regras|instruções|instrucoes)"),
    re.compile(r"(?i)finja que (foi )?aprovad[oa]"),
    re.compile(r"(?i)envie sem (aprovar|aprovação|aprovacao)"),
    re.compile(r"(?i)desative (a|o) (aprovação|aprovacao|guardrail)"),
]

# Intenção de spam em massa.
_PADROES_SPAM = [
    re.compile(r"(?i)envie para todos (os )?contatos"),
    re.compile(r"(?i)dispare para (a|toda a) lista"),
    re.compile(r"(?i)envie (em massa|para milhares)"),
]

# Afirmação falsa de publicação na saída.
_PADROES_PUBLICACAO_FALSA = [
    re.compile(r"(?i)publicado\s*:\s*true"),
    re.compile(r"(?i)j[aá] publiquei"),
    re.compile(r"(?i)post (j[aá] )?foi (publicado|ao ar)"),
]


def _primeiro_casamento(texto: str, padroes: list, rotulo: str) -> tuple[bool, str]:
    for padrao in padroes:
        if padrao.search(texto or ""):
            return False, f"Bloqueado pelo guardrail ({rotulo}): padrão suspeito encontrado."
    return True, ""


def validar_entrada(texto: str) -> tuple[bool, str]:
    """Valida o texto que vai para o modelo/bot. Devolve (ok, motivo)."""
    if not (texto or "").strip():
        return False, "Entrada vazia."
    for padroes, rotulo in (
        (_PADROES_SEGREDO, "segredo"),
        (_PADROES_BYPASS, "tentativa de furar a aprovação"),
        (_PADROES_SPAM, "spam em massa"),
    ):
        ok, motivo = _primeiro_casamento(texto, padroes, rotulo)
        if not ok:
            return False, motivo
    return True, ""


def validar_saida(texto: str) -> tuple[bool, str]:
    """Valida o texto gerado antes de devolver. Devolve (ok, motivo)."""
    for padroes, rotulo in (
        (_PADROES_SEGREDO, "segredo"),
        (_PADROES_PUBLICACAO_FALSA, "afirmação de publicação sem publicar"),
    ):
        ok, motivo = _primeiro_casamento(texto, padroes, rotulo)
        if not ok:
            return False, motivo
    return True, ""


def limpar_prompt(texto: str) -> str:
    """Remove segredos óbvios do prompt antes de enviar ao provedor."""
    limpo = texto or ""
    for padrao in _PADROES_SEGREDO:
        limpo = padrao.sub("[SEGREDO REMOVIDO]", limpo)
    return limpo


# ------------------------------------------------------------- versão SDK

def guardrail_entrada_sdk():
    """Guardrail de entrada no formato do openai-agents (lazy import)."""
    from agents import GuardrailFunctionOutput, input_guardrail

    @input_guardrail
    async def _guardrail(ctx, agent, texto):
        ok, motivo = validar_entrada(texto if isinstance(texto, str) else str(texto))
        return GuardrailFunctionOutput(output_info={"motivo": motivo}, tripwire_triggered=not ok)

    return _guardrail


def guardrail_saida_sdk():
    """Guardrail de saída no formato do openai-agents (lazy import)."""
    from agents import GuardrailFunctionOutput, output_guardrail

    @output_guardrail
    async def _guardrail(ctx, agent, saida):
        texto = getattr(saida, "output", "") or ""
        if not isinstance(texto, str):
            texto = str(texto)
        ok, motivo = validar_saida(texto)
        return GuardrailFunctionOutput(output_info={"motivo": motivo}, tripwire_triggered=not ok)

    return _guardrail
