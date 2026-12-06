"""Testes da aprovação humana (Gerente v2): pausa, aprovar, rejeitar.

A pesquisa real é substituída por um retorno fixo (monkeypatch), para
o teste não depender da rede.
"""

import time

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def cliente():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _pesquisa_fixa(monkeypatch):
    import app.bots.pesquisa as pesquisa

    monkeypatch.setattr(
        pesquisa, "buscar_duckduckgo",
        lambda termo, limite=5: [{"titulo": "Oferta de relógio", "url": "https://exemplo.com/oferta", "trecho": "Relógio em oferta."}],
    )
    monkeypatch.setattr(pesquisa, "buscar_wikipedia", lambda termo, limite=5: [])


def _criar_campanha(cliente):
    resposta = cliente.post(
        "/tasks",
        json={
            "titulo": "Preparar campanha de ofertas da semana",
            "capacidade": "campanhas",
            "descricao": "Campanha com os relógios em oferta",
            "entrada": {"produto": "relógio"},
        },
    )
    assert resposta.status_code == 201
    return resposta.json()["id"]


def _esperar_estado(cliente, tarefa_id, estados, timeout=15):
    for _ in range(int(timeout / 0.2)):
        detalhe = cliente.get(f"/tasks/{tarefa_id}").json()
        if detalhe["estado"] in estados:
            return detalhe
        time.sleep(0.2)
    return cliente.get(f"/tasks/{tarefa_id}").json()


def test_campanha_pausa_para_aprovacao_e_retoma(cliente):
    tarefa_id = _criar_campanha(cliente)
    detalhe = _esperar_estado(cliente, tarefa_id, {"aguardando_aprovacao", "concluída", "falhou"})
    assert detalhe["estado"] == "aguardando_aprovacao", detalhe
    assert len(detalhe["subtarefas"]) == 4
    estados = {s["ordem"]: s["estado"] for s in detalhe["subtarefas"]}
    assert estados[1] == "concluída"
    assert estados[2] == "concluída"
    assert estados[3] == "aguardando_aprovacao"
    assert estados[4] == "pendente"
    assert len(detalhe["decisoes"]) >= 1

    aprovacoes = cliente.get("/aprovacoes").json()
    pendentes = [a for a in aprovacoes if a["estado"] == "pendente"]
    assert len(pendentes) == 1
    assert pendentes[0]["tarefa_id"] == tarefa_id

    resposta = cliente.post(f"/tasks/{tarefa_id}/aprovar", json={"decidido_por": "teste"})
    assert resposta.status_code == 200
    assert resposta.json()["estado"] in ("concluída", "em_execução")

    detalhe = _esperar_estado(cliente, tarefa_id, {"concluída", "falhou"})
    assert detalhe["estado"] == "concluída", detalhe
    assert {s["ordem"]: s["estado"] for s in detalhe["subtarefas"]} == {
        1: "concluída", 2: "concluída", 3: "concluída", 4: "concluída",
    }
    aprovacoes = cliente.get("/aprovacoes").json()
    assert all(a["estado"] == "aprovada" for a in aprovacoes if a["tarefa_id"] == tarefa_id)


def test_rejeitar_cancela_a_tarefa(cliente):
    tarefa_id = _criar_campanha(cliente)
    detalhe = _esperar_estado(cliente, tarefa_id, {"aguardando_aprovacao", "concluída", "falhou"})
    assert detalhe["estado"] == "aguardando_aprovacao"

    resposta = cliente.post(f"/tasks/{tarefa_id}/rejeitar", json={"motivo": "texto ruim"})
    assert resposta.status_code == 200
    assert resposta.json()["estado"] == "cancelada"

    aprovacoes = cliente.get("/aprovacoes").json()
    rejeitadas = [a for a in aprovacoes if a["tarefa_id"] == tarefa_id]
    assert rejeitadas and all(a["estado"] == "rejeitada" for a in rejeitadas)


def test_aprovar_sem_pendencia_falha(cliente):
    resposta = cliente.post("/tasks/99999/aprovar", json={})
    assert resposta.status_code == 404
    resposta = cliente.post(
        "/tasks",
        json={"titulo": "Responder cliente", "capacidade": "atendimento",
              "entrada": {"mensagem": "Qual o prazo de entrega?"}},
    )
    tarefa_id = resposta.json()["id"]
    _esperar_estado(cliente, tarefa_id, {"concluída", "falhou"})
    resposta = cliente.post(f"/tasks/{tarefa_id}/aprovar", json={})
    assert resposta.status_code == 400


def test_tarefa_simples_conclui_e_registra_aprovacao(cliente):
    resposta = cliente.post(
        "/tasks",
        json={"titulo": "Preparar post", "capacidade": "redes_sociais",
              "entrada": {"tema": "Oferta de relógio", "plataforma": "instagram"}},
    )
    tarefa_id = resposta.json()["id"]
    detalhe = _esperar_estado(cliente, tarefa_id, {"concluída", "falhou"})
    assert detalhe["estado"] == "concluída"
    assert detalhe["resultado"]["detalhes"]["publicado"] is False
    aprovacoes = [a for a in cliente.get("/aprovacoes").json() if a["tarefa_id"] == tarefa_id]
    assert len(aprovacoes) == 1
    assert aprovacoes[0]["estado"] == "pendente"
