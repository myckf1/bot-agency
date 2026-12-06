"""Bot de automação: verifica sites e preços em páginas públicas.

Tipos de tarefa:
- verificar_site: devolve status HTTP, tamanho e hash do conteúdo; se a
  entrada trouxer `hash_anterior`, diz se a página mudou.
- preco: procura valores em reais (R$ 1.234,56) no HTML da página.

Só lê páginas públicas, sem login e sem nenhuma credencial.
"""

import hashlib
import re

import httpx

from app.bots.base import BotBase, campo_obrigatorio
from app.bots.http import cliente_http

REGEX_PRECO = re.compile(r"R\$\s?\d{1,3}(?:\.\d{3})*,\d{2}")


def baixar_pagina(url: str, timeout: int = 15) -> httpx.Response:
    """Baixa uma página pública (segue redirecionamentos)."""
    with cliente_http(timeout=timeout) as cliente:
        resposta = cliente.get(url)
        resposta.raise_for_status()
        return resposta


class AutomacaoBot(BotBase):
    nome = "automacao"
    descricao = "Verifica sites e preços em páginas públicas."
    capacidades = ["automacao", "monitoramento", "preco"]
    palavras_chave = ["automacao", "automação", "monitorar", "monitoramento", "verificar", "site", "preco", "preço", "mudanca", "mudança", "agendar"]
    papel = "Monitoramento e automação"
    prioridade = 5
    # Sem skill direta: automação é infraestrutura (verificar e monitorar),
    # não um playbook de conteúdo, venda ou prospecção. Os outros bots usam
    # o automacao quando precisam checar um site ou preço.
    skills: list[str] = []

    def executar(self, entrada: dict) -> dict:
        url = campo_obrigatorio(entrada, "url")
        tipo = str(entrada.get("tipo", "verificar_site")).lower()
        try:
            resposta = baixar_pagina(url)
        except Exception as erro:
            return self._erro(f"Não consegui acessar {url}: {erro}", {"url": url, "tipo": tipo})

        if tipo == "preco":
            precos = []
            for preco in REGEX_PRECO.findall(resposta.text):
                if preco not in precos:
                    precos.append(preco)
            return self._resultado(
                f"Encontrei {len(precos)} preço(s) em {url}." if precos else f"Nenhum preço em reais em {url}.",
                {"url": url, "tipo": tipo, "precos": precos[:10], "status_http": resposta.status_code},
            )

        conteudo = resposta.content
        hash_atual = hashlib.sha256(conteudo).hexdigest()[:16]
        anterior = entrada.get("hash_anterior")
        return self._resultado(
            f"Site {url} respondeu HTTP {resposta.status_code}.",
            {
                "url": url,
                "tipo": "verificar_site",
                "status_http": resposta.status_code,
                "tamanho_bytes": len(conteudo),
                "hash": hash_atual,
                "mudou": (hash_atual != anterior) if anterior else None,
            },
        )
