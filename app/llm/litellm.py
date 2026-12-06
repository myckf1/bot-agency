"""Provedor `litellm`: 100+ provedores através do LiteLLM.

O pacote `litellm` é OPCIONAL (não está no requirements.txt do MVP):
se não estiver instalado, o provedor explica como instalar. A chave vai
por variável de ambiente (`LITELLM_API_KEY` ou a chave do provedor
escolhido, ex.: `GEMINI_API_KEY` quando o modelo é `gemini/...`).

O modelo segue o formato do LiteLLM (`provedor/modelo`, ex.:
`gemini/gemini-3.5-flash-lite`, `openai/gpt-4o-mini`) e pode ser fixado
por `LLM_MODELO`.
"""

import os

from app.llm.provedor import MODELO_GEMINI_PADRAO


class ProvedorLiteLLM:
    """LiteLLM (opcional): roteia para 100+ provedores."""

    nome = "litellm"
    llm = True

    def __init__(self, modelo: str | None = None) -> None:
        self.modelo = (
            modelo or os.environ.get("LLM_MODELO") or f"gemini/{MODELO_GEMINI_PADRAO}"
        ).strip()

    def gerar(self, prompt: str, contexto: dict | None = None) -> dict:
        """Gera um texto via LiteLLM."""
        try:
            import litellm
        except ImportError:
            return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                    "llm": True,
                    "erro": "Pacote `litellm` não instalado. Instale com `pip install litellm` "
                            "ou use LLM_PROVEDOR=gemini."}
        if not (prompt or "").strip():
            return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                    "llm": True, "erro": "Prompt vazio."}
        try:
            resposta = litellm.completion(
                model=self.modelo,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=(contexto or {}).get("max_tokens") or 1024,
            )
        except Exception as erro:
            return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                    "llm": True, "erro": f"Falha ao chamar o LiteLLM: {erro}"}
        texto = (resposta.choices[0].message.content or "").strip() if resposta.choices else ""
        if not texto:
            return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                    "llm": True, "erro": "LiteLLM devolveu resposta sem texto."}
        return {"ok": True, "texto": texto, "modelo": self.modelo,
                "provedor": self.nome, "llm": True}
