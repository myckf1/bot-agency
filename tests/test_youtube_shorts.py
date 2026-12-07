"""Testes da extensão YouTube / Shorts do bot redes_sociais.

O especialista YouTube prepara Shorts, calendário de Shorts e análise
de retenção — tudo como rascunho, nunca publica sozinho
(requer_aprovacao_humana=True e publicado=False em todas as ações).
"""

import pytest

from app.agentes.especialistas import listar_ferramentas
from app.bots.redes_sociais import RedesSociaisBot
from app.orchestrator import Orquestrador


def test_preparar_short_titulo_com_gancho_e_link():
    bot = RedesSociaisBot()
    resultado = bot.executar({
        "acao": "preparar_short",
        "tema": "Creatina em oferta",
        "produto": "Creatina Dark Lab",
        "preco_antigo": "179,90",
        "preco": "78,90",
        "link": "https://s.shopee.com.br/2BH2A2Y5hF",
        "duracao_segundos": 29,
    })
    assert resultado["ok"] is True
    detalhes = resultado["detalhes"]
    assert detalhes["acao"] == "preparar_short"
    assert detalhes["plataforma"] == "youtube"
    assert detalhes["formato"] == "short"
    assert detalhes["publicado"] is False
    assert detalhes["requer_aprovacao_humana"] is True
    assert "179,90" in detalhes["titulo"] and "78,90" in detalhes["titulo"]
    assert "https://s.shopee.com.br/2BH2A2Y5hF" in detalhes["descricao"]
    assert "afiliado" in detalhes["descricao"].lower()
    assert "#shorts" in detalhes["hashtags"]
    assert detalhes["melhores_horarios"] == ["12:00", "19:00"]
    assert detalhes["especificacao_video"]["resolucao"] == "1080x1920"
    assert detalhes["especificacao_video"]["fps"] == 30
    assert detalhes["especificacao_video"]["proporcao"] == "9:16"


def test_preparar_short_sem_preco_usa_tema_como_titulo():
    bot = RedesSociaisBot()
    resultado = bot.executar({"acao": "preparar_short", "tema": "A crise do quartzo"})
    detalhes = resultado["detalhes"]
    assert detalhes["titulo"] == "A crise do quartzo"
    assert detalhes["link_afiliado"] is None
    assert detalhes["publicado"] is False
    assert detalhes["requer_aprovacao_humana"] is True


def test_preparar_short_exige_tema():
    bot = RedesSociaisBot()
    with pytest.raises(ValueError, match="tema"):
        bot.executar({"acao": "preparar_short"})


def test_preparar_short_limita_duracao():
    bot = RedesSociaisBot()
    resultado = bot.executar({"acao": "preparar_short", "tema": "x", "duracao_segundos": 500})
    assert resultado["detalhes"]["especificacao_video"]["duracao_sugerida_segundos"] == 60
    resultado = bot.executar({"acao": "preparar_short", "tema": "x", "duracao_segundos": 2})
    assert resultado["detalhes"]["especificacao_video"]["duracao_sugerida_segundos"] == 10


def test_calendario_shorts_7_dias_1_por_dia():
    bot = RedesSociaisBot()
    resultado = bot.executar({"acao": "calendario_shorts", "tema": "Ofertas", "dias": 7, "shorts_por_dia": 1})
    detalhes = resultado["detalhes"]
    assert detalhes["acao"] == "calendario_shorts"
    assert detalhes["plataforma"] == "youtube"
    assert len(detalhes["agenda"]) == 7
    assert all(item["formato"] == "short" for item in detalhes["agenda"])
    assert all(item["horario_sugerido"] == "12:00" for item in detalhes["agenda"])
    assert detalhes["limite_notificacoes_24h"] == 3
    assert detalhes["publicado"] is False
    assert detalhes["requer_aprovacao_humana"] is True


def test_calendario_shorts_limita_a_3_por_dia():
    bot = RedesSociaisBot()
    resultado = bot.executar({"acao": "calendario_shorts", "tema": "Ofertas", "dias": 2, "shorts_por_dia": 9})
    detalhes = resultado["detalhes"]
    assert detalhes["shorts_por_dia"] == 3
    assert len(detalhes["agenda"]) == 6


def test_analise_retencao_sem_studio_nao_inventa():
    bot = RedesSociaisBot()
    resultado = bot.executar({"acao": "analise_retencao"})
    detalhes = resultado["detalhes"]
    assert detalhes["acao"] == "analise_retencao"
    assert detalhes["metricas_studio"] == {}
    assert detalhes["shorts_preparados"] == 0
    assert detalhes["publicado"] is False
    assert detalhes["requer_aprovacao_humana"] is True
    assert "Sem métricas do YouTube Studio" in resultado["resumo"]


def test_analise_retencao_repete_so_dados_informados():
    bot = RedesSociaisBot()
    resultado = bot.executar({"acao": "analise_retencao", "apv": 82.5, "swipe_away": 12.0})
    detalhes = resultado["detalhes"]
    assert detalhes["metricas_studio"] == {"apv": 82.5, "swipe_away": 12.0}
    assert "loops" not in detalhes["metricas_studio"]


def test_bot_conhece_youtube_nas_capacidades_e_palavras_chave():
    bot = RedesSociaisBot()
    assert "youtube" in bot.capacidades
    assert "shorts" in bot.capacidades
    assert "youtube" in bot.palavras_chave
    assert "shorts" in bot.palavras_chave
    assert "youtube" in bot.palavras_chave


def test_roteamento_youtube_vai_para_redes_sociais():
    gerente = Orquestrador()
    analise = gerente.analisar_rota("qualquer", titulo="Preparar Short do YouTube", descricao="")
    assert analise["escolhido"] == "redes_sociais"


def test_ferramentas_youtube_listadas_com_aprovacao():
    ferramentas = {f["nome"]: f for f in listar_ferramentas("redes_sociais")}
    assert ferramentas["preparar_short"]["precisa_aprovacao"] is True
    assert ferramentas["calendario_shorts"]["precisa_aprovacao"] is False
    assert ferramentas["analise_retencao"]["precisa_aprovacao"] is False
    assert ferramentas["preparar_short"]["acao"] == "preparar_short"
