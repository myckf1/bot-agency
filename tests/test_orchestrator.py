"""Testes do orquestrador: fila, distribuição, estados, retry e cancelamento."""

import pytest

from app import store
from app.orchestrator import Orquestrador


@pytest.fixture()
def gerente():
    return Orquestrador()


def test_criar_tarefa_vai_para_a_fila_como_pendente(gerente):
    tarefa = gerente.criar_tarefa("Responder cliente", "atendimento", entrada={"mensagem": "Oi"})
    assert tarefa["estado"] == "pendente"
    assert tarefa["bot_id"] is None


def test_distribui_para_o_bot_certo_pela_capacidade(gerente):
    tarefa = gerente.criar_tarefa("Responder cliente", "atendimento", entrada={"mensagem": "Qual o prazo de entrega?"})
    processada = gerente.processar_tarefa(tarefa["id"])
    assert processada["estado"] == "concluída"
    assert processada["bot_id"] == "atendimento"
    assert processada["resultado"]["ok"] is True


def test_distribui_dados_para_o_bot_de_dados(gerente):
    tarefa = gerente.criar_tarefa(
        "Resumir vendas", "dados",
        entrada={"formato": "csv", "conteudo": "produto,preco\nA,10\nB,20\n"},
    )
    processada = gerente.processar_tarefa(tarefa["id"])
    assert processada["estado"] == "concluída"
    assert processada["bot_id"] == "dados"
    assert processada["resultado"]["detalhes"]["numericas"]["preco"]["media"] == 15.0


def test_falha_quando_nenhum_bot_tem_a_capacidade(gerente):
    tarefa = gerente.criar_tarefa("Fazer café", "cozinha", entrada={})
    processada = gerente.processar_tarefa(tarefa["id"])
    assert processada["estado"] == "falhou"
    assert "cozinha" in (processada["erro"] or "")


def test_bot_desativado_nao_recebe_tarefa(gerente):
    store.definir_bot_ativo("atendimento", False)
    tarefa = gerente.criar_tarefa("Responder cliente", "atendimento", entrada={"mensagem": "Oi"})
    processada = gerente.processar_tarefa(tarefa["id"])
    assert processada["estado"] == "falhou"
    store.definir_bot_ativo("atendimento", True)


def test_fila_processa_todas_as_pendentes(gerente):
    gerente.criar_tarefa("T1", "faq", entrada={"mensagem": "Qual o horário de funcionamento?"})
    gerente.criar_tarefa("T2", "faq", entrada={"mensagem": "Como pago?"})
    resultados = gerente.processar_pendentes()
    assert len(resultados) == 2
    assert all(t["estado"] == "concluída" for t in resultados)


def test_repetir_tarefa_falhada(gerente):
    tarefa = gerente.criar_tarefa("Fazer café", "cozinha", entrada={})
    gerente.processar_tarefa(tarefa["id"])
    assert store.buscar_tarefa(tarefa["id"])["estado"] == "falhou"
    repetida = gerente.repetir_tarefa(tarefa["id"])
    assert repetida["estado"] == "pendente"
    assert repetida["erro"] is None


def test_cancelar_tarefa_pendente(gerente):
    tarefa = gerente.criar_tarefa("Responder cliente", "atendimento", entrada={"mensagem": "Oi"})
    cancelada = gerente.cancelar_tarefa(tarefa["id"])
    assert cancelada["estado"] == "cancelada"
    # cancelada não é reprocessada
    assert gerente.processar_tarefa(tarefa["id"])["estado"] == "cancelada"


def test_logs_registram_a_execucao(gerente):
    tarefa = gerente.criar_tarefa("Responder cliente", "atendimento", entrada={"mensagem": "Oi"})
    gerente.processar_tarefa(tarefa["id"])
    logs = store.listar_logs(tarefa_id=tarefa["id"])
    mensagens = " ".join(l["mensagem"] for l in logs)
    assert "recebida" in mensagens
    assert "atendimento" in mensagens
    assert "Concluída" in mensagens


def test_gerente_analisa_palavras_e_escolhe_marketplace(gerente):
    # Sem capacidade exata: o título com "preço do produto" leva ao marketplace
    analise = gerente.analisar_rota("qualquer", titulo="Consultar preço do produto", descricao="")
    assert analise["escolhido"] == "marketplace"
    assert analise["pontuacao_escolhido"] > 0


def test_gerente_analisa_palavras_e_escolhe_afiliados(gerente):
    analise = gerente.analisar_rota("qualquer", titulo="Relatório de comissões da campanha", descricao="")
    assert analise["escolhido"] == "afiliados"


def test_roteamento_fica_registrado_na_tarefa(gerente):
    tarefa = gerente.criar_tarefa("Responder cliente", "atendimento", entrada={"mensagem": "Oi"})
    processada = gerente.processar_tarefa(tarefa["id"])
    roteamento = processada["roteamento"]
    assert roteamento is not None
    assert roteamento["escolhido"] == "atendimento"
    assert roteamento["capacidade"] == "atendimento"
    assert any(c["bot"] == "atendimento" for c in roteamento["candidatos"])


def test_prioridade_desempata_bots_com_mesma_pontuacao(gerente):
    # "relatorio" é palavra-chave de dados (prioridade 6) e de afiliados
    # (prioridade 7). Sem capacidade exata, os dois empatam em 2 pontos e
    # vence a maior prioridade: afiliados.
    analise = gerente.analisar_rota("qualquer", titulo="relatorio", descricao="")
    assert analise["pontuacao_escolhido"] == 2
    assert analise["escolhido"] == "afiliados"
