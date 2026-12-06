"""Testes da API REST da Central (via TestClient, sem rede externa)."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def cliente():
    with TestClient(app) as test_client:
        yield test_client


def _webhook(cliente, canal="whatsapp", identificador="+5581999990000",
             texto="Qual o horário de atendimento?"):
    resposta = cliente.post(f"/central/webhook/{canal}",
                            json={"identificador": identificador, "texto": texto})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _horario_livre(cliente):
    resposta = cliente.put("/central/config", json={
        "horario_inicio": "00:00", "horario_fim": "23:59"})
    assert resposta.status_code == 200, resposta.text


# ---------------------------------------------------------- webhook e inbox

def test_webhook_cria_conversa_e_responde(cliente):
    _horario_livre(cliente)
    resultado = _webhook(cliente)
    assert resultado["decisao"]["acao"] == "resposta_ia"
    conversa_id = resultado["conversa"]["id"]
    detalhe = cliente.get(f"/central/conversas/{conversa_id}").json()
    assert len(detalhe["historico"]) == 2  # entrada + resposta simulada
    assert detalhe["historico"][1]["origem"] == "base_conhecimento"
    assert detalhe["contato"]["identificador"] == "+5581999990000"


def test_webhook_canal_invalido(cliente):
    resposta = cliente.post("/central/webhook/oráculo",
                            json={"identificador": "x", "texto": "oi"})
    assert resposta.status_code == 400


def test_listar_conversas_com_filtros(cliente):
    _horario_livre(cliente)
    _webhook(cliente, texto="Qual o horário de atendimento?")
    _webhook(cliente, identificador="+5581888881111",
             texto="Quero comprar um relógio")
    abertas = cliente.get("/central/conversas?status=aberta").json()
    assert len(abertas) == 1
    aguardando = cliente.get("/central/conversas?status=aguardando_humano").json()
    assert len(aguardando) == 1
    assert aguardando[0]["fila"] == "vendas"


def test_transferir_e_resolver(cliente):
    _horario_livre(cliente)
    resultado = _webhook(cliente)
    conversa_id = resultado["conversa"]["id"]
    resposta = cliente.post(
        f"/central/conversas/{conversa_id}/transferir",
        json={"motivo": "cliente pediu humano", "fila": "suporte"})
    assert resposta.status_code == 200
    assert resposta.json()["fila"] == "suporte"
    resposta = cliente.post(f"/central/conversas/{conversa_id}/resolver?por=humano")
    assert resposta.status_code == 200
    assert resposta.json()["status"] == "resolvida"


def test_responder_direto_recusa_sensivel(cliente):
    _horario_livre(cliente)
    resultado = _webhook(cliente)
    conversa_id = resultado["conversa"]["id"]
    resposta = cliente.post(f"/central/conversas/{conversa_id}/responder",
                            json={"texto": "Oferta: 50% de desconto hoje!"})
    assert resposta.status_code == 400
    assert "sensível" in resposta.json()["detail"]


# ---------------------------------------------------------- canais

def test_criar_canal_tipo_invalido(cliente):
    resposta = cliente.post("/central/canais",
                            json={"nome": "Teste", "tipo": "sinal_de_fumaca"})
    assert resposta.status_code == 400


def test_criar_e_listar_canal(cliente):
    resposta = cliente.post("/central/canais",
                            json={"nome": "WhatsApp Loja", "tipo": "whatsapp"})
    assert resposta.status_code == 201
    assert resposta.json()["adaptador"] == "mock"
    assert len(cliente.get("/central/canais").json()) == 1


# ---------------------------------------------------------- fluxos

def test_fluxo_crud_visualizar_e_testar(cliente):
    blocos = [
        {"id": "b1", "tipo": "mensagem", "texto": "Oi!", "proximo": "b2"},
        {"id": "b2", "tipo": "pergunta", "texto": "Qual seu nome?",
         "variavel": "nome", "proximo": "b3"},
        {"id": "b3", "tipo": "encerrar"},
    ]
    resposta = cliente.post("/central/fluxos", json={
        "nome": "Teste", "descricao": "Fluxo de teste.", "blocos": blocos})
    assert resposta.status_code == 201, resposta.text
    fluxo_id = resposta.json()["id"]
    visual = cliente.get(f"/central/fluxos/{fluxo_id}/visualizar").json()
    assert len(visual["nos"]) == 3
    assert {"de": "b1", "para": "b2", "rotulo": ""} in visual["arestas"]
    simulacao = cliente.post(f"/central/fluxos/{fluxo_id}/testar",
                             json={"respostas": ["Ana"]}).json()
    assert simulacao["ok"] is True
    assert simulacao["enviadas"] == ["Oi!", "Qual seu nome?"]
    assert simulacao["variaveis"]["nome"] == "Ana"
    resposta = cliente.patch(f"/central/fluxos/{fluxo_id}",
                             json={"descricao": "Atualizado."})
    assert resposta.json()["descricao"] == "Atualizado."
    assert cliente.delete(f"/central/fluxos/{fluxo_id}").status_code == 200
    assert cliente.get(f"/central/fluxos/{fluxo_id}").status_code == 404


def test_fluxo_invalido_recusado(cliente):
    resposta = cliente.post("/central/fluxos", json={
        "nome": "Ruim", "blocos": [
            {"id": "b1", "tipo": "mensagem", "texto": "Oi", "proximo": "b99"}]})
    assert resposta.status_code == 400


def test_iniciar_fluxo_na_conversa(cliente):
    _horario_livre(cliente)
    resultado = _webhook(cliente, texto="Oi")
    conversa_id = resultado["conversa"]["id"]
    fluxos = cliente.get("/central/fluxos").json()
    fluxo_exemplo = next(f for f in fluxos if f["nome"] == "Boas-vindas e triagem")
    resposta = cliente.post(
        f"/central/conversas/{conversa_id}/iniciar-fluxo?fluxo_id={fluxo_exemplo['id']}")
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["passo"]["aguardando_resposta"] is True


# ---------------------------------------------------------- base de conhecimento

def test_base_crud_e_busca(cliente):
    resposta = cliente.post("/central/base", json={
        "titulo": "Prazo de entrega",
        "conteudo": "O prazo de entrega é de 3 a 7 dias úteis.",
        "fonte": "Guia da loja"})
    assert resposta.status_code == 201
    doc_id = resposta.json()["id"]
    busca = cliente.post("/central/base/buscar",
                         json={"pergunta": "Qual o prazo de entrega?"}).json()
    assert busca["resultados"]
    assert busca["resultados"][0]["id"] == doc_id
    assert cliente.delete(f"/central/base/{doc_id}").status_code == 200


# ---------------------------------------------------------- aprovações

def test_rascunho_aprovacao_envio(cliente, monkeypatch):
    _horario_livre(cliente)
    resultado = _webhook(cliente)
    conversa_id = resultado["conversa"]["id"]
    rascunho = cliente.post(f"/central/conversas/{conversa_id}/rascunhos",
                            json={"texto": "Oferta relâmpago: 50% de desconto!"}).json()
    assert rascunho["estado"] == "pendente"
    aprovacao_id = rascunho["id"]
    # Sem credencial, mesmo aprovada, o envio é recusado.
    cliente.post(f"/central/aprovacoes/{aprovacao_id}/aprovar", json={})
    envio = cliente.post(f"/central/aprovacoes/{aprovacao_id}/enviar")
    assert envio.status_code == 200
    assert envio.json()["ok"] is False
    assert envio.json()["motivo"] == "sem_credencial"
    # Com credencial, o envio é simulado.
    monkeypatch.setenv("WHATSAPP_TOKEN", "token-de-teste")
    envio2 = cliente.post(f"/central/aprovacoes/{aprovacao_id}/enviar")
    assert envio2.json()["ok"] is True
    assert envio2.json()["simulado"] is True


def test_rejeitar_aprovacao(cliente):
    _horario_livre(cliente)
    resultado = _webhook(cliente)
    rascunho = cliente.post(
        f"/central/conversas/{resultado['conversa']['id']}/rascunhos",
        json={"texto": "Oferta relâmpago: 50% de desconto!"}).json()
    resposta = cliente.post(
        f"/central/aprovacoes/{rascunho['id']}/rejeitar", json={})
    assert resposta.json()["estado"] == "rejeitada"
    # Aprovação decidida não pode ser enviada.
    envio = cliente.post(f"/central/aprovacoes/{rascunho['id']}/enviar")
    assert envio.status_code == 400


# ---------------------------------------------------------- LGPD

def test_opt_out_bloqueia_novas_respostas(cliente):
    _horario_livre(cliente)
    resultado = _webhook(cliente)
    contato_id = resultado["contato"]["id"]
    conversa_id = resultado["conversa"]["id"]
    resposta = cliente.post(f"/central/contatos/{contato_id}/opt-out")
    assert resposta.json()["opt_out"] is True
    segundo = _webhook(cliente, texto="Qual o horário de atendimento?")
    assert segundo["decisao"]["acao"] == "ignorado"
    historico = cliente.get(f"/central/conversas/{conversa_id}").json()["historico"]
    saidas = [m for m in historico if m["direcao"] == "saida"]
    assert len(saidas) == 1  # só a primeira resposta; a segunda não gerou nada


def test_excluir_contato_via_api(cliente):
    _horario_livre(cliente)
    resultado = _webhook(cliente)
    contato_id = resultado["contato"]["id"]
    resposta = cliente.post(f"/central/contatos/{contato_id}/excluir")
    assert resposta.status_code == 200
    assert resposta.json()["nome"] == ""
    detalhe = cliente.get(f"/central/contatos/{contato_id}").json()
    assert detalhe["identificador"].startswith("excluido-")


def test_bloqueios(cliente):
    resposta = cliente.post("/central/bloqueios", json={
        "canal": "telegram", "identificador": "@spam", "motivo": "spam"})
    assert resposta.status_code == 201
    assert len(cliente.get("/central/bloqueios").json()) == 1
    resposta = cliente.post("/central/bloqueios", json={
        "canal": "sinal", "identificador": "x"})
    assert resposta.status_code == 400


# ---------------------------------------------------------- CRM (lead do SDR)

def test_vincular_lead_por_email(cliente):
    lead = cliente.post("/sdr/leads", json={
        "nome": "Maria Silva", "empresa": "Suplementos Boa Forma",
        "email": "maria@boaforma.com.br", "origem_dados": "indicacao",
        "consentimento": True}).json()
    _horario_livre(cliente)
    resultado = _webhook(cliente, identificador="+5581999991111")
    contato_id = resultado["contato"]["id"]
    resposta = cliente.patch(f"/central/contatos/{contato_id}",
                             json={"email": "maria@boaforma.com.br"})
    assert resposta.json()["lead_id"] == lead["id"]
    detalhe = cliente.get(f"/central/conversas/{resultado['conversa']['id']}").json()
    assert detalhe["lead"]["id"] == lead["id"]


# ---------------------------------------------------------- config e métricas

def test_config_e_metricas(cliente):
    _horario_livre(cliente)
    _webhook(cliente)
    config = cliente.get("/central/config").json()
    assert config["horario_inicio"] == "00:00"
    assert config["memoria_max"] == "20"
    resposta = cliente.put("/central/config", json={"chave_invalida": "x"})
    assert resposta.status_code == 400
    metricas = cliente.get("/central/metricas").json()
    assert metricas["total_conversas"] == 1
    assert metricas["por_canal"]["whatsapp"] == 1
    assert metricas["resolvidas_por_ia"] == 0
