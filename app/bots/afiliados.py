"""Bot de afiliados: links, campanhas, comissões e relatórios.

Trabalha só com dados de exemplo locais (`campanhas_exemplo.json`) —
nenhuma integração real, nenhuma credencial, nenhum dado de pessoa real.
Os valores são fictícios e servem para testar o fluxo.

Ações (campo `acao` na entrada):
- listar_campanhas: campanhas de exemplo com cliques, vendas e comissão
- gerar_link: monta um link de exemplo para um produto/campanha
- relatorio_comissoes: totais por campanha e geral
- resumo: visão geral (campanhas ativas, cliques, vendas, comissões)
"""

import json
import os
import re
import unicodedata

from app.bots.base import BotBase, campo_obrigatorio


def _slug(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^a-z0-9 ]+", "", texto)
    return texto.strip().replace(" ", "-") or "oferta"


class AfiliadosBot(BotBase):
    nome = "afiliados"
    descricao = "Gera links, acompanha campanhas e relata comissões (dados de exemplo locais)."
    capacidades = ["afiliados", "links", "campanhas", "comissoes", "relatorios"]
    palavras_chave = ["afiliado", "afiliados", "link", "links", "campanha", "campanhas", "comissao", "comissão", "comissoes", "relatorio", "relatório", "ganho", "ganhos"]
    papel = "Afiliados e comissões"
    prioridade = 7

    def __init__(self) -> None:
        caminho = os.path.join(os.path.dirname(__file__), "data", "campanhas_exemplo.json")
        with open(caminho, encoding="utf-8") as arquivo:
            self.campanhas = json.load(arquivo)["campanhas"]

    def executar(self, entrada: dict) -> dict:
        acao = str(entrada.get("acao", "resumo")).lower()
        if acao == "listar_campanhas":
            return self._resultado(
                f"{len(self.campanhas)} campanha(s) de exemplo.",
                {"acao": acao, "campanhas": self.campanhas, "fonte": "dados de exemplo locais"},
            )
        if acao == "gerar_link":
            produto = campo_obrigatorio(entrada, "produto")
            campanha = entrada.get("campanha", "geral")
            link = f"https://exemplo.com/oferta/{_slug(produto)}?campanha={_slug(str(campanha))}&ref=bot-agency"
            return self._resultado(
                f"Link de exemplo gerado para '{produto}'.",
                {
                    "acao": acao,
                    "produto": produto,
                    "campanha": campanha,
                    "link": link,
                    "aviso": "Link de exemplo — troque o domínio pelo da sua plataforma de afiliados.",
                },
            )
        if acao in ("relatorio_comissoes", "resumo"):
            ativas = [c for c in self.campanhas if c["ativa"]]
            totais = {
                "campanhas": len(self.campanhas),
                "campanhas_ativas": len(ativas),
                "cliques": sum(c["cliques"] for c in self.campanhas),
                "vendas": sum(c["vendas"] for c in self.campanhas),
                "comissao_total": round(sum(c["comissao_total"] for c in self.campanhas), 2),
            }
            por_campanha = [
                {
                    "id": c["id"],
                    "nome": c["nome"],
                    "ativa": c["ativa"],
                    "cliques": c["cliques"],
                    "vendas": c["vendas"],
                    "comissao_total": c["comissao_total"],
                    "taxa_conversao": round(c["vendas"] / c["cliques"] * 100, 2) if c["cliques"] else 0,
                }
                for c in self.campanhas
            ]
            return self._resultado(
                f"Relatório de exemplo: {totais['vendas']} venda(s), R$ {totais['comissao_total']:.2f} de comissão.",
                {"acao": acao, "totais": totais, "por_campanha": por_campanha, "fonte": "dados de exemplo locais"},
            )
        return self._erro(
            f"Ação desconhecida: '{acao}'. Use listar_campanhas, gerar_link, relatorio_comissoes ou resumo.",
            {"acao": acao},
        )
