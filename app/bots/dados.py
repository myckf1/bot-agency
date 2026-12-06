"""Bot de dados: resume CSV e JSON com estatísticas.

Recebe o conteúdo (texto CSV ou JSON) dentro da própria tarefa e devolve
contagens, médias/mín/máx/soma das colunas numéricas e os valores mais
frequentes da primeira coluna de texto. Não acessa nenhum arquivo.
"""

import csv
import io
import json
from collections import Counter
from statistics import mean

from app.bots.base import BotBase, campo_obrigatorio


def _para_numero(valor):
    try:
        return float(str(valor).replace(",", "."))
    except (TypeError, ValueError):
        return None


class DadosBot(BotBase):
    nome = "dados"
    descricao = "Resume CSV e JSON com estatísticas."
    capacidades = ["dados", "csv", "json", "estatisticas", "listas"]
    palavras_chave = ["dados", "csv", "json", "planilha", "estatistica", "estatísticas", "media", "média", "resumo", "relatorio", "relatório", "salvar", "lista", "listas", "lembrar", "guardar"]
    papel = "Dados e relatórios"
    prioridade = 6
    skills = ["remember_products", "social_content_performance"]

    def executar(self, entrada: dict) -> dict:
        formato = str(campo_obrigatorio(entrada, "formato")).lower()
        conteudo = campo_obrigatorio(entrada, "conteudo")
        linhas = self._carregar(formato, conteudo)
        if not linhas:
            return self._erro("Nenhuma linha de dados encontrada.", {"formato": formato})

        colunas = list(linhas[0].keys())
        numericas = {}
        for coluna in colunas:
            valores = [_para_numero(l.get(coluna)) for l in linhas]
            valores = [v for v in valores if v is not None]
            if valores and len(valores) == len(linhas):
                numericas[coluna] = {
                    "media": round(mean(valores), 2),
                    "minimo": min(valores),
                    "maximo": max(valores),
                    "soma": round(sum(valores), 2),
                }
        top_texto = {}
        for coluna in colunas:
            if coluna in numericas:
                continue
            contagem = Counter(str(l.get(coluna)) for l in linhas if l.get(coluna) not in (None, ""))
            if contagem:
                top_texto[coluna] = dict(contagem.most_common(5))
                break

        return self._resultado(
            f"Resumo de {len(linhas)} linhas e {len(colunas)} colunas.",
            {
                "formato": formato,
                "linhas": len(linhas),
                "colunas": colunas,
                "numericas": numericas,
                "top_valores": top_texto,
            },
        )

    @staticmethod
    def _carregar(formato: str, conteudo: str) -> list[dict]:
        if formato == "csv":
            leitor = csv.DictReader(io.StringIO(str(conteudo)))
            return [dict(linha) for linha in leitor if any(linha.values())]
        if formato == "json":
            dados = json.loads(conteudo)
            if isinstance(dados, list) and all(isinstance(item, dict) for item in dados):
                return dados
            raise ValueError("JSON precisa ser uma lista de objetos.")
        raise ValueError(f"Formato não suportado: '{formato}' (use 'csv' ou 'json').")
