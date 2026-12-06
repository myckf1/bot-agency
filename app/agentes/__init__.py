"""Camada de agentes do SDK (openai-agents-python)."""

from app.agentes.especialistas import (
    FERRAMENTAS,
    construir_agente_especialista,
    listar_ferramentas,
)
from app.agentes.gerente import (
    BOTS_ESPECIALISTAS,
    construir_agente_gerente,
    executar_via_sdk,
    obter_modelo_sdk,
)
from app.agentes.guardrails import (
    guardrail_entrada_sdk,
    guardrail_saida_sdk,
    limpar_prompt,
    validar_entrada,
    validar_saida,
)

__all__ = [
    "BOTS_ESPECIALISTAS",
    "FERRAMENTAS",
    "construir_agente_especialista",
    "construir_agente_gerente",
    "executar_via_sdk",
    "guardrail_entrada_sdk",
    "guardrail_saida_sdk",
    "limpar_prompt",
    "listar_ferramentas",
    "obter_modelo_sdk",
    "validar_entrada",
    "validar_saida",
]
