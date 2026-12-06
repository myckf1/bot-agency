"""Provedor `gemini`: Google Gemini via API REST (plano gratuito).

- Chave: variável de ambiente `GEMINI_API_KEY` (nunca em código, log ou
  YAML). Sem a chave, o provedor nem é criado — erro claro explicando.
- Modelo padrão: `gemini-3.5-flash-lite` (verificado funcionando em
  2026-12-06 com a chave gratuita). O modelo é configurável por
  `LLM_MODELO`. ATENÇÃO: `gemini-2.5-flash` e `gemini-2.5-flash-lite`
  retornam 404 para chaves novas — o Google diz que não estão mais
  disponíveis para novos usuários. Não use modelos 2.5 como padrão.
- Base: `https://generativelanguage.googleapis.com/v1beta`, chave como
  query param `key` (mesmo formato do conector custom.google-gemini).
- Limites do plano gratuito: respeite os rate limits do Google e NÃO
  envie dados sensíveis (o Google pode usar o conteúdo do plano gratuito
  para melhorar produtos). O guardrail (`app/agentes/guardrails.py`)
  remove segredos do prompt antes do envio.
- Erros: 404 = modelo indisponível para a chave (troque `LLM_MODELO`);
  429 = limite do plano gratuito atingido; 503 = sobrecarga (tenta 1 vez).
"""

import os
import time

import httpx

from app.llm.provedor import MODELO_GEMINI_PADRAO

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class ProvedorGemini:
    """Gemini via REST. Chave só do ambiente; nada de segredo em log."""

    nome = "gemini"
    llm = True

    def __init__(self, chave: str | None = None, modelo: str | None = None) -> None:
        chave = (chave or os.environ.get("GEMINI_API_KEY") or "").strip()
        if not chave:
            raise ValueError(
                "GEMINI_API_KEY não configurada. Defina a variável de ambiente "
                "GEMINI_API_KEY com a chave gratuita do Google AI Studio, ou use "
                "LLM_PROVEDOR=local para o modo sem LLM."
            )
        self._chave = chave
        self.modelo = (modelo or os.environ.get("LLM_MODELO") or MODELO_GEMINI_PADRAO).strip()

    def gerar(self, prompt: str, contexto: dict | None = None) -> dict:
        """Gera um texto com o Gemini. Devolve {"ok", "texto", ...}."""
        if not (prompt or "").strip():
            return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                    "llm": True, "erro": "Prompt vazio."}
        corpo = {"contents": [{"parts": [{"text": prompt}]}]}
        max_tokens = (contexto or {}).get("max_tokens")
        if max_tokens:
            corpo["generationConfig"] = {"maxOutputTokens": int(max_tokens)}
        url = f"{BASE_URL}/models/{self.modelo}:generateContent"
        for tentativa in (1, 2):
            try:
                with httpx.Client(timeout=60.0, follow_redirects=False) as cliente:
                    resposta = cliente.post(url, params={"key": self._chave}, json=corpo)
            except httpx.HTTPError as erro:
                return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                        "llm": True, "erro": f"Falha de rede ao chamar o Gemini: {erro}"}
            if resposta.status_code == 503 and tentativa == 1:
                time.sleep(2)
                continue
            if resposta.status_code != 200:
                return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                        "llm": True, "erro": self._erro_http(resposta.status_code)}
            return self._extrair(resposta.json())
        return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                "llm": True, "erro": "Gemini sobrecarregado (503). Tente novamente em instantes."}

    def _extrair(self, dados: dict) -> dict:
        """Extrai o texto da resposta do Gemini."""
        candidatos = dados.get("candidates") or []
        if not candidatos:
            return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                    "llm": True, "erro": "Gemini não devolveu candidatos (resposta vazia ou bloqueada)."}
        partes = (candidatos[0].get("content") or {}).get("parts") or []
        texto = "".join(p.get("text", "") for p in partes if isinstance(p, dict))
        if not texto.strip():
            return {"ok": False, "texto": "", "modelo": self.modelo, "provedor": self.nome,
                    "llm": True, "erro": "Gemini devolveu resposta sem texto."}
        return {"ok": True, "texto": texto.strip(), "modelo": self.modelo,
                "provedor": self.nome, "llm": True}

    @staticmethod
    def _erro_http(status: int) -> str:
        if status == 404:
            return (
                "Modelo indisponível para esta chave (404). O Google aposenta "
                "modelos para chaves novas — troque LLM_MODELO por um modelo "
                "atual (ex.: gemini-3.5-flash-lite)."
            )
        if status in (401, 403):
            return "Chave do Gemini rejeitada (401/403). Confira GEMINI_API_KEY."
        if status == 429:
            return "Limite do plano gratuito do Gemini atingido (429). Aguarde e tente de novo."
        return f"Gemini devolveu HTTP {status}."
