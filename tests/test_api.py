"""Testes da API REST e do dashboard (via TestClient, sem rede externa)."""

import time

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def cliente():
    with TestClient(app) as test_client:
        yield test_client


def test_saude(cliente):
    resposta = cliente.get("/api/saude")
    assert resposta.status_code == 200
    assert resposta.json()["status"] == "ok"


def test_dashboard_abre_e_mostra_o_painel(cliente):
    resposta = cliente.get("/")
    assert resposta.status_code == 200
    assert "Bot Agency" in resposta.text
    assert "Fila de tarefas" in resposta.text


def test_lista_os_10_bots_iniciais(cliente):
    resposta = cliente.get("/bots")
    assert resposta.status_code == 200
    nomes = {bot["nome"] for bot in resposta.json()}
    assert nomes == {"atendimento", "redes_sociais", "marketplace", "afiliados", "pesquisa", "dados", "automacao", "caca_clientes", "sdr", "central"}
    assert all(bot["ativo"] for bot in resposta.json())
    papeis = {bot["nome"]: bot["papel"] for bot in resposta.json()}
    assert papeis["atendimento"] == "Suporte e triagem"
    assert papeis["marketplace"] == "Catálogo e pedidos"
    assert papeis["central"] == "Central de Atendimento"
    assert all(bot["prioridade"] >= 1 for bot in resposta.json())


def test_criar_tarefa_e_acompanhar_ate_concluir(cliente):
    resposta = cliente.post(
        "/tasks",
        json={
            "titulo": "Responder cliente",
            "capacidade": "atendimento",
            "entrada": {"mensagem": "Qual o prazo de entrega?"},
        },
    )
    assert resposta.status_code == 201
    tarefa_id = resposta.json()["id"]

    # O processamento roda em background: espera até concluir (máx. 5 s)
    for _ in range(25):
        detalhe = cliente.get(f"/tasks/{tarefa_id}").json()
        if detalhe["estado"] == "concluída":
            break
        time.sleep(0.2)
    assert detalhe["estado"] == "concluída"
    assert detalhe["bot_id"] == "atendimento"
    assert detalhe["resultado"]["ok"] is True


def test_criar_tarefa_de_redes_sociais_nao_publica(cliente):
    resposta = cliente.post(
        "/tasks",
        json={
            "titulo": "Preparar post",
            "capacidade": "redes_sociais",
            "entrada": {"tema": "Oferta de relógio", "plataforma": "instagram"},
        },
    )
    assert resposta.status_code == 201
    tarefa_id = resposta.json()["id"]
    for _ in range(25):
        detalhe = cliente.get(f"/tasks/{tarefa_id}").json()
        if detalhe["estado"] == "concluída":
            break
        time.sleep(0.2)
    assert detalhe["resultado"]["detalhes"]["publicado"] is False
    assert detalhe["resultado"]["detalhes"]["requer_aprovacao_humana"] is True


def test_adicionar_e_remover_bot(cliente):
    # "dados" já existe: remover e cadastrar de novo
    resposta = cliente.delete("/bots/dados")
    assert resposta.status_code == 200
    assert "dados" not in {b["nome"] for b in cliente.get("/bots").json()}

    resposta = cliente.post(
        "/bots",
        json={"nome": "dados", "descricao": "Resume CSV e JSON.", "capacidades": ["dados", "csv", "json"]},
    )
    assert resposta.status_code == 201
    assert resposta.json()["nome"] == "dados"


def test_cadastrar_bot_de_classe_desconhecida_falha(cliente):
    resposta = cliente.post(
        "/bots", json={"nome": "cozinheiro", "descricao": "Faz café.", "capacidades": ["cozinha"]}
    )
    assert resposta.status_code == 400


def test_desativar_bot_e_reativar(cliente):
    resposta = cliente.post("/bots/pesquisa/desativar")
    assert resposta.status_code == 200
    assert resposta.json()["ativo"] is False
    resposta = cliente.post("/bots/pesquisa/ativar")
    assert resposta.json()["ativo"] is True


def test_logs_aparecem_apos_tarefa(cliente):
    cliente.post(
        "/tasks",
        json={"titulo": "T", "capacidade": "faq", "entrada": {"mensagem": "Oi"}},
    )
    time.sleep(0.5)
    resposta = cliente.get("/logs")
    assert resposta.status_code == 200
    assert len(resposta.json()) >= 1


def test_detalhe_do_bot_traz_resultados_e_historico(cliente):
    resposta = cliente.post(
        "/tasks",
        json={"titulo": "Responder cliente", "capacidade": "atendimento",
              "entrada": {"mensagem": "Qual o prazo de entrega?"}},
    )
    assert resposta.status_code == 201
    time.sleep(0.5)
    detalhe = cliente.get("/bots/atendimento")
    assert detalhe.status_code == 200
    corpo = detalhe.json()
    assert corpo["papel"] == "Suporte e triagem"
    assert corpo["resultados"]["total_execucoes"] >= 1
    assert corpo["resultados"]["concluidas"] >= 1
    assert len(corpo["historico"]) >= 1
    assert corpo["historico"][0]["titulo"] == "Responder cliente"


def test_tarefa_inexistente_da_404(cliente):
    assert cliente.get("/tasks/99999").status_code == 404


def test_pedidos_do_marketplace_via_api(cliente):
    resposta = cliente.post(
        "/tasks",
        json={"titulo": "Criar pedido", "capacidade": "marketplace",
              "entrada": {"acao": "criar_pedido", "produto_id": "EX-001", "quantidade": 2}},
    )
    assert resposta.status_code == 201
    tarefa_id = resposta.json()["id"]
    for _ in range(25):
        detalhe = cliente.get(f"/tasks/{tarefa_id}").json()
        if detalhe["estado"] == "concluída":
            break
        time.sleep(0.2)
    assert detalhe["estado"] == "concluída"
    pedidos = cliente.get("/pedidos").json()
    assert len(pedidos) >= 1
    assert pedidos[0]["produto"] == "Relógio Analógico Clássico"
    assert pedidos[0]["quantidade"] == 2
