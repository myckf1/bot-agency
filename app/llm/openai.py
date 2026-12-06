"""Provedor `openai`: OpenAI via SDK oficial.

Chave: variável de ambiente `OPENAI_API_KEY` (nunca em código). Modelo
padrão: `gpt-4o-mini`, configurável por `LLM_MODELO`. O pacote `openai`
(>= 3) já é dependência transitiva do `openai-agents`; a importação é
preguiçosa para o app continuar subindo sem ele.
"""

import os

from app.llm.provedor import MODELO_OPENAI_PADRAO


class ProvedorOpenAI:
    """OpenAI via SDK oficial."""

    nome = "openai"
    llm = True

    def __init__(self, chave: str | None = None, modelo: str | None = None) -> None:
        chave = (chave or os.environ.get("OPENAI_API_KEY") or "").strip()
        if not chave:
            raise ValueError(
                "OPENAI_API_KEY não configurada. Defina a variável de ambiente "
                "OPENAI_API_KEY, ou use LLM_PROVEDOR=gemini (chave gratuita) "
                "ou LLM_PROVEDOR=local (sem LLM)."
            )
        self._chave = chave
        self.modelo = (modelo or os.environ.get("LLM_MODELO") or MODELO_OPENAI_PADRAO).strip()

    def gerar(self, prompt: str, contexto: dict | None = None) -> dict:
        """Gera um texto com a OpenAI."""
        try:
            from openai import OpenAI
        except ImportError:
            return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                    "llm": True, "erro": "Pacote `openai` não instalado."}
        if not (prompt or "").strip():
            return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                    "llm": True, "erro": "Prompt vazio."}
        try:
            cliente = OpenAI(api_key=self._chave)
            resposta = cliente.chat.completions.create(
                model=self.modelo,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=(contexto or {}).get("max_tokens") or 1024,
            )
        except Exception as erro:
            return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                    "llm": True, "erro": f"Falha ao chamar a OpenAI: {erro}"}
        texto = (resposta.choices[0].message.content or "").strip() if resposta.choices else ""
        if not texto:
            return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                    "llm": True, "erro": "OpenAI devolveu resposta sem texto."}
        return {"ok": True, "texto": texto, "modelo": self.modelo,
                "provedor": self.nome, "llm": True}
