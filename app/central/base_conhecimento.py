"""Base de conhecimento / RAG local da Central.

Busca por similaridade simples (sobreposição de palavras normalizadas,
sem API paga e sem modelo externo): a pergunta é comparada com cada
documento e o melhor volta com a fonte citada. Se nenhum documento
passar do limiar, a resposta é "sem base" — a IA NUNCA inventa.

O mesmo padrão de normalização do bot de atendimento (faq.json), só
que com documentos livres em vez de perguntas fixas.
"""

import re
import unicodedata

from app.central import store

# Quantas palavras em comum o documento precisa ter com a pergunta para
# valer como resposta (evita casar com qualquer palavra solta).
LIMIAR_PALAVRAS = 1

# Palavras comuns demais para contar como evidência de similaridade.
PARADA = {
    "o", "a", "os", "as", "um", "uma", "de", "do", "da", "dos", "das",
    "em", "no", "na", "nos", "nas", "e", "ou", "que", "como", "para",
    "por", "com", "se", "eu", "voce", "você", "me", "meu", "minha",
    "qual", "quais", "quando", "onde", "pra", "pro", "tem", "ter",
    "ser", "estar", "sao", "são", "nao", "não", "sim", "mais", "muito",
}


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", (texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", texto)


def _palavras_chave(texto: str) -> set:
    return {p for p in _normalizar(texto).split() if p not in PARADA and len(p) > 2}


def buscar(pergunta: str, limite: int = 3) -> list:
    """Devolve os documentos mais parecidos com a pergunta, com score.

    Cada item: {id, titulo, conteudo, fonte, score, palavras_em_comum}.
    Lista vazia = sem base para responder (nunca inventar).
    """
    pergunta_palavras = _palavras_chave(pergunta)
    if not pergunta_palavras:
        return []
    resultados = []
    for documento in store.listar_documentos():
        doc_palavras = _palavras_chave(
            f"{documento['titulo']} {documento['conteudo']}")
        em_comum = pergunta_palavras & doc_palavras
        if len(em_comum) >= LIMIAR_PALAVRAS:
            resultados.append({
                **documento,
                "score": len(em_comum),
                "palavras_em_comum": sorted(em_comum),
            })
    resultados.sort(key=lambda item: (-item["score"], item["id"]))
    return resultados[:limite]


def responder(pergunta: str) -> dict:
    """Resposta com fonte ou admissão de que não há base.

    Retorna {"encontrado": bool, "resposta": str, "fonte": str|None,
    "documento_id": int|None}. A resposta cita a fonte; sem base, diz
    isso com clareza para o motor transferir para um humano.
    """
    achados = buscar(pergunta, limite=1)
    if not achados:
        return {
            "encontrado": False,
            "resposta": ("Não encontrei essa informação na base de conhecimento. "
                         "Vou passar sua pergunta para um atendente."),
            "fonte": None,
            "documento_id": None,
        }
    melhor = achados[0]
    fonte = melhor.get("fonte") or melhor["titulo"]
    return {
        "encontrado": True,
        "resposta": f"{melhor['conteudo']} (Fonte: {fonte})",
        "fonte": fonte,
        "documento_id": melhor["id"],
    }
