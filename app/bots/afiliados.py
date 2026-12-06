"""Bot de afiliados: links, campanhas, comissões e relatórios.

Trabalha só com dados de exemplo locais (`campanhas_exemplo.json`) —
nenhuma integração real, nenhuma credencial, nenhum dado de pessoa real.
Os valores são fictícios e servem para testar o fluxo.

Ações (campo `acao` na entrada):
- listar_campanhas: campanhas de exemplo com cliques, vendas e comissão
- gerar_link: monta um link de exemplo para um produto/campanha
- relatorio_comissoes: totais por campanha e geral
- roteiro: estrutura de roteiro de vídeo curto (gancho, problema,
  demonstração, resultado, CTA) para um produto, seguindo a skill
  affiliate-tiktok-script-writer. É um rascunho: revise antes de gravar.
- landing: estrutura de landing page (headline, benefícios, prova
  social, CTA) para um produto, seguindo a skill
  affiliate-landing-page-creator. É um rascunho: revise antes de publicar.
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
    capacidades = ["afiliados", "links", "campanhas", "comissoes", "relatorios", "roteiros", "landing_pages", "ofertas", "cupons"]
    palavras_chave = ["afiliado", "afiliados", "link", "links", "campanha", "campanhas", "comissao", "comissão", "comissoes", "relatorio", "relatório", "ganho", "ganhos", "roteiro", "roteiros", "script", "scripts", "gancho", "ganchos", "roteirista", "landing", "pagina", "página", "cupom", "cupons", "cacar", "caca", "caça", "oferta", "ofertas", "desconto", "descontos", "tiktok", "shop"]
    papel = "Afiliados e comissões"
    prioridade = 7
    skills = ["tiktok-shop-afiliado", "affiliate-tiktok-script-writer", "affiliate-landing-page-creator", "caca-ofertas-geral"]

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
        if acao == "roteiro":
            produto = campo_obrigatorio(entrada, "produto")
            preco = entrada.get("preco", "preço a conferir na página do produto")
            return self._resultado(
                f"Rascunho de roteiro pronto para '{produto}' (revise antes de gravar).",
                {
                    "acao": acao,
                    "produto": produto,
                    "estrutura": {
                        "gancho_0_3s": f"Você ainda paga caro por {produto}?",
                        "problema": "O preço alto e a dúvida se vale a pena.",
                        "demonstracao": f"Mostrar {produto} em uso, detalhe por detalhe.",
                        "resultado": "O que muda no dia a dia de quem usa.",
                        "cta_duplo": f"Preço: {preco}. Link no comentário fixado e na bio.",
                    },
                    "duracao_sugerida_segundos": "21 a 34",
                    "regras": [
                        "Preço antigo antes do preço novo",
                        "Link de afiliado no comentário fixado, não só na bio",
                        "Sem promessa inventada: só o que a página do produto confirma",
                    ],
                    "aviso": "Rascunho gerado a partir da skill affiliate-tiktok-script-writer. Revise o texto e confira o preço ao vivo antes de gravar.",
                },
            )
        if acao == "landing":
            produto = campo_obrigatorio(entrada, "produto")
            preco = entrada.get("preco", "preço a conferir na página do produto")
            preco_antigo = entrada.get("preco_antigo", "")
            bloco_preco = f"De {preco_antigo} por {preco}" if preco_antigo else f"Por {preco}"
            return self._resultado(
                f"Rascunho de landing page pronto para '{produto}' (revise antes de publicar).",
                {
                    "acao": acao,
                    "produto": produto,
                    "estrutura": {
                        "headline": f"{produto} — oferta por tempo limitado",
                        "subheadline": "O que muda no dia a dia de quem usa (preencher com o benefício real).",
                        "preco": bloco_preco,
                        "beneficios": [
                            "Benefício 1 (preencher com o dado real do produto)",
                            "Benefício 2 (preencher com o dado real do produto)",
                            "Benefício 3 (preencher com o dado real do produto)",
                        ],
                        "prova_social": "[DADO AUSENTE] avaliações e vendidos — conferir na página do produto antes de publicar.",
                        "cta": f"Quero o meu por {preco} — link de afiliado abaixo.",
                    },
                    "regras": [
                        "Preço antigo antes do preço novo",
                        "Sem promessa inventada: só o que a página do produto confirma",
                        "Link de afiliado no botão e no final da página",
                    ],
                    "aviso": "Rascunho gerado a partir da skill affiliate-landing-page-creator. Revise o texto e confira o preço ao vivo antes de publicar.",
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
            f"Ação desconhecida: '{acao}'. Use listar_campanhas, gerar_link, relatorio_comissoes, roteiro, landing ou resumo.",
            {"acao": acao},
        )
