"""Bot de pesquisa: pesquisa na web pública e resume achados com fontes.

Usa a busca pública do DuckDuckGo (sem login, sem chave) e, como reserva,
a API pública de busca da Wikipédia. Devolve sempre as fontes (título e
URL) junto com o resumo — nunca inventa resultado.
"""

import re
from html.parser import HTMLParser

from app.bots.base import BotBase, campo_obrigatorio
from app.bots.http import baixar


class _ParserDuckDuckGo(HTMLParser):
    """Extrai título, URL e trecho dos resultados do DuckDuckGo HTML."""

    def __init__(self) -> None:
        super().__init__()
        self.resultados: list[dict] = []
        self._atual: dict | None = None
        self._campo: str | None = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classe = attrs.get("class", "")
        if tag == "a" and "result__a" in classe:
            self._atual = {"titulo": "", "url": attrs.get("href", ""), "trecho": ""}
            self._campo = "titulo"
        elif tag == "a" and "result__snippet" in classe and self._atual is not None:
            self._campo = "trecho"

    def handle_data(self, data):
        if self._atual is not None and self._campo:
            self._atual[self._campo] += data.strip() + " "

    def handle_endtag(self, tag):
        if tag == "a" and self._atual is not None and self._campo == "trecho":
            self._atual["titulo"] = self._atual["titulo"].strip()
            self._atual["trecho"] = self._atual["trecho"].strip()
            if self._atual["titulo"] and self._atual["url"]:
                self.resultados.append(self._atual)
            self._atual, self._campo = None, None
        elif tag == "a" and self._campo == "titulo":
            self._campo = None


def buscar_duckduckgo(termo: str, limite: int = 5) -> list[dict]:
    """Busca no DuckDuckGo HTML e devolve [{titulo, url, trecho}]."""
    resposta = baixar("https://html.duckduckgo.com/html/", params={"q": termo})
    parser = _ParserDuckDuckGo()
    parser.feed(resposta.text)
    return parser.resultados[:limite]


def buscar_wikipedia(termo: str, limite: int = 5) -> list[dict]:
    """Busca na Wikipédia (pt) e devolve [{titulo, url, trecho}]."""
    resposta = baixar(
        "https://pt.wikipedia.org/w/api.php",
        params={
            "action": "query",
            "list": "search",
            "srsearch": termo,
            "format": "json",
        },
    )
    achados = resposta.json().get("query", {}).get("search", [])
    resultados = []
    for item in achados[:limite]:
        resultados.append(
            {
                "titulo": item["title"],
                "url": f"https://pt.wikipedia.org/wiki/{item['title'].replace(' ', '_')}",
                "trecho": re.sub(r"<[^>]+>", "", item.get("snippet", "")),
            }
        )
    return resultados


class PesquisaBot(BotBase):
    nome = "pesquisa"
    descricao = "Pesquisa na web e resume achados com fontes."
    capacidades = ["pesquisa", "web", "resumo", "imagens"]
    palavras_chave = ["pesquisa", "pesquisar", "buscar", "busca", "fonte", "fontes", "resumo", "resumir", "investigar", "imagem", "imagens", "foto", "fotos"]
    papel = "Pesquisa e inteligência"
    prioridade = 6
    skills = ["image_search", "caca-ofertas-geral"]

    def executar(self, entrada: dict) -> dict:
        termo = campo_obrigatorio(entrada, "termo")
        limite = int(entrada.get("limite", 5))
        fontes: list[dict] = []
        origem = "nenhuma"
        for buscar, nome_origem in (
            (buscar_duckduckgo, "duckduckgo"),
            (buscar_wikipedia, "wikipedia"),
        ):
            try:
                fontes = buscar(termo, limite)
            except Exception:
                fontes = []
            if fontes:
                origem = nome_origem
                break
        if not fontes:
            return self._erro(
                f"Nenhum resultado encontrado para '{termo}' (busca indisponível ou sem retorno).",
                {"termo": termo, "fontes": []},
            )
        return self._resultado(
            f"Encontrei {len(fontes)} fonte(s) sobre '{termo}'.",
            {"termo": termo, "origem": origem, "fontes": fontes},
        )
