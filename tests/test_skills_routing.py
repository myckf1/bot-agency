"""Testes da distribuição de skills e do bot novo caca_clientes.

Roteamento por palavras (capacidade "qualquer"): o gerente precisa
encaminhar cada tipo de tarefa ao bot dono da skill certa.
"""

import pytest
from fastapi.testclient import TestClient

from app import registry, store
from app.bots.caca_clientes import CacaClientesBot
from app.main import app
from app.orchestrator import Orquestrador


@pytest.fixture()
def gerente():
    return Orquestrador()


# ---------------------------------------------------------- roteamento

def test_prospeccao_vai_para_caca_clientes(gerente):
    analise = gerente.analisar_rota(
        "qualquer", titulo="Prospectar marcas de suplemento para parceria UGC", descricao=""
    )
    assert analise["escolhido"] == "caca_clientes"
    assert analise["pontuacao_escolhido"] == 8  # prospectar + marcas + parceria + ugc


def test_roteiro_tiktok_vai_para_afiliados(gerente):
    analise = gerente.analisar_rota(
        "qualquer", titulo="Escrever roteiro TikTok do Poedagar", descricao=""
    )
    assert analise["escolhido"] == "afiliados"
    assert analise["pontuacao_escolhido"] == 4  # roteiro + tiktok


def test_post_pinterest_vai_para_redes_sociais(gerente):
    analise = gerente.analisar_rota(
        "qualquer", titulo="Criar post Pinterest de oferta", descricao=""
    )
    assert analise["escolhido"] == "redes_sociais"
    assert analise["pontuacao_escolhido"] == 4  # post + pinterest


def test_cacar_cupons_vai_para_afiliados(gerente):
    # Decisão: caça de ofertas e cupons é do afiliados, dono principal da
    # skill caca-ofertas-geral. O marketplace usa a skill como apoio.
    analise = gerente.analisar_rota("qualquer", titulo="Caçar cupons de creatina", descricao="")
    assert analise["escolhido"] == "afiliados"
    assert analise["pontuacao_escolhido"] == 4  # caçar + cupons


def test_buscar_imagem_vai_para_pesquisa(gerente):
    analise = gerente.analisar_rota("qualquer", titulo="Buscar imagem do relógio", descricao="")
    assert analise["escolhido"] == "pesquisa"
    assert analise["pontuacao_escolhido"] == 4  # buscar + imagem


def test_salvar_produto_na_lista_vai_para_dados(gerente):
    analise = gerente.analisar_rota(
        "qualquer", titulo="Salvar produto na lista de desejos", descricao=""
    )
    assert analise["escolhido"] == "dados"
    assert analise["pontuacao_escolhido"] == 4  # salvar + lista


def test_followup_com_cliente_vai_para_atendimento(gerente):
    analise = gerente.analisar_rota("qualquer", titulo="Fazer follow-up com cliente", descricao="")
    assert analise["escolhido"] == "atendimento"
    assert analise["pontuacao_escolhido"] == 4  # follow + cliente


def test_capacidade_prospeccao_vai_para_caca_clientes(gerente):
    analise = gerente.analisar_rota("prospeccao", titulo="Achar marcas", descricao="")
    assert analise["escolhido"] == "caca_clientes"
    assert analise["pontuacao_escolhido"] >= 10


def test_capacidade_roteiros_vai_para_afiliados(gerente):
    assert gerente.analisar_rota("roteiros")["escolhido"] == "afiliados"


def test_capacidade_pinterest_vai_para_redes_sociais(gerente):
    assert gerente.analisar_rota("pinterest")["escolhido"] == "redes_sociais"


def test_capacidade_cupons_vai_para_afiliados(gerente):
    assert gerente.analisar_rota("cupons")["escolhido"] == "afiliados"


def test_tarefa_de_prospeccao_executa_de_ponta_a_ponta(gerente):
    tarefa = gerente.criar_tarefa(
        "Prospectar marcas de suplemento para parceria UGC",
        "prospeccao",
        entrada={"acao": "preparar_abordagem", "marca": "Marca Exemplo", "nicho": "suplementos"},
    )
    processada = gerente.processar_tarefa(tarefa["id"])
    assert processada["estado"] == "concluída"
    assert processada["bot_id"] == "caca_clientes"
    detalhes = processada["resultado"]["detalhes"]
    assert detalhes["enviado"] is False
    assert detalhes["requer_aprovacao_humana"] is True
    assert "Marca Exemplo" in detalhes["rascunho"]


# ---------------------------------------------------------- skills no registro

def test_todos_os_bots_tem_campo_skills():
    bots = {b["nome"]: b for b in store.listar_bots()}
    assert len(bots) == 10
    assert all("skills" in b for b in bots.values())


def test_skills_por_bot():
    bots = {b["nome"]: b["skills"] for b in store.listar_bots()}
    assert bots["afiliados"] == [
        "tiktok-shop-afiliado",
        "affiliate-tiktok-script-writer",
        "affiliate-landing-page-creator",
        "caca-ofertas-geral",
        "verified-affiliate-link",
        "coupon-pairing",
        "commission-reconciliation",
        "deal-verification",
    ]
    assert bots["redes_sociais"] == [
        "social_publishing",
        "social_content_performance",
        "pinterest-afiliado",
        "mike-video-production",
        "channel-calendar",
        "youtube-shorts-desk",
        "prepublish-price-gate",
    ]
    assert bots["marketplace"] == [
        "caca-ofertas-geral",
        "smb_product_shots",
        "remember_products",
        "catalog-integrity",
        "catalog-sync",
        "product-request-routing",
        "safe-product-assets",
    ]
    assert bots["pesquisa"] == [
        "image_search",
        "caca-ofertas-geral",
        "evidence-research",
        "product-discovery",
        "trend-monitor",
        "asset-provenance",
    ]
    assert bots["dados"] == [
        "remember_products",
        "social_content_performance",
        "catalog-audit",
        "affiliate-analytics",
        "independent-qa",
        "cost-audit",
    ]
    assert bots["caca_clientes"] == [
        "customer_outreach",
        "ethical-prospecting",
        "ugc-brand-research",
        "lead-handoff",
    ]
    assert bots["atendimento"] == [
        "customer_outreach",
        "verified-support",
        "product-request-handoff",
    ]
    # Gênesis 2.0: o SDR ganhou skills próprias (antes seguia só o
    # playbook customer_outreach do caca_clientes).
    assert bots["sdr"] == [
        "lead-qualification",
        "crm-governance",
        "outreach-review",
        "proposal-draft",
    ]
    assert bots["automacao"] == [
        "software-engineering",
        "frontend-design",
        "safe-deploy",
        "workflow-engineering",
        "worker-provisioning",
        "integration-security",
        "mobile-lab",
        "incident-response",
    ]
    # Gênesis 2.0: a Central ganhou skills próprias (antes seguia só o
    # playbook customer_outreach como referência).
    assert bots["central"] == [
        "inbox-router",
        "channel-approval",
        "human-escalation",
        "knowledge-grounding",
    ]


def test_api_lista_skills_dos_bots():
    with TestClient(app) as cliente:
        resposta = cliente.get("/bots")
    assert resposta.status_code == 200
    bots = {b["nome"]: b for b in resposta.json()}
    assert bots["caca_clientes"]["skills"] == [
        "customer_outreach",
        "ethical-prospecting",
        "ugc-brand-research",
        "lead-handoff",
    ]
    assert bots["afiliados"]["skills"][0] == "tiktok-shop-afiliado"
    assert bots["automacao"]["skills"] == [
        "software-engineering",
        "frontend-design",
        "safe-deploy",
        "workflow-engineering",
        "worker-provisioning",
        "integration-security",
        "mobile-lab",
        "incident-response",
    ]


def test_registro_tem_10_classes():
    assert len(registry.CLASSES_DISPONIVEIS) == 10
    assert "caca_clientes" in registry.CLASSES_DISPONIVEIS
    assert "sdr" in registry.CLASSES_DISPONIVEIS
    assert "central" in registry.CLASSES_DISPONIVEIS


# ---------------------------------------------------------- bot caca_clientes

def test_caca_clientes_prepara_abordagem():
    bot = CacaClientesBot()
    resultado = bot.executar(
        {"acao": "preparar_abordagem", "marca": "Marca Exemplo", "nicho": "beleza",
         "produto": "sérum facial"}
    )
    assert resultado["ok"] is True
    detalhes = resultado["detalhes"]
    assert detalhes["marca"] == "Marca Exemplo"
    assert "sérum facial" in detalhes["rascunho"]
    assert detalhes["enviado"] is False
    assert detalhes["requer_aprovacao_humana"] is True
    assert len(detalhes["checklist_antes_de_enviar"]) == 3


def test_caca_clientes_abordagem_curta():
    bot = CacaClientesBot()
    resultado = bot.executar(
        {"acao": "preparar_abordagem", "marca": "Marca Exemplo", "nicho": "suplementos", "tom": "curto"}
    )
    assert resultado["ok"] is True
    assert "mídia kit" in resultado["detalhes"]["rascunho"]


def test_caca_clientes_exige_marca_e_nicho():
    bot = CacaClientesBot()
    try:
        bot.executar({"acao": "preparar_abordagem", "nicho": "beleza"})
    except ValueError as erro:
        assert "marca" in str(erro)
    else:
        raise AssertionError("Devia levantar ValueError sem 'marca'")


def test_caca_clientes_lista_segmentos():
    bot = CacaClientesBot()
    resultado = bot.executar({"acao": "listar_segmentos"})
    assert resultado["ok"] is True
    assert len(resultado["detalhes"]["segmentos"]) == 5
    nichos = {s["nicho"] for s in resultado["detalhes"]["segmentos"]}
    assert nichos == {"suplementos", "beleza", "casa", "eletronicos", "moda"}


def test_caca_clientes_midia_kit_sem_numeros_inventados():
    bot = CacaClientesBot()
    resultado = bot.executar({"acao": "midia_kit"})
    assert resultado["ok"] is True
    estrutura = resultado["detalhes"]["estrutura"]
    assert "preencher" in estrutura["quem_sou"].lower()
    assert "preencher" in estrutura["videos_de_exemplo"].lower()


def test_caca_clientes_resumo():
    bot = CacaClientesBot()
    resultado = bot.executar({"acao": "resumo"})
    assert resultado["ok"] is True
    assert resultado["detalhes"]["envia_sozinho"] is False
    assert resultado["detalhes"]["skills"] == ["customer_outreach"]


def test_caca_clientes_acao_desconhecida():
    bot = CacaClientesBot()
    resultado = bot.executar({"acao": "teletransportar"})
    assert resultado["ok"] is False
