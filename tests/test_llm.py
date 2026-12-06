"""Testes do provedor de modelo (app/llm/): adaptador desacoplado."""

import httpx
import pytest

from app.llm import obter_provedor
from app.llm.local import ProvedorLocal


def test_local_e_o_modo_sem_llm():
    provedor = ProvedorLocal()
    assert provedor.nome == "local"
    assert provedor.llm is False
    resultado = provedor.gerar("Preparar campanha de ofertas")
    assert resultado["ok"] is True
    assert resultado["llm"] is False
    assert "campanha" in resultado["texto"].lower()


def test_provedor_desconhecido_falha_como_esperado():
    with pytest.raises(ValueError, match="desconhecido"):
        obter_provedor("inexistente")


def test_gemini_sem_chave_explica_o_que_falta(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        obter_provedor("gemini")


def test_openai_sem_chave_explica_o_que_falta(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        obter_provedor("openai")


class _RespostaFake:
    def __init__(self, status, corpo):
        self.status_code = status
        self._corpo = corpo

    def json(self):
        return self._corpo


class _ClienteFake:
    def __init__(self, resposta):
        self._resposta = resposta

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, params=None, json=None):
        return self._resposta


def test_gemini_gera_texto_com_mock(monkeypatch):
    from app.llm.gemini import ProvedorGemini

    corpo = {"candidates": [{"content": {"parts": [{"text": "Olá, mundo!"}]}}]}
    monkeypatch.setattr(httpx, "Client", lambda **kw: _ClienteFake(_RespostaFake(200, corpo)))
    provedor = ProvedorGemini(chave="chave-fake", modelo="gemini-3.5-flash-lite")
    resultado = provedor.gerar("Ola")
    assert resultado["ok"] is True
    assert resultado["texto"] == "Olá, mundo!"
    assert resultado["modelo"] == "gemini-3.5-flash-lite"
    assert resultado["llm"] is True


def test_gemini_404_explica_modelo_aposentado(monkeypatch):
    from app.llm.gemini import ProvedorGemini

    monkeypatch.setattr(httpx, "Client", lambda **kw: _ClienteFake(_RespostaFake(404, {})))
    provedor = ProvedorGemini(chave="chave-fake", modelo="gemini-2.5-flash")
    resultado = provedor.gerar("Ola")
    assert resultado["ok"] is False
    assert "indisponível" in resultado["erro"]
    assert "LLM_MODELO" in resultado["erro"]


def test_gemini_429_explica_limite_gratuito(monkeypatch):
    from app.llm.gemini import ProvedorGemini

    monkeypatch.setattr(httpx, "Client", lambda **kw: _ClienteFake(_RespostaFake(429, {})))
    provedor = ProvedorGemini(chave="chave-fake")
    resultado = provedor.gerar("Ola")
    assert resultado["ok"] is False
    assert "429" in resultado["erro"]


def test_litellm_sem_pacote_explica_como_instalar():
    from app.llm.litellm import ProvedorLiteLLM

    provedor = ProvedorLiteLLM(modelo="gemini/gemini-3.5-flash-lite")
    resultado = provedor.gerar("Ola")
    assert resultado["ok"] is False
    assert "litellm" in resultado["erro"].lower()
