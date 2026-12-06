"""Testes dos 5 bots especializados (sem acesso à rede real: as funções de
rede são substituídas por versões fixas via monkeypatch)."""

from app.bots.afiliados import AfiliadosBot
from app.bots.atendimento import AtendimentoBot
from app.bots.automacao import AutomacaoBot
from app.bots.dados import DadosBot
from app.bots.marketplace import MarketplaceBot
from app.bots.pesquisa import PesquisaBot
from app.bots.redes_sociais import RedesSociaisBot


def test_atendimento_responde_pergunta_conhecida():
    bot = AtendimentoBot()
    resultado = bot.executar({"mensagem": "Qual o prazo de entrega do meu pedido?"})
    assert resultado["ok"] is True
    assert resultado["detalhes"]["acao"] == "responder"
    assert "prazo" in resultado["detalhes"]["resposta"].lower()


def test_atendimento_encaminha_para_humano_quando_nao_sabe():
    bot = AtendimentoBot()
    resultado = bot.executar({"mensagem": "Quero saber sobre física quântica"})
    assert resultado["ok"] is True
    assert resultado["detalhes"]["acao"] == "encaminhar_humano"


def test_atendimento_exige_mensagem():
    bot = AtendimentoBot()
    try:
        bot.executar({})
    except ValueError as erro:
        assert "mensagem" in str(erro)
    else:
        raise AssertionError("Devia levantar ValueError sem 'mensagem'")


def test_redes_sociais_prepara_mas_nunca_publica():
    bot = RedesSociaisBot()
    resultado = bot.executar({"tema": "Air Fryer em oferta", "produto": "Air Fryer Mondial", "plataforma": "instagram"})
    assert resultado["ok"] is True
    detalhes = resultado["detalhes"]
    assert detalhes["publicado"] is False
    assert detalhes["requer_aprovacao_humana"] is True
    assert "Air Fryer Mondial" in detalhes["legenda"]
    assert detalhes["melhores_horarios"] == ["11:00", "19:00"]
    assert any(tag.startswith("#") for tag in detalhes["hashtags"])


def test_pesquisa_resume_com_fontes(monkeypatch):
    def busca_falsa(termo, limite=5):
        return [
            {"titulo": "Guia de testes", "url": "https://exemplo.com/guia", "trecho": "Como testar bots."},
            {"titulo": "Outro guia", "url": "https://exemplo.com/outro", "trecho": "Mais testes."},
        ]

    monkeypatch.setattr("app.bots.pesquisa.buscar_duckduckgo", busca_falsa)
    bot = PesquisaBot()
    resultado = bot.executar({"termo": "como testar bots"})
    assert resultado["ok"] is True
    assert len(resultado["detalhes"]["fontes"]) == 2
    assert resultado["detalhes"]["fontes"][0]["url"] == "https://exemplo.com/guia"


def test_pesquisa_falha_sem_resultado(monkeypatch):
    monkeypatch.setattr("app.bots.pesquisa.buscar_duckduckgo", lambda termo, limite=5: [])
    monkeypatch.setattr("app.bots.pesquisa.buscar_wikipedia", lambda termo, limite=5: [])
    bot = PesquisaBot()
    resultado = bot.executar({"termo": "termo que não existe em lugar nenhum"})
    assert resultado["ok"] is False


def test_dados_resume_csv():
    bot = DadosBot()
    csv = "produto,preco,vendas\nRelogio A,100,10\nRelogio B,200,30\nRelogio A,150,20\n"
    resultado = bot.executar({"formato": "csv", "conteudo": csv})
    assert resultado["ok"] is True
    detalhes = resultado["detalhes"]
    assert detalhes["linhas"] == 3
    assert detalhes["numericas"]["preco"]["media"] == 150.0
    assert detalhes["numericas"]["vendas"]["soma"] == 60
    assert detalhes["top_valores"]["produto"]["Relogio A"] == 2


def test_dados_resume_json():
    bot = DadosBot()
    resultado = bot.executar(
        {"formato": "json", "conteudo": '[{"item": "a", "valor": 5}, {"item": "b", "valor": 15}]'}
    )
    assert resultado["ok"] is True
    assert resultado["detalhes"]["numericas"]["valor"]["media"] == 10.0


def test_dados_rejeita_formato_desconhecido():
    bot = DadosBot()
    try:
        bot.executar({"formato": "xml", "conteudo": "<a/>"})
    except ValueError as erro:
        assert "xml" in str(erro)
    else:
        raise AssertionError("Devia levantar ValueError para formato desconhecido")


class _RespostaFalsa:
    status_code = 200
    text = "<html><body>Preço: R$ 99,90 e R$ 1.234,56</body></html>"
    content = text.encode("utf-8")


def test_automacao_verifica_site(monkeypatch):
    monkeypatch.setattr("app.bots.automacao.baixar_pagina", lambda url, timeout=15: _RespostaFalsa())
    bot = AutomacaoBot()
    resultado = bot.executar({"url": "https://example.com", "tipo": "verificar_site"})
    assert resultado["ok"] is True
    assert resultado["detalhes"]["status_http"] == 200
    assert resultado["detalhes"]["tamanho_bytes"] > 0
    assert len(resultado["detalhes"]["hash"]) == 16


def test_automacao_detecta_mudanca(monkeypatch):
    monkeypatch.setattr("app.bots.automacao.baixar_pagina", lambda url, timeout=15: _RespostaFalsa())
    bot = AutomacaoBot()
    resultado = bot.executar({"url": "https://example.com", "hash_anterior": "0000000000000000"})
    assert resultado["detalhes"]["mudou"] is True
    resultado2 = bot.executar({"url": "https://example.com", "hash_anterior": resultado["detalhes"]["hash"]})
    assert resultado2["detalhes"]["mudou"] is False


def test_automacao_encontra_precos(monkeypatch):
    monkeypatch.setattr("app.bots.automacao.baixar_pagina", lambda url, timeout=15: _RespostaFalsa())
    bot = AutomacaoBot()
    resultado = bot.executar({"url": "https://example.com", "tipo": "preco"})
    assert resultado["ok"] is True
    assert "R$ 99,90" in resultado["detalhes"]["precos"]
    assert "R$ 1.234,56" in resultado["detalhes"]["precos"]


def test_automacao_falha_quando_site_cai(monkeypatch):
    def baixa_quebrada(url, timeout=15):
        raise ConnectionError("sem rede")

    monkeypatch.setattr("app.bots.automacao.baixar_pagina", baixa_quebrada)
    bot = AutomacaoBot()
    resultado = bot.executar({"url": "https://example.com"})
    assert resultado["ok"] is False


# ---------------------------------------------------------------- marketplace

def test_marketplace_lista_produtos_de_exemplo():
    bot = MarketplaceBot()
    resultado = bot.executar({"acao": "listar_produtos"})
    assert resultado["ok"] is True
    assert len(resultado["detalhes"]["produtos"]) == 6
    assert resultado["detalhes"]["fonte"] == "dados de exemplo locais"


def test_marketplace_consulta_produto_por_nome():
    bot = MarketplaceBot()
    resultado = bot.executar({"acao": "consultar_produto", "termo": "air fryer"})
    assert resultado["ok"] is True
    assert resultado["detalhes"]["produto"]["id"] == "EX-004"
    assert resultado["detalhes"]["produto"]["preco"] == 299.0


def test_marketplace_verifica_estoque():
    bot = MarketplaceBot()
    resultado = bot.executar({"acao": "verificar_estoque", "produto_id": "EX-002"})
    assert resultado["ok"] is True
    assert resultado["detalhes"]["estoque"] == 0
    assert resultado["detalhes"]["disponivel"] is False


def test_marketplace_cria_pedido_e_registra():
    bot = MarketplaceBot()
    resultado = bot.executar({"acao": "criar_pedido", "produto_id": "EX-001", "quantidade": 2})
    assert resultado["ok"] is True
    pedido = resultado["detalhes"]["pedido"]
    assert pedido["produto"] == "Relógio Analógico Clássico"
    assert pedido["total"] == 299.8


def test_marketplace_recusa_pedido_sem_estoque():
    bot = MarketplaceBot()
    resultado = bot.executar({"acao": "criar_pedido", "produto_id": "EX-002", "quantidade": 1})
    assert resultado["ok"] is False
    assert "Estoque insuficiente" in resultado["resumo"]


def test_marketplace_acao_desconhecida():
    bot = MarketplaceBot()
    resultado = bot.executar({"acao": "teletransportar"})
    assert resultado["ok"] is False


# ---------------------------------------------------------------- afiliados

def test_afiliados_lista_campanhas():
    bot = AfiliadosBot()
    resultado = bot.executar({"acao": "listar_campanhas"})
    assert resultado["ok"] is True
    assert len(resultado["detalhes"]["campanhas"]) == 3


def test_afiliados_gera_link_de_exemplo():
    bot = AfiliadosBot()
    resultado = bot.executar({"acao": "gerar_link", "produto": "Relógio Analógico", "campanha": "Relógios em oferta"})
    assert resultado["ok"] is True
    link = resultado["detalhes"]["link"]
    assert link.startswith("https://exemplo.com/oferta/")
    assert "relogio-analogico" in link


def test_afiliados_relatorio_comissoes():
    bot = AfiliadosBot()
    resultado = bot.executar({"acao": "relatorio_comissoes"})
    assert resultado["ok"] is True
    totais = resultado["detalhes"]["totais"]
    assert totais["vendas"] == 79
    assert totais["comissao_total"] == 841.5
    assert totais["cliques"] == 2450
    primeira = resultado["detalhes"]["por_campanha"][0]
    assert primeira["taxa_conversao"] == 4.0  # 48/1200


def test_afiliados_resumo():
    bot = AfiliadosBot()
    resultado = bot.executar({"acao": "resumo"})
    assert resultado["ok"] is True
    assert resultado["detalhes"]["totais"]["campanhas_ativas"] == 2


def test_afiliados_roteiro_estrutura():
    bot = AfiliadosBot()
    resultado = bot.executar({"acao": "roteiro", "produto": "Relógio Poedagar", "preco": "R$ 79,90"})
    assert resultado["ok"] is True
    estrutura = resultado["detalhes"]["estrutura"]
    assert set(estrutura) == {"gancho_0_3s", "problema", "demonstracao", "resultado", "cta_duplo"}
    assert "Relógio Poedagar" in estrutura["gancho_0_3s"]
    assert "R$ 79,90" in estrutura["cta_duplo"]


def test_afiliados_roteiro_exige_produto():
    bot = AfiliadosBot()
    try:
        bot.executar({"acao": "roteiro"})
    except ValueError as erro:
        assert "produto" in str(erro)
    else:
        raise AssertionError("Devia levantar ValueError sem 'produto'")
