"""Adaptador de provedor de modelo (LLM) da agência.

O provedor é escolhido por variável de ambiente (`LLM_PROVEDOR`) e o
modelo por `LLM_MODELO` — o código nunca amarra a agência a um único
fornecedor. Provedores disponíveis:

- `local` (determinístico, sem LLM e sem chave): o padrão de segurança
  quando não há provedor configurado. Não gera texto com modelo — devolve
  uma sugestão por regras e marca `llm: False`.
- `gemini` (padrão quando há chave): Google Gemini via API REST, modelo
  padrão `gemini-3.5-flash-lite` (plano gratuito; ver `gemini.py`).
- `openai`: OpenAI via SDK oficial (`OPENAI_API_KEY`).
- `litellm`: 100+ provedores via LiteLLM (`LITELLM_API_KEY` ou a chave
  do provedor escolhido; o pacote `litellm` é opcional).

A chave NUNCA aparece em código, log ou YAML: só em variável de
ambiente (ver `.env.example`). O caminho determinístico da agência
(orquestrador + bots) NÃO usa o provedor — o LLM só entra quando o
Gerente pede sugestão ou quando a camada SDK (`app/agentes/`) é usada.
"""

import os
from typing import Protocol

PROVEDOR_PADRAO = "gemini"
MODELO_GEMINI_PADRAO = "gemini-3.5-flash-lite"
MODELO_OPENAI_PADRAO = "gpt-4o-mini"


class ProvedorLLM(Protocol):
    """Interface que todo provedor de modelo precisa implementar."""

    nome: str
    modelo: str

    def gerar(self, prompt: str, contexto: dict | None = None) -> dict:
        """Gera um texto. Devolve {"ok", "texto", "modelo", "provedor", "llm"}."""
        ...


def obter_provedor(nome: str | None = None) -> ProvedorLLM:
    """Devolve o provedor pedido (ou o da variável LLM_PROVEDOR).

    Padrão: `gemini` (chave gratuita do Google, já conectada). Sem a
    chave configurada, o provedor `gemini` levanta erro claro explicando
    como configurar `GEMINI_API_KEY` ou trocar para `local`.
    """
    nome = (nome or os.environ.get("LLM_PROVEDOR", PROVEDOR_PADRAO)).strip().lower()
    if nome == "local":
        from app.llm.local import ProvedorLocal

        return ProvedorLocal()
    if nome == "gemini":
        from app.llm.gemini import ProvedorGemini

        return ProvedorGemini()
    if nome == "openai":
        from app.llm.openai import ProvedorOpenAI

        return ProvedorOpenAI()
    if nome == "litellm":
        from app.llm.litellm import ProvedorLiteLLM

        return ProvedorLiteLLM()
    raise ValueError(
        f"Provedor de modelo desconhecido: '{nome}'. "
        "Use LLM_PROVEDOR=local, gemini, openai ou litellm."
    )
