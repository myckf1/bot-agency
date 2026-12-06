"""Testes da API REST do SDR (via TestClient, sem rede externa)."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def cliente():
    with TestClient(app) as test_client:
        yield test_client


def _lead_valido(**extras):
    dados = {
        "nome": "Maria Silva",
        "empresa": "Suplementos Boa Forma",
        "setor": "suplementos",
        "regiao": "Recife-PE",
        "porte": "pequena",
        "dor": "Precisamos vender mais e com urgência.",
        "email": "maria@boaforma.com.br",
        "telefone": "(81) 99999-0000",
        "cargo": "Gerente de marketing",
        "origem_dados": "indicacao",
        "consentimento": True,
    }
    dados.update(extras)
    return dados


def _criar_lead(cliente, **extras):
    resposta = cliente.post("/sdr/leads", json=_lead_valido(**extras))
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


# ---------------------------------------------------------- ICP e leads

def test_criar_e_listar_icp(cliente):
    resposta = cliente.post("/sdr/icps", json={
        "nome": "Suplementos PE", "setor": "suplementos",
        "regiao": "Recife-PE", "porte": "pequena",
        "dor": "Vender mais", "solucao": "Vídeos UGC"})
    assert resposta.status_code == 201
    assert resposta.json()["nome"] == "Suplementos PE"
    assert cliente.get("/sdr/icps").json()[0]["criterios"]["solucao"] == "Vídeos UGC"


def test_criar_lead_sem_consentimento_recusado(cliente):
    resposta = cliente.post("/sdr/leads", json=_lead_valido(consentimento=False))
    assert resposta.status_code == 400
    assert "consentimento" in resposta.json()["detail"]


def test_criar_lead_sem_origem_recusado(cliente):
    dados = _lead_valido()
    del dados["origem_dados"]
    resposta = cliente.post("/sdr/leads", json=dados)
    assert resposta.status_code == 422


def test_fluxo_lead_pontuar_e_detalhe_com_historico(cliente):
    icp = cliente.post("/sdr/icps", json={
        "nome": "ICP", "setor": "suplementos",
        "regiao": "Recife-PE", "porte": "pequena"}).json()
    lead = _criar_lead(cliente)
    resposta = cliente.post(f"/sdr/leads/{lead['id']}/pontuar",
                            json={"icp_id": icp["id"]})
    assert resposta.status_code == 200
    assert resposta.json()["pontuacao"] == 100
    assert resposta.json()["faixa"] == "quente"
    detalhe = cliente.get(f"/sdr/leads/{lead['id']}").json()
    assert detalhe["pontuacao"] == 100
    assert any(e["tipo"] == "pontuacao" for e in detalhe["historico"])


def test_pontuar_lead_inexistente_404(cliente):
    assert cliente.post("/sdr/leads/999/pontuar", json={}).status_code == 404


def test_importar_csv_via_api(cliente):
    resposta = cliente.post("/sdr/leads/importar", json={
        "origem": "csv",
        "linhas": [
            {"nome": "Ana", "empresa": "Empresa A", "email": "ana@empresa-a.com.br",
             "origem_dados": "feira", "consentimento": "sim"},
            {"nome": "Beto", "empresa": "Empresa B",
             "origem_dados": "feira", "consentimento": "não"},
        ]})
    assert resposta.status_code == 201
    corpo = resposta.json()
    assert len(corpo["criados"]) == 1
    assert len(corpo["rejeitados"]) == 1
    assert corpo["criados"][0]["empresa"] == "Empresa A"


def test_validar_email_do_lead(cliente):
    lead = _criar_lead(cliente)
    resposta = cliente.get(f"/sdr/leads/{lead['id']}/validar-email")
    assert resposta.status_code == 200
    assert resposta.json()["status"] == "nao_verificado"
    assert resposta.json()["formato_ok"] is True


# ---------------------------------------------------------- copy + aprovação + envio

def _gerar_copy(cliente, lead_id, tipo="email", variacao=0):
    resposta = cliente.post("/sdr/copy/gerar", json={
        "lead_id": lead_id, "tipo": tipo, "variacao": variacao})
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def test_copy_gera_rascunho_e_aprovacao_pendente(cliente):
    lead = _criar_lead(cliente)
    mensagem = _gerar_copy(cliente, lead["id"])
    assert mensagem["estado"] == "rascunho"
    assert "Maria Silva" in mensagem["corpo"]
    aprovacoes = cliente.get("/sdr/aprovacoes?estado=em_revisao").json()
    assert len(aprovacoes) == 1
    assert aprovacoes[0]["mensagem_id"] == mensagem["id"]
    assert aprovacoes[0]["mensagem"]["corpo"] == mensagem["corpo"]


def test_copy_para_lead_bloqueado_recusado(cliente):
    lead = _criar_lead(cliente)
    cliente.post("/sdr/bloqueios", json={
        "valor": "maria@boaforma.com.br", "tipo": "email",
        "motivo": "pediu para não receber"})
    resposta = cliente.post("/sdr/copy/gerar", json={"lead_id": lead["id"]})
    assert resposta.status_code == 400
    assert "bloqueio" in resposta.json()["detail"]


def test_aprovar_e_enviar_sem_credencial_recusado(cliente):
    lead = _criar_lead(cliente)
    mensagem = _gerar_copy(cliente, lead["id"])
    aprovacao = cliente.get("/sdr/aprovacoes").json()[0]
    resposta = cliente.post(
        f"/sdr/aprovacoes/{aprovacao['id']}/aprovar",
        json={"revisado_por": "Myck"})
    assert resposta.status_code == 200
    assert resposta.json()["estado"] == "aprovado"
    assert resposta.json()["revisado_por"] == "Myck"
    resposta = cliente.post(f"/sdr/mensagens/{mensagem['id']}/enviar")
    assert resposta.status_code == 200
    assert resposta.json()["ok"] is False
    assert resposta.json()["motivo"] == "sem_credencial"


def test_enviar_sem_aprovacao_recusado(cliente):
    lead = _criar_lead(cliente)
    mensagem = _gerar_copy(cliente, lead["id"])
    resposta = cliente.post(f"/sdr/mensagens/{mensagem['id']}/enviar")
    assert resposta.json()["ok"] is False
    assert resposta.json()["motivo"] == "sem_aprovacao"


def test_editar_aprovacao_muda_o_texto(cliente):
    lead = _criar_lead(cliente)
    mensagem = _gerar_copy(cliente, lead["id"])
    aprovacao = cliente.get("/sdr/aprovacoes").json()[0]
    resposta = cliente.post(
        f"/sdr/aprovacoes/{aprovacao['id']}/editar",
        json={"corpo": "Texto revisado pelo Myck.", "comentario": "Troquei o tom."})
    assert resposta.status_code == 200
    assert resposta.json()["estado"] == "editado"
    detalhe = cliente.get(f"/sdr/mensagens/{mensagem['id']}").json()
    assert detalhe["corpo"] == "Texto revisado pelo Myck."
    assert detalhe["estado"] == "aprovada"


def test_descartar_e_reagendar(cliente):
    lead = _criar_lead(cliente)
    _gerar_copy(cliente, lead["id"])
    _gerar_copy(cliente, lead["id"], variacao=1)
    aprovacoes = cliente.get("/sdr/aprovacoes").json()
    resposta = cliente.post(
        f"/sdr/aprovacoes/{aprovacoes[0]['id']}/descartar", json={})
    assert resposta.json()["estado"] == "descartado"
    resposta = cliente.post(
        f"/sdr/aprovacoes/{aprovacoes[1]['id']}/reagendar",
        json={"reagendar_para": "2026-12-10"})
    assert resposta.json()["estado"] == "reagendado"
    assert resposta.json()["reagendar_para"] == "2026-12-10"
    # Aprovação já decidida não aceita segunda decisão.
    resposta = cliente.post(
        f"/sdr/aprovacoes/{aprovacoes[0]['id']}/aprovar", json={})
    assert resposta.status_code == 400


def test_reagendar_sem_data_recusado(cliente):
    lead = _criar_lead(cliente)
    _gerar_copy(cliente, lead["id"])
    aprovacao = cliente.get("/sdr/aprovacoes").json()[0]
    resposta = cliente.post(
        f"/sdr/aprovacoes/{aprovacao['id']}/reagendar", json={})
    assert resposta.status_code == 400


# ---------------------------------------------------------- campanhas e CRM

def test_campanha_com_icp_e_limite(cliente):
    icp = cliente.post("/sdr/icps", json={"nome": "ICP"}).json()
    resposta = cliente.post("/sdr/campanhas", json={
        "nome": "Suplementos Dezembro", "icp_id": icp["id"],
        "passos": [{"tipo": "email", "dia": 0}, {"tipo": "follow_up", "dia": 3}],
        "limite_diario": 10})
    assert resposta.status_code == 201
    assert resposta.json()["passos"][1]["dia"] == 3
    detalhe = cliente.get(f"/sdr/campanhas/{resposta.json()['id']}").json()
    assert detalhe["envios_hoje"] == 0


def test_campanha_com_icp_inexistente_404(cliente):
    resposta = cliente.post("/sdr/campanhas", json={"nome": "X", "icp_id": 999})
    assert resposta.status_code == 404


def test_mudar_estagio_pela_api_e_transicao_invalida(cliente):
    lead = _criar_lead(cliente)
    resposta = cliente.patch(f"/sdr/leads/{lead['id']}", json={"estagio": "proposta"})
    assert resposta.status_code == 400
    assert "Transição inválida" in resposta.json()["detail"]
    resposta = cliente.patch(f"/sdr/leads/{lead['id']}", json={"estagio": "contatado"})
    assert resposta.status_code == 200
    assert resposta.json()["estagio"] == "contatado"


def test_exportar_csv(cliente):
    _criar_lead(cliente)
    resposta = cliente.get("/sdr/leads/export.csv")
    assert resposta.status_code == 200
    assert "text/csv" in resposta.headers["content-type"]
    assert "Maria Silva" in resposta.text
    assert resposta.text.startswith("id,nome,empresa")


def test_metricas(cliente):
    _criar_lead(cliente)
    lead2 = _criar_lead(cliente, nome="João", empresa="Empresa B",
                        email="joao@empresa-b.com.br")
    cliente.patch(f"/sdr/leads/{lead2['id']}", json={"estagio": "contatado"})
    cliente.patch(f"/sdr/leads/{lead2['id']}", json={"estagio": "qualificado"})
    _gerar_copy(cliente, lead2["id"])
    metricas = cliente.get("/sdr/metricas").json()
    assert metricas["funil"]["total_leads"] == 2
    assert metricas["funil"]["por_estagio"]["qualificado"] == 1
    assert metricas["funil"]["taxa_qualificacao"] == 0.5
    assert metricas["total_mensagens"] == 1
    assert metricas["aprovacoes_por_estado"]["em_revisao"] == 1


def test_bot_sdr_rota_e_executa(cliente):
    resposta = cliente.post("/tasks", json={
        "titulo": "Pontuar lead novo",
        "capacidade": "qualificacao",
        "entrada": {"acao": "resumo"}})
    assert resposta.status_code == 201
    tarefa_id = resposta.json()["id"]
    import time
    for _ in range(25):
        detalhe = cliente.get(f"/tasks/{tarefa_id}").json()
        if detalhe["estado"] == "concluída":
            break
        time.sleep(0.2)
    assert detalhe["estado"] == "concluída"
    assert detalhe["bot_id"] == "sdr"
