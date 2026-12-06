"""Planejador (Gerente v2): divide uma tarefa em subtarefas ordenadas.

O Gerente recebe uma tarefa em português e a divide em subtarefas, cada
uma com executor (bot), capacidade, entrada, dependências e prioridade —
inspirado no `Plan`/`Task` do MetaGPT, mas implementado com regras
determinísticas locais (sem LLM): a decomposição é previsível e testável.

Regras:
- Tarefa simples (um único bot resolve): 1 subtarefa, igual à tarefa.
- Tarefa composta (ex.: campanha): vários passos ordenados; um passo só
  executa depois que as suas dependências concluírem.
- O planejador NUNCA inventa executor: se nenhum bot conhecido casa com
  a tarefa, devolve 1 subtarefa com a capacidade original — o roteador
  do orquestrador decide (e falha com explicação se ninguém pontuar).

Com LLM (provedor diferente de `local`), o Gerente pode pedir sugestões
de decomposição ao modelo — mas a sugestão passa por esta mesma validação
de regras antes de virar subtarefa (ver `app/agentes/gerente.py`).
"""

import re
import unicodedata

# Prioridades padrão por tipo de passo (1 baixa – 10 alta).
PRIORIDADE_PESQUISA = 8
PRIORIDADE_EXECUCAO = 7
PRIORIDADE_RELATORIO = 6


def _normalizar(texto: str) -> str:
    """Minúsculas, sem acento, só letras/números/espaços."""
    texto = unicodedata.normalize("NFKD", (texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", texto)


def _palavras(texto: str) -> set:
    return set(re.findall(r"[a-z0-9]+", _normalizar(texto)))


def _tema_de(titulo: str, descricao: str, entrada: dict) -> str:
    """Tema/produto da tarefa (o que as subtarefas vão usar)."""
    for campo in ("produto", "tema", "termo"):
        valor = (entrada or {}).get(campo)
        if isinstance(valor, str) and valor.strip():
            return valor.strip()
    return (titulo or "").strip() or (descricao or "").strip() or "oferta"


def planejar(titulo: str, descricao: str, capacidade: str, entrada: dict | None = None) -> list[dict]:
    """Divide a tarefa em subtarefas ordenadas.

    Cada subtarefa: {ordem, titulo, bot, capacidade, entrada, depende_de,
    prioridade}. `depende_de` lista as ordens das subtarefas que precisam
    concluir antes. `entrada` já vem pronta para o bot executar.
    """
    entrada = dict(entrada or {})
    texto = f"{titulo} {descricao}"
    palavras = _palavras(texto)
    tema = _tema_de(titulo, descricao, entrada)
    capacidade_norm = _normalizar(capacidade).strip()

    # -- campanha: pesquisa -> afiliados -> redes sociais -> dados -------
    if "campanha" in palavras or "campanhas" in palavras:
        return [
            _passo(1, f"Pesquisar ofertas e preços: {tema}", "pesquisa", "pesquisa",
                   {"termo": tema}, [], PRIORIDADE_PESQUISA),
            _passo(2, f"Gerar links e roteiro da campanha: {tema}", "afiliados", "afiliados",
                   {"acao": "roteiro", "produto": tema}, [1], PRIORIDADE_EXECUCAO),
            _passo(3, f"Preparar posts da campanha: {tema}", "redes_sociais", "redes_sociais",
                   {"acao": "preparar_post", "tema": tema, "produto": tema, "plataforma": "instagram"},
                   [2], PRIORIDADE_EXECUCAO),
            _passo(4, f"Relatório da campanha: {tema}", "dados", "dados",
                   {"formato": "json", "conteudo": "", "usar_resumo_anterior": True},
                   [3], PRIORIDADE_RELATORIO),
        ]

    # -- conteúdo / post (com pesquisa antes, se pedida) ------------------
    if palavras & {"conteudo", "post", "posts", "legenda", "legendas", "reels",
                   "publicar", "publicacao", "story", "stories", "pinterest", "pin"}:
        if palavras & {"pesquisar", "pesquisa", "buscar", "busca"}:
            return [
                _passo(1, f"Pesquisar o tema: {tema}", "pesquisa", "pesquisa",
                       {"termo": tema}, [], PRIORIDADE_PESQUISA),
                _passo(2, f"Preparar post: {tema}", "redes_sociais", "redes_sociais",
                       {"acao": "preparar_post", "tema": tema, "produto": entrada.get("produto", tema),
                        "plataforma": str(entrada.get("plataforma", "instagram"))},
                       [1], PRIORIDADE_EXECUCAO),
            ]
        return [_passo(1, f"Preparar post: {tema}", "redes_sociais", "redes_sociais",
                       {**entrada, "acao": entrada.get("acao", "preparar_post"), "tema": tema},
                       [], PRIORIDADE_EXECUCAO)]

    # -- roteiro / vídeo ----------------------------------------------------
    if palavras & {"roteiro", "roteiros", "video", "videos", "script", "scripts"}:
        if palavras & {"pesquisar", "pesquisa", "buscar", "busca"}:
            return [
                _passo(1, f"Pesquisar o produto: {tema}", "pesquisa", "pesquisa",
                       {"termo": tema}, [], PRIORIDADE_PESQUISA),
                _passo(2, f"Escrever roteiro: {tema}", "afiliados", "afiliados",
                       {"acao": "roteiro", "produto": tema}, [1], PRIORIDADE_EXECUCAO),
            ]
        return [_passo(1, f"Escrever roteiro: {tema}", "afiliados", "afiliados",
                       {"acao": "roteiro", "produto": tema}, [], PRIORIDADE_EXECUCAO)]

    # -- landing page -------------------------------------------------------
    if palavras & {"landing", "pagina", "vendas"} and "landing" in palavras:
        return [_passo(1, f"Criar landing page: {tema}", "afiliados", "afiliados",
                       {"acao": "landing", "produto": tema}, [], PRIORIDADE_EXECUCAO)]

    # -- capacidade explícita: o usuário já escolheu o bot ----------------
    # (depois das regras de conteúdo, que enriquecem a entrada; antes
    # das regras de palavra-chave, que só palpitam). "prospeccao" fica
    # de fora de propósito: pode ser Caça-Clientes ou SDR — as regras
    # de funil/marca abaixo decidem.
    _CAPACIDADE_PARA_BOT = {
        "atendimento": "atendimento",
        "redes_sociais": "redes_sociais",
        "marketplace": "marketplace",
        "afiliados": "afiliados",
        "pesquisa": "pesquisa",
        "dados": "dados",
        "automacao": "automacao",
        "sdr": "sdr",
        "caca_clientes": "caca_clientes",
        "central": "central",
    }
    if capacidade_norm in _CAPACIDADE_PARA_BOT:
        bot = _CAPACIDADE_PARA_BOT[capacidade_norm]
        return [_passo(1, titulo or "Tarefa", bot, capacidade_norm,
                       dict(entrada), [], PRIORIDADE_EXECUCAO)]

    # -- prospecção de clientes --------------------------------------------
    # Pipeline completo (SDR) tem prioridade sobre a abordagem inicial
    # (Caça-Clientes): palavras de funil/CRM vão para o SDR.
    if palavras & {"lead", "leads", "icp", "funil", "crm", "pipeline",
                   "sdr", "cadencia", "pontuar", "pontuacao",
                   "qualificar", "qualificacao"}:
        return [_passo(1, titulo or "Tarefa do SDR", "sdr", "prospeccao",
                       {**entrada, "acao": entrada.get("acao", "resumo")},
                       [], PRIORIDADE_EXECUCAO)]
    if palavras & {"prospectar", "prospeccao", "marca",
                   "marcas", "parceria", "parcerias", "ugc", "freela", "freelancer"}:
        return [_passo(1, f"Preparar abordagem: {tema}", "caca_clientes", "prospeccao",
                       {**entrada, "acao": entrada.get("acao", "preparar_abordagem")},
                       [], PRIORIDADE_EXECUCAO)]

    # -- marketplace / pedido ----------------------------------------------
    if palavras & {"pedido", "pedidos", "comprar", "estoque", "catalogo", "produto", "produtos"} \
            or capacidade_norm in ("marketplace", "produtos", "precos", "estoque", "pedidos"):
        return [_passo(1, titulo or "Tarefa de marketplace", "marketplace", "marketplace",
                       dict(entrada), [], PRIORIDADE_EXECUCAO)]

    # -- relatório / dados ---------------------------------------------------
    if palavras & {"relatorio", "metricas", "desempenho", "dados", "planilha"} \
            or capacidade_norm in ("dados", "csv", "json", "estatisticas"):
        return [_passo(1, titulo or "Relatório de dados", "dados", "dados",
                       dict(entrada), [], PRIORIDADE_EXECUCAO)]

    # -- padrão: 1 subtarefa, o roteador decide o executor ------------------
    return [_passo(1, titulo or "Tarefa", None, capacidade_norm or "qualquer",
                   dict(entrada), [], PRIORIDADE_EXECUCAO)]


def _passo(ordem: int, titulo: str, bot: str | None, capacidade: str,
           entrada: dict, depende_de: list, prioridade: int) -> dict:
    return {
        "ordem": ordem,
        "titulo": titulo,
        "bot": bot,
        "capacidade": capacidade,
        "entrada": entrada,
        "depende_de": depende_de,
        "prioridade": prioridade,
    }
