"""Bot de atendimento: responde perguntas frequentes e faz triagem.

Funciona só com a base de conhecimento local (faq.json), sem nenhuma
API externa. Se a pergunta não casa com nenhuma resposta, o bot não
inventa: devolve a triagem pedindo atendimento humano.
"""

import json
import os
import re
import unicodedata

from app.bots.base import BotBase, campo_obrigatorio


def _normalizar(texto: str) -> str:
    """Minúsculas, sem acento e só letras/números/espaços."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", texto)


class AtendimentoBot(BotBase):
    nome = "atendimento"
    descricao = "Responde perguntas frequentes e faz triagem de mensagens."
    capacidades = ["atendimento", "faq", "triagem", "followup"]
    palavras_chave = ["atendimento", "suporte", "duvida", "dúvida", "pergunta", "cliente", "ajuda", "responder", "triagem", "humano", "followup", "follow", "retorno", "posvenda"]
    papel = "Suporte e triagem"
    prioridade = 8
    skills = ["customer_outreach"]

    def __init__(self) -> None:
        caminho = os.path.join(os.path.dirname(__file__), "data", "faq.json")
        with open(caminho, encoding="utf-8") as arquivo:
            self.faq = json.load(arquivo)

    def executar(self, entrada: dict) -> dict:
        mensagem = campo_obrigatorio(entrada, "mensagem")
        texto = _normalizar(str(mensagem))
        palavras = set(texto.split())

        melhor = None
        melhor_pontos = 0
        for item in self.faq:
            pontos = sum(1 for chave in item["palavras_chave"] if _normalizar(chave) in palavras)
            if pontos > melhor_pontos:
                melhor, melhor_pontos = item, pontos

        if melhor is None or melhor_pontos == 0:
            return self._resultado(
                "Não encontrei uma resposta na base de conhecimento; encaminhar para humano.",
                {
                    "acao": "encaminhar_humano",
                    "motivo": "pergunta fora da base de conhecimento",
                    "mensagem_original": str(mensagem),
                },
            )
        return self._resultado(
            "Resposta encontrada na base de conhecimento.",
            {
                "acao": "responder",
                "pergunta": melhor["pergunta"],
                "resposta": melhor["resposta"],
                "confianca": min(1.0, melhor_pontos / 3),
            },
        )
