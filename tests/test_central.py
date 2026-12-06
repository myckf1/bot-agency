"""Testes da Central de Atendimento (unidade: motor, fluxos, base,
adaptadores, compliance e métricas). Sem rede externa."""

import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.central import (adaptadores, base_conhecimento, compliance,
                         fluxos, metricas, models, motor, store)
from app.bots.central import CentralBot


# ---------------------------------------------------------- utilidades

def _horario_livre():
    """Horário de atendimento cobrindo o dia todo (testes determinísticos)."""
    store.definir_config("horario_inicio", "00:00")
    store.definir_config("horario_fim", "23:59")


def _canal(tipo="whatsapp"):
    return store.criar_canal(models.CANAL_NOMES[tipo], tipo, "mock")


def _conversa_com_texto(texto, tipo="whatsapp", identificador="+5581999990000"):
    """Simula uma entrada: cria canal/contato/conversa/mensagem."""
    canal = _canal(tipo)
    adaptador = adaptadores.adaptador_para(tipo)
    recebido = adaptador.receber(canal["id"], identificador, texto)
    assert recebido["ok"]
    return recebido


def _fluxo_triagem():
    blocos = [
        {"id": "b1", "tipo": "mensagem", "texto": "Olá!", "proximo": "b2"},
        {"id": "b2", "tipo": "pergunta", "texto": "Qual seu nome?",
         "variavel": "nome", "proximo": "b3"},
        {"id": "b3", "tipo": "condicao", "variavel": "nome",
         "operador": "contem", "valor": "myck",
         "proximo": {"sim": "b4", "nao": "b5"}},
        {"id": "b4", "tipo": "transferir", "fila": "vendas",
         "motivo": "Cliente pediu atendimento humano"},
        {"id": "b5", "tipo": "encerrar"},
    ]
    return store.criar_fluxo("Triagem de teste", "Fluxo de teste.", blocos)


# ---------------------------------------------------------- canais e entrada

def test_criar_canal_e_listar():
    canal = _canal("instagram")
    assert canal["tipo"] == "instagram"
    assert canal["adaptador"] == "mock"
    assert canal["ativo"] is True
    assert len(store.listar_canais()) == 1


def test_receber_cria_contato_conversa_e_mensagem():
    recebido = _conversa_com_texto("Oi, tudo bem?")
    assert recebido["contato"]["identificador"] == "+5581999990000"
    assert recebido["conversa"]["status"] == "aberta"
    assert recebido["mensagem"]["direcao"] == "entrada"
    # Segunda mensagem do mesmo contato usa a mesma conversa.
    recebido2 = adaptadores.adaptador_para("whatsapp").receber(
        recebido["canal"]["id"], "+5581999990000", "Outra mensagem")
    assert recebido2["conversa"]["id"] == recebido["conversa"]["id"]


# ---------------------------------------------------------- motor e base

def test_motor_responde_base_com_fonte():
    _horario_livre()
    recebido = _conversa_com_texto("Qual o horário de atendimento?")
    decisao = motor.processar_entrada(recebido["conversa"]["id"],
                                      "Qual o horário de atendimento?")
    assert decisao["acao"] == "resposta_ia"
    assert decisao["fonte"]
    historico = store.listar_mensagens(recebido["conversa"]["id"])
    respostas = [m for m in historico if m["direcao"] == "saida"]
    assert len(respostas) == 1
    assert respostas[0]["origem"] == "base_conhecimento"
    assert respostas[0]["estado"] == "simulada"
    assert "Fonte:" in respostas[0]["texto"]


def test_motor_sem_base_transfere_sem_inventar():
    _horario_livre()
    recebido = _conversa_com_texto("Qual a cor do cavalo branco de Napoleão?")
    decisao = motor.processar_entrada(recebido["conversa"]["id"],
                                      "Qual a cor do cavalo branco de Napoleão?")
    assert decisao["acao"] == "transferencia"
    conversa = store.buscar_conversa(recebido["conversa"]["id"])
    assert conversa["status"] == "aguardando_humano"


def test_base_busca_sem_inventar():
    assert base_conhecimento.buscar("xyzzy plugh frobnicate") == []
    resposta = base_conhecimento.responder("xyzzy plugh frobnicate")
    assert resposta["encontrado"] is False
    assert resposta["fonte"] is None


def test_tema_sensivel_transfere_para_vendas():
    _horario_livre()
    recebido = _conversa_com_texto("Quero comprar um relógio, qual o preço?")
    decisao = motor.processar_entrada(recebido["conversa"]["id"],
                                      "Quero comprar um relógio, qual o preço?")
    assert decisao["acao"] == "transferencia"
    assert decisao["fila"] == "vendas"
    conversa = store.buscar_conversa(recebido["conversa"]["id"])
    assert conversa["status"] == "aguardando_humano"
    assert "comprar" in conversa["motivo_transferencia"]
    # A IA não respondeu nada sobre a compra: só o aviso de transferência.
    saidas = [m for m in store.listar_mensagens(conversa["id"])
              if m["direcao"] == "saida"]
    assert len(saidas) == 1
    assert "preço" not in saidas[0]["texto"].lower()
    assert "comprar" not in saidas[0]["texto"].lower()


def test_dados_pessoais_vai_para_suporte():
    _horario_livre()
    recebido = _conversa_com_texto("Preciso passar meu CPF para vocês.")
    decisao = motor.processar_entrada(recebido["conversa"]["id"],
                                      "Preciso passar meu CPF para vocês.")
    assert decisao["acao"] == "transferencia"
    assert decisao["fila"] == "suporte"


def test_fora_de_horario_responde_e_aguarda():
    _horario_livre()
    # 03h da manhã está fora de 09:00–18:00; 12h está dentro.
    store.definir_config("horario_inicio", "09:00")
    store.definir_config("horario_fim", "18:00")
    zona = ZoneInfo("America/Sao_Paulo")
    assert motor.dentro_do_horario(datetime(2026, 12, 6, 3, 0, tzinfo=zona)) is False
    assert motor.dentro_do_horario(datetime(2026, 12, 6, 12, 0, tzinfo=zona)) is True


def test_limite_respostas_automaticas_transfere():
    _horario_livre()
    store.definir_config("auto_max_por_conversa", "1")
    recebido = _conversa_com_texto("Qual o horário de atendimento?")
    primeira = motor.processar_entrada(recebido["conversa"]["id"],
                                       "Qual o horário de atendimento?")
    assert primeira["acao"] == "resposta_ia"
    segunda = motor.processar_entrada(recebido["conversa"]["id"],
                                      "Qual o horário de atendimento?")
    assert segunda["acao"] == "transferencia"
    assert "Limite" in segunda["motivo"]


# ---------------------------------------------------------- memória

def test_memoria_limitada():
    _horario_livre()
    recebido = _conversa_com_texto("Oi")
    conversa_id = recebido["conversa"]["id"]
    for numero in range(25):
        store.criar_mensagem(conversa_id, "entrada", "contato", f"mensagem {numero}")
    assert len(store.listar_mensagens(conversa_id)) == 26
    contexto = motor.contexto_memoria(conversa_id)
    assert len(contexto) == models.config_memoria_max()
    assert contexto[-1]["texto"] == "mensagem 24"
    store.definir_config("memoria_max", "5")
    assert len(motor.contexto_memoria(conversa_id)) == 5


# ---------------------------------------------------------- fluxos

def test_validar_fluxo_rejeita_invalido():
    erros = fluxos.validar_fluxo([
        {"id": "b1", "tipo": "mensagem", "texto": "Oi", "proximo": "b99"},
    ])
    assert any("b99" in erro for erro in erros)
    erros = fluxos.validar_fluxo([
        {"id": "b1", "tipo": "teletransporte", "texto": "Oi"},
    ])
    assert any("desconhecido" in erro for erro in erros)
    erros = fluxos.validar_fluxo([
        {"id": "b1", "tipo": "pergunta", "texto": "Oi?"},
    ])
    assert any("variavel" in erro for erro in erros)
    assert fluxos.validar_fluxo(_fluxo_triagem()["blocos"]) == []


def test_fluxo_execucao_pergunta_condicao_transferencia():
    _horario_livre()
    fluxo = _fluxo_triagem()
    recebido = _conversa_com_texto("Oi")
    conversa_id = recebido["conversa"]["id"]
    enviadas = []
    assert fluxos.iniciar_fluxo(conversa_id, fluxo["id"])["ok"] is True
    conversa = store.buscar_conversa(conversa_id)
    passo1 = fluxos.executar_passo(
        conversa, "Oi",
        enviar=lambda cid, txt, origem: enviadas.append(txt))
    assert passo1["aguardando_resposta"] is True
    assert enviadas == ["Olá!", "Qual seu nome?"]
    conversa = store.buscar_conversa(conversa_id)
    passo2 = fluxos.executar_passo(
        conversa, "Myck",
        enviar=lambda cid, txt, origem: enviadas.append(txt))
    assert passo2.get("transferido") is True
    conversa = store.buscar_conversa(conversa_id)
    assert conversa["status"] == "aguardando_humano"
    assert conversa["fila"] == "vendas"
    assert conversa["variaveis"]["nome"] == "Myck"
    assert conversa["fluxo_id"] is None


def test_fluxo_execucao_ramo_nao_encerra():
    _horario_livre()
    fluxo = _fluxo_triagem()
    recebido = _conversa_com_texto("Oi")
    conversa_id = recebido["conversa"]["id"]
    fluxos.iniciar_fluxo(conversa_id, fluxo["id"])
    fluxos.executar_passo(store.buscar_conversa(conversa_id), "Oi",
                          enviar=lambda cid, txt, origem: None)
    passo2 = fluxos.executar_passo(store.buscar_conversa(conversa_id), "Ana",
                                   enviar=lambda cid, txt, origem: None)
    assert passo2.get("transferido") is None
    conversa = store.buscar_conversa(conversa_id)
    assert conversa["status"] == "aberta"
    assert conversa["fluxo_id"] is None


def test_fluxo_simulacao_seca():
    fluxo = _fluxo_triagem()
    simulacao = fluxos.simular_fluxo(fluxo["blocos"], ["Myck"])
    assert simulacao["ok"] is True
    assert simulacao["transferido"] is True
    assert simulacao["enviadas"] == ["Olá!", "Qual seu nome?"]
    assert simulacao["variaveis"]["nome"] == "Myck"
    simulacao2 = fluxos.simular_fluxo(fluxo["blocos"], ["Ana"])
    assert simulacao2.get("encerrado") is True


def test_fluxo_exemplo_semeado_existe():
    fluxos_lista = store.listar_fluxos()
    nomes = [f["nome"] for f in fluxos_lista]
    assert "Boas-vindas e triagem" in nomes
    base = store.listar_documentos()
    assert len(base) >= 2


# ---------------------------------------------------------- adaptadores

def test_adaptador_sem_credencial_recusa():
    _horario_livre()
    recebido = _conversa_com_texto("Qual o horário de atendimento?")
    motor.processar_entrada(recebido["conversa"]["id"],
                            "Qual o horário de atendimento?")
    for variavel in ("WHATSAPP_TOKEN", "INSTAGRAM_TOKEN",
                     "FACEBOOK_TOKEN", "TELEGRAM_TOKEN"):
        os.environ.pop(variavel, None)
    resultado = adaptadores.adaptador_para("whatsapp").enviar(
        recebido["conversa"]["id"], "Resposta manual de teste.")
    assert resultado["ok"] is False
    assert resultado["motivo"] == "sem_credencial"
    assert resultado["simulado"] is False


def test_adaptador_com_credencial_simula(monkeypatch):
    _horario_livre()
    recebido = _conversa_com_texto("Qual o horário de atendimento?")
    motor.processar_entrada(recebido["conversa"]["id"],
                            "Qual o horário de atendimento?")
    monkeypatch.setenv("WHATSAPP_TOKEN", "token-de-teste")
    resultado = adaptadores.adaptador_para("whatsapp").enviar(
        recebido["conversa"]["id"], "Resposta manual de teste.")
    assert resultado["ok"] is True
    assert resultado["simulado"] is True
    mensagens = [m for m in store.listar_mensagens(recebido["conversa"]["id"])
                 if m["direcao"] == "saida" and m["origem"] == "adaptador_mock"]
    assert len(mensagens) == 1
    assert mensagens[0]["estado"] == "simulada"


def test_mensagem_sensivel_exige_aprovacao(monkeypatch):
    _horario_livre()
    monkeypatch.setenv("WHATSAPP_TOKEN", "token-de-teste")
    recebido = _conversa_com_texto("Oi")
    conversa_id = recebido["conversa"]["id"]
    adaptador = adaptadores.adaptador_para("whatsapp")
    recusado = adaptador.enviar(conversa_id, "Oferta relâmpago: 50% de desconto!")
    assert recusado["ok"] is False
    assert recusado["motivo"] == "sem_aprovacao"
    aprovacao = store.criar_aprovacao(conversa_id, "Oferta relâmpago: 50% de desconto!",
                                      motivo_sensivel="oferta")
    assert aprovacao["estado"] == "pendente"
    store.decidir_aprovacao(aprovacao["id"], "aprovada", "Myck")
    enviado = adaptador.enviar(conversa_id, "Oferta relâmpago: 50% de desconto!",
                               aprovacao_id=aprovacao["id"])
    assert enviado["ok"] is True
    assert enviado["simulado"] is True


# ---------------------------------------------------------- compliance / LGPD

def test_opt_out_bloqueia_resposta():
    _horario_livre()
    recebido = _conversa_com_texto("Qual o horário de atendimento?")
    contato_id = recebido["contato"]["id"]
    compliance.registrar_opt_out(contato_id)
    conversa_id = recebido["conversa"]["id"]
    antes = len(store.listar_mensagens(conversa_id))
    decisao = motor.processar_entrada(conversa_id, "Qual o horário de atendimento?")
    assert decisao["acao"] == "ignorado"
    assert len(store.listar_mensagens(conversa_id)) == antes


def test_exclusao_lgpd_anonimiza():
    recebido = _conversa_com_texto("Qual o horário de atendimento?",
                                   identificador="+5581888887777")
    contato_id = recebido["contato"]["id"]
    store.atualizar_contato(contato_id, nome="Fulano", email="fulano@example.com")
    excluido = store.excluir_contato_dados(contato_id)
    assert excluido["nome"] == ""
    assert excluido["email"] == ""
    assert excluido["opt_out"] is True
    mensagens = store.listar_mensagens(recebido["conversa"]["id"])
    entradas = [m for m in mensagens if m["direcao"] == "entrada"]
    assert all(m["texto"] == "[mensagem excluída (LGPD)]" for m in entradas)


def test_bloqueio_por_canal_e_identificador():
    store.bloquear("telegram", "@spam123", "spam")
    assert store.esta_bloqueado("telegram", "@spam123") is True
    assert store.esta_bloqueado("telegram", "@outro") is False


# ---------------------------------------------------------- métricas e bot

def test_metricas_resumo():
    _horario_livre()
    recebido = _conversa_com_texto("Qual o horário de atendimento?")
    motor.processar_entrada(recebido["conversa"]["id"],
                            "Qual o horário de atendimento?")
    motor.resolver_conversa(recebido["conversa"]["id"], por="ia")
    resumo = metricas.resumo()
    assert resumo["total_conversas"] == 1
    assert resumo["por_status"]["resolvida"] == 1
    assert resumo["por_canal"]["whatsapp"] == 1
    assert resumo["resolvidas_por_ia"] == 1
    assert resumo["tempo_primeira_resposta_segundos_medio"] is not None


def test_bot_central_resumo_e_responder():
    _horario_livre()
    bot = CentralBot()
    resumo = bot.executar({"acao": "resumo"})
    assert resumo["ok"] is True
    assert resumo["detalhes"]["total_conversas"] == 0
    resposta = bot.executar({
        "acao": "responder", "canal_tipo": "telegram",
        "identificador": "@cliente1", "texto": "Qual o horário de atendimento?",
    })
    assert resposta["ok"] is True
    assert resposta["detalhes"]["decisao"]["acao"] == "resposta_ia"
    fila = bot.executar({"acao": "listar_fila"})
    assert fila["detalhes"]["total"] == 0
    erro = bot.executar({"acao": "dancar"})
    assert erro["ok"] is False
