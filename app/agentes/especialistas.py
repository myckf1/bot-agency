"""Agentes especialistas do SDK (openai-agents-python).

Cada bot da agência vira um `Agent` do SDK, com as suas ações expostas
como ferramentas (`function_tool`). Ferramentas que publicam, compram,
vendem ou enviam nascem com `needs_approval=True`: quando o modelo tenta
usá-las, a execução pausa e vira interrupção — nada acontece sem a
aprovação humana (ver `app/agentes/gerente.py` e a tabela `aprovacoes`).

A importação do SDK é preguiçosa: construir agentes exige o pacote
`openai-agents` instalado; sem ele, a função levanta erro claro e o
caminho determinístico (orquestrador + bots) continua funcionando.

Ferramentas por bot (nome, ação, precisa de aprovação):
- redes_sociais: preparar_post (SIM), calendario, metricas,
  relatorio_performance, preparar_short (SIM), calendario_shorts,
  analise_retencao
- afiliados: gerar_link, roteiro, landing, relatorio_comissoes
- marketplace: listar_produtos, consultar_produto, verificar_estoque,
  criar_pedido (SIM — venda), cacar_ofertas
- caca_clientes: preparar_abordagem (SIM — envio), listar_segmentos
- sdr: resumo, pontuar_lead, gerar_copy (SIM — envio), listar_leads,
  metricas
- atendimento: responder
- pesquisa: pesquisar
- dados: resumir
- automacao: verificar_site, buscar_preco
"""

import json

from app import registry

# Ferramenta -> precisa de aprovação humana? (fonte de verdade para
# testes e para o dashboard; a flag vai também para o function_tool.)
FERRAMENTAS = {
    "redes_sociais": [
        {"nome": "preparar_post", "acao": "preparar_post", "precisa_aprovacao": True,
         "descricao": "Prepara um post (rascunho, nunca publica)."},
        {"nome": "calendario", "acao": "calendario", "precisa_aprovacao": False,
         "descricao": "Monta o calendário de posts."},
        {"nome": "metricas", "acao": "metricas", "precisa_aprovacao": False,
         "descricao": "Resultados do histórico local."},
        {"nome": "relatorio_performance", "acao": "relatorio_performance", "precisa_aprovacao": False,
         "descricao": "Relatório de performance dos posts preparados."},
        {"nome": "preparar_short", "acao": "preparar_short", "precisa_aprovacao": True,
         "descricao": "Prepara um Short do YouTube (título, descrição com link de afiliado, hashtags, formato 1080x1920). Rascunho, nunca publica."},
        {"nome": "calendario_shorts", "acao": "calendario_shorts", "precisa_aprovacao": False,
         "descricao": "Monta o calendário de Shorts (1 a 3 por dia)."},
        {"nome": "analise_retencao", "acao": "analise_retencao", "precisa_aprovacao": False,
         "descricao": "Relatório de retenção de Shorts (histórico local + métricas do YouTube Studio informadas)."},
    ],
    "afiliados": [
        {"nome": "gerar_link", "acao": "gerar_link", "precisa_aprovacao": False,
         "descricao": "Gera um link de exemplo para um produto."},
        {"nome": "roteiro", "acao": "roteiro", "precisa_aprovacao": False,
         "descricao": "Rascunho de roteiro de vídeo curto."},
        {"nome": "landing", "acao": "landing", "precisa_aprovacao": False,
         "descricao": "Estrutura de landing page (rascunho)."},
        {"nome": "relatorio_comissoes", "acao": "relatorio_comissoes", "precisa_aprovacao": False,
         "descricao": "Relatório de comissões (dados de exemplo)."},
    ],
    "marketplace": [
        {"nome": "listar_produtos", "acao": "listar_produtos", "precisa_aprovacao": False,
         "descricao": "Lista o catálogo de exemplo."},
        {"nome": "consultar_produto", "acao": "consultar_produto", "precisa_aprovacao": False,
         "descricao": "Busca um produto por nome ou id."},
        {"nome": "verificar_estoque", "acao": "verificar_estoque", "precisa_aprovacao": False,
         "descricao": "Verifica o estoque de um produto."},
        {"nome": "criar_pedido", "acao": "criar_pedido", "precisa_aprovacao": True,
         "descricao": "Cria um pedido (venda — exige aprovação humana)."},
        {"nome": "cacar_ofertas", "acao": "cacar_ofertas", "precisa_aprovacao": False,
         "descricao": "Lista ofertas do catálogo de exemplo por desconto."},
    ],
    "caca_clientes": [
        {"nome": "preparar_abordagem", "acao": "preparar_abordagem", "precisa_aprovacao": True,
         "descricao": "Rascunho de abordagem para uma marca (nunca envia)."},
        {"nome": "listar_segmentos", "acao": "listar_segmentos", "precisa_aprovacao": False,
         "descricao": "Lista segmentos sugeridos para prospecção."},
    ],
    "sdr": [
        {"nome": "resumo", "acao": "resumo", "precisa_aprovacao": False,
         "descricao": "Visão geral do funil de vendas."},
        {"nome": "pontuar_lead", "acao": "pontuar_lead", "precisa_aprovacao": False,
         "descricao": "Pontua um lead de 0 a 100."},
        {"nome": "gerar_copy", "acao": "gerar_copy", "precisa_aprovacao": True,
         "descricao": "Gera copy comercial (envio exige aprovação humana)."},
        {"nome": "listar_leads", "acao": "listar_leads", "precisa_aprovacao": False,
         "descricao": "Lista leads do funil."},
        {"nome": "metricas", "acao": "metricas", "precisa_aprovacao": False,
         "descricao": "Métricas do funil, mensagens e aprovações."},
    ],
    "atendimento": [
        {"nome": "responder", "acao": "responder", "precisa_aprovacao": False,
         "descricao": "Responde com a base de conhecimento local."},
    ],
    "pesquisa": [
        {"nome": "pesquisar", "acao": "pesquisar", "precisa_aprovacao": False,
         "descricao": "Pesquisa na web pública com fontes."},
    ],
    "dados": [
        {"nome": "resumir", "acao": "resumir", "precisa_aprovacao": False,
         "descricao": "Resume CSV/JSON com estatísticas."},
    ],
    "automacao": [
        {"nome": "verificar_site", "acao": "verificar_site", "precisa_aprovacao": False,
         "descricao": "Verifica se um site responde e se mudou."},
        {"nome": "buscar_preco", "acao": "buscar_preco", "precisa_aprovacao": False,
         "descricao": "Procura preços em reais numa página pública."},
    ],
}


def listar_ferramentas(nome_bot: str) -> list[dict]:
    """Ferramentas de um bot (sem construir o Agent)."""
    if nome_bot not in FERRAMENTAS:
        raise ValueError(f"Bot desconhecido para ferramentas: '{nome_bot}'")
    return [dict(f) for f in FERRAMENTAS[nome_bot]]


def _chamar_bot(bot_nome: str, entrada: dict) -> str:
    """Executa o bot e devolve o resultado como JSON (texto da tool)."""
    instancia = registry.instanciar(bot_nome)
    resultado = instancia.executar(entrada)
    return json.dumps(resultado, ensure_ascii=False)


# ------------------------------------------------- funções das ferramentas
# Cada função vira um function_tool do SDK. Os parâmetros tipados viram
# o esquema JSON da ferramenta; o retorno é o JSON do resultado do bot.

def _preparar_post(tema: str, plataforma: str = "instagram", produto: str = "") -> str:
    """Prepara um post (rascunho, nunca publica sozinho)."""
    entrada: dict = {"acao": "preparar_post", "tema": tema, "plataforma": plataforma}
    if produto:
        entrada["produto"] = produto
    return _chamar_bot("redes_sociais", entrada)


def _calendario(tema: str, dias: int = 7, plataforma: str = "instagram") -> str:
    """Monta o calendário de posts para os próximos dias."""
    return _chamar_bot("redes_sociais", {"acao": "calendario", "tema": tema, "dias": dias, "plataforma": plataforma})


def _metricas_redes() -> str:
    """Resultados do histórico local de redes sociais."""
    return _chamar_bot("redes_sociais", {"acao": "metricas"})


def _relatorio_performance() -> str:
    """Relatório de performance dos posts preparados (números reais do histórico)."""
    return _chamar_bot("redes_sociais", {"acao": "relatorio_performance"})


def _preparar_short(tema: str, produto: str = "", preco: str = "", preco_antigo: str = "", link: str = "", duracao_segundos: int = 30) -> str:
    """Prepara um Short do YouTube (rascunho, nunca publica sozinho)."""
    entrada: dict = {"acao": "preparar_short", "tema": tema, "duracao_segundos": duracao_segundos}
    if produto:
        entrada["produto"] = produto
    if preco:
        entrada["preco"] = preco
    if preco_antigo:
        entrada["preco_antigo"] = preco_antigo
    if link:
        entrada["link"] = link
    return _chamar_bot("redes_sociais", entrada)


def _calendario_shorts(tema: str, dias: int = 7, shorts_por_dia: int = 1) -> str:
    """Monta o calendário de Shorts para os próximos dias (1 a 3 por dia)."""
    return _chamar_bot("redes_sociais", {"acao": "calendario_shorts", "tema": tema, "dias": dias, "shorts_por_dia": shorts_por_dia})


def _analise_retencao(apv: float = None, swipe_away: float = None, loops: float = None, views: int = None) -> str:
    """Relatório de retenção de Shorts (histórico local + métricas do Studio informadas)."""
    entrada: dict = {"acao": "analise_retencao"}
    if apv is not None:
        entrada["apv"] = apv
    if swipe_away is not None:
        entrada["swipe_away"] = swipe_away
    if loops is not None:
        entrada["loops"] = loops
    if views is not None:
        entrada["views"] = views
    return _chamar_bot("redes_sociais", entrada)


def _gerar_link(produto: str, campanha: str = "geral") -> str:
    """Gera um link de exemplo para um produto."""
    return _chamar_bot("afiliados", {"acao": "gerar_link", "produto": produto, "campanha": campanha})


def _roteiro(produto: str, preco: str = "") -> str:
    """Rascunho de roteiro de vídeo curto para um produto."""
    return _chamar_bot("afiliados", {"acao": "roteiro", "produto": produto, "preco": preco})


def _landing(produto: str, preco: str = "") -> str:
    """Estrutura de landing page (rascunho) para um produto."""
    return _chamar_bot("afiliados", {"acao": "landing", "produto": produto, "preco": preco})


def _relatorio_comissoes() -> str:
    """Relatório de comissões (dados de exemplo)."""
    return _chamar_bot("afiliados", {"acao": "relatorio_comissoes"})


def _listar_produtos() -> str:
    """Lista o catálogo de exemplo."""
    return _chamar_bot("marketplace", {"acao": "listar_produtos"})


def _consultar_produto(termo: str) -> str:
    """Busca um produto por nome ou id."""
    return _chamar_bot("marketplace", {"acao": "consultar_produto", "termo": termo})


def _verificar_estoque(produto_id: str) -> str:
    """Verifica o estoque de um produto."""
    return _chamar_bot("marketplace", {"acao": "verificar_estoque", "produto_id": produto_id})


def _criar_pedido(produto_id: str, quantidade: int) -> str:
    """Cria um pedido (venda — exige aprovação humana)."""
    return _chamar_bot("marketplace", {"acao": "criar_pedido", "produto_id": produto_id, "quantidade": quantidade})


def _cacar_ofertas(limite: int = 5) -> str:
    """Lista ofertas do catálogo de exemplo por desconto."""
    return _chamar_bot("marketplace", {"acao": "cacar_ofertas", "limite": limite})


def _preparar_abordagem(marca: str, nicho: str, produto: str = "", canal: str = "e-mail", tom: str = "direto") -> str:
    """Rascunho de abordagem para uma marca (nunca envia sozinho)."""
    return _chamar_bot("caca_clientes", {"acao": "preparar_abordagem", "marca": marca, "nicho": nicho, "produto": produto, "canal": canal, "tom": tom})


def _listar_segmentos() -> str:
    """Lista segmentos sugeridos para prospecção."""
    return _chamar_bot("caca_clientes", {"acao": "listar_segmentos"})


def _resumo_sdr() -> str:
    """Visão geral do funil de vendas do SDR."""
    return _chamar_bot("sdr", {"acao": "resumo"})


def _pontuar_lead(lead_id: int) -> str:
    """Pontua um lead de 0 a 100."""
    return _chamar_bot("sdr", {"acao": "pontuar_lead", "lead_id": lead_id})


def _gerar_copy(lead_id: int, tipo: str = "email", variacao: int = 0) -> str:
    """Gera copy comercial para um lead (envio exige aprovação humana)."""
    return _chamar_bot("sdr", {"acao": "gerar_copy", "lead_id": lead_id, "tipo": tipo, "variacao": variacao})


def _listar_leads(estagio: str = "") -> str:
    """Lista leads do funil (filtro opcional por estágio)."""
    entrada: dict = {"acao": "listar_leads"}
    if estagio:
        entrada["estagio"] = estagio
    return _chamar_bot("sdr", entrada)


def _metricas_sdr() -> str:
    """Métricas do funil, mensagens e aprovações do SDR."""
    return _chamar_bot("sdr", {"acao": "metricas"})


def _responder(mensagem: str) -> str:
    """Responde com a base de conhecimento local."""
    return _chamar_bot("atendimento", {"mensagem": mensagem})


def _pesquisar(termo: str, limite: int = 5) -> str:
    """Pesquisa na web pública e devolve fontes."""
    return _chamar_bot("pesquisa", {"termo": termo, "limite": limite})


def _resumir(formato: str, conteudo: str) -> str:
    """Resume CSV/JSON com estatísticas."""
    return _chamar_bot("dados", {"formato": formato, "conteudo": conteudo})


def _verificar_site(url: str) -> str:
    """Verifica se um site público responde e se mudou."""
    return _chamar_bot("automacao", {"url": url, "tipo": "verificar_site"})


def _buscar_preco(url: str) -> str:
    """Procura preços em reais numa página pública."""
    return _chamar_bot("automacao", {"url": url, "tipo": "preco"})


# Função Python de cada ferramenta (por bot, na mesma ordem de FERRAMENTAS).
_FUNCOES = {
    "redes_sociais": [
        (_preparar_post, True), (_calendario, False), (_metricas_redes, False),
        (_relatorio_performance, False), (_preparar_short, True),
        (_calendario_shorts, False), (_analise_retencao, False),
    ],
    "afiliados": [
        (_gerar_link, False), (_roteiro, False), (_landing, False),
        (_relatorio_comissoes, False),
    ],
    "marketplace": [
        (_listar_produtos, False), (_consultar_produto, False), (_verificar_estoque, False),
        (_criar_pedido, True), (_cacar_ofertas, False),
    ],
    "caca_clientes": [(_preparar_abordagem, True), (_listar_segmentos, False)],
    "sdr": [
        (_resumo_sdr, False), (_pontuar_lead, False), (_gerar_copy, True),
        (_listar_leads, False), (_metricas_sdr, False),
    ],
    "atendimento": [(_responder, False)],
    "pesquisa": [(_pesquisar, False)],
    "dados": [(_resumir, False)],
    "automacao": [(_verificar_site, False), (_buscar_preco, False)],
}


def construir_agente_especialista(nome_bot: str):
    """Constrói o Agent do SDK para um bot (lazy import do SDK)."""
    if nome_bot not in FERRAMENTAS:
        raise ValueError(f"Bot desconhecido para agente especialista: '{nome_bot}'")
    try:
        from agents import Agent, function_tool
    except ImportError as erro:
        raise RuntimeError(
            "Pacote `openai-agents` não instalado. Instale com "
            "`pip install openai-agents==0.26.2` ou use o caminho "
            "determinístico (orquestrador)."
        ) from erro
    classe = registry.CLASSES_DISPONIVEIS.get(nome_bot)
    papel = getattr(classe, "papel", nome_bot) if classe else nome_bot
    descricao = getattr(classe, "descricao", "") if classe else ""
    skills = getattr(classe, "skills", []) if classe else []
    ferramentas = [
        function_tool(funcao, needs_approval=precisa)
        for funcao, precisa in _FUNCOES[nome_bot]
    ]
    instrucoes = (
        f"Você é o bot especialista {nome_bot} da agência ({papel}). {descricao} "
        f"Skills (playbooks) que você segue: {', '.join(skills) or 'nenhuma'}. "
        "Use apenas as suas ferramentas. Nunca invente preços, resultados ou "
        "contatos. Nunca publique, compre, venda ou envie nada sem aprovação "
        "humana — as ferramentas marcadas exigem aprovação antes de executar."
    )
    return Agent(
        name=f"especialista_{nome_bot}",
        instructions=instrucoes,
        tools=ferramentas,
    )
