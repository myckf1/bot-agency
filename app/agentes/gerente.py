"""Gerente do SDK (openai-agents-python).

O Gerente vira um `Agent` do SDK, com handoffs para os agentes
especialistas (`app/agentes/especialistas.py`) e guardrails de entrada
e saída. O modelo vem do provedor configurado (`LLM_PROVEDOR`):

- `gemini` (padrão): usa o endpoint compatível com OpenAI do Google
  (`generativelanguage.googleapis.com/v1beta/openai/`) com a chave
  `GEMINI_API_KEY` — modelo padrão `gemini-3.5-flash-lite`.
- `openai`: modelo padrão do SDK (precisa de `OPENAI_API_KEY`).
- `litellm`: via `LitellmModel` (pacote opcional).
- `local`: sem LLM — a execução via SDK fica indisponível e o caminho
  determinístico (orquestrador + planejador) é usado.

Limite honesto do MVP: quando o modelo chama uma ferramenta que exige
aprovação, a execução retorna as interrupções SEM executar a ferramenta.
A retomada do `RunState` do SDK não é persistida no MVP — a aprovação
acontece no fluxo determinístico (tabela `aprovacoes` + endpoints
`POST /tasks/{id}/aprovar`), e o orquestrador continua a tarefa depois.
Ver `docs/arquitetura.md`.
"""

import os

from app.agentes.especialistas import construir_agente_especialista
from app.agentes.guardrails import guardrail_entrada_sdk, guardrail_saida_sdk, limpar_prompt, validar_entrada
from app.llm.provedor import MODELO_GEMINI_PADRAO

BOTS_ESPECIALISTAS = [
    "redes_sociais", "afiliados", "marketplace", "caca_clientes", "sdr",
    "atendimento", "pesquisa", "dados", "automacao",
]

INSTRUCOES_GERENTE = (
    "Você é o Gerente da agência de bots. Recebe tarefas em português, "
    "divide em passos e delega aos agentes especialistas via handoff. "
    "Regras sem exceção: nunca publique, compre, venda ou envie nada sem "
    "aprovação humana explícita; nunca invente preços, resultados, "
    "contatos ou fatos; use só dados que a tarefa ou as ferramentas "
    "devolveram; se não souber, diga que não sabe e peça ao humano. "
    "Responda sempre em português."
)


def obter_modelo_sdk(provedor_nome: str | None = None):
    """Modelo do SDK para o provedor pedido (None = local/padrão do SDK).

    - gemini: OpenAIChatCompletionsModel no endpoint OpenAI do Google.
    - openai: None (o SDK usa o modelo padrão da OpenAI).
    - litellm: LitellmModel (pacote opcional).
    - local: None — sem modelo (a execução via SDK fica indisponível).
    """
    nome = (provedor_nome or os.environ.get("LLM_PROVEDOR", "gemini")).strip().lower()
    if nome == "local":
        return None
    if nome == "gemini":
        chave = (os.environ.get("GEMINI_API_KEY") or "").strip()
        if not chave:
            raise ValueError(
                "GEMINI_API_KEY não configurada. Defina a variável de ambiente "
                "GEMINI_API_KEY ou use LLM_PROVEDOR=local."
            )
        from openai import AsyncOpenAI

        from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel

        modelo = (os.environ.get("LLM_MODELO") or MODELO_GEMINI_PADRAO).strip()
        cliente = AsyncOpenAI(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key=chave,
        )
        return OpenAIChatCompletionsModel(model=modelo, openai_client=cliente)
    if nome == "openai":
        return None
    if nome == "litellm":
        try:
            from agents.extensions.models.litellm_model import LitellmModel
        except ImportError as erro:
            raise RuntimeError(
                "LiteLLM não disponível no SDK instalado. Instale `litellm` "
                "ou use LLM_PROVEDOR=gemini."
            ) from erro
        modelo = (os.environ.get("LLM_MODELO") or f"gemini/{MODELO_GEMINI_PADRAO}").strip()
        return LitellmModel(model=modelo)
    raise ValueError(
        f"Provedor de modelo desconhecido: '{nome}'. "
        "Use LLM_PROVEDOR=local, gemini, openai ou litellm."
    )


def construir_agente_gerente(provedor_nome: str | None = None):
    """Constrói o Agent Gerente com handoffs para os especialistas."""
    try:
        from agents import Agent
    except ImportError as erro:
        raise RuntimeError(
            "Pacote `openai-agents` não instalado. Instale com "
            "`pip install openai-agents==0.26.2` ou use o caminho "
            "determinístico (orquestrador)."
        ) from erro
    modelo = obter_modelo_sdk(provedor_nome)
    handoffs = [construir_agente_especialista(nome) for nome in BOTS_ESPECIALISTAS]
    kwargs: dict = {
        "name": "gerente",
        "instructions": INSTRUCOES_GERENTE,
        "handoffs": handoffs,
        "input_guardrails": [guardrail_entrada_sdk()],
        "output_guardrails": [guardrail_saida_sdk()],
    }
    if modelo is not None:
        kwargs["model"] = modelo
    return Agent(**kwargs)


def executar_via_sdk(titulo: str, descricao: str = "", capacidade: str = "qualquer",
                     entrada: dict | None = None, provedor_nome: str | None = None) -> dict:
    """Executa uma tarefa pelo Gerente do SDK (quando há LLM).

    No modo `local` devolve `usou_sdk: False` (o caminho determinístico
    é o usado). Com LLM, roda o Runner e devolve o texto final; se o
    modelo chamou uma ferramenta que exige aprovação, as interrupções
    vêm em `interrupcoes` e `aguardando_aprovacao: True` — a ferramenta
    NÃO executou.
    """
    nome = (provedor_nome or os.environ.get("LLM_PROVEDOR", "gemini")).strip().lower()
    if nome == "local":
        return {
            "usou_sdk": False,
            "ok": True,
            "motivo": "Provedor local (sem LLM): a execução via SDK está desligada; "
                      "o caminho determinístico (orquestrador + planejador) é o usado.",
        }
    prompt = (
        f"Tarefa: {titulo}\n"
        f"Descrição: {descricao or ''}\n"
        f"Capacidade: {capacidade}\n"
        f"Entrada: {entrada or {}}\n\n"
        "Divida em passos, delegue aos especialistas e devolva um resumo do que foi feito."
    )
    ok, motivo = validar_entrada(prompt)
    if not ok:
        return {"usou_sdk": True, "ok": False, "erro": motivo}
    prompt = limpar_prompt(prompt)
    try:
        from agents import Runner

        agente = construir_agente_gerente(nome)
        resultado = Runner.run_sync(agente, prompt)
    except Exception as erro:
        return {"usou_sdk": True, "ok": False, "erro": f"Falha na execução via SDK: {erro}"}
    interrupcoes = []
    for item in getattr(resultado, "interruptions", []) or []:
        interrupcoes.append({
            "ferramenta": getattr(item, "tool_name", str(item)),
            "detalhe": str(item),
        })
    texto = ""
    if getattr(resultado, "final_output", None):
        texto = str(resultado.final_output)
    return {
        "usou_sdk": True,
        "ok": True,
        "texto": texto,
        "aguardando_aprovacao": bool(interrupcoes),
        "interrupcoes": interrupcoes,
    }
