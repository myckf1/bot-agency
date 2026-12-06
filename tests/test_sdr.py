"""Testes do SDR: scoring, copy, CRM, compliance, prospecção e envio.

Nada aqui toca rede externa nem envia mensagem de verdade.
"""

import pytest

from app.sdr import compliance, copygen, crm, envio, prospeccao, scoring, store
from app.sdr.models import PLACEHOLDER_AUSENTE


def _lead_completo(**extras):
    lead = {
        "nome": "Maria Silva",
        "empresa": "Suplementos Boa Forma",
        "setor": "suplementos",
        "regiao": "Recife-PE",
        "porte": "pequena",
        "dor": "Precisamos vender mais e com urgência, estamos perdendo clientes.",
        "email": "maria@boaforma.com.br",
        "telefone": "(81) 99999-0000",
        "cargo": "Gerente de marketing",
        "origem_dados": "indicacao",
        "consentimento": True,
        "confianca": {},
    }
    lead.update(extras)
    return lead


def _icp():
    return {"setor": "suplementos", "regiao": "Recife-PE", "porte": "pequena"}


# ---------------------------------------------------------- scoring

def test_scoring_lead_ideal_da_100():
    resultado = scoring.pontuar_lead(_lead_completo(), _icp())
    assert resultado["pontuacao"] == 100
    assert resultado["faixa"] == "quente"
    assert resultado["dimensoes"]["encaixe"]["pontos"] == 100
    assert resultado["dimensoes"]["urgencia"]["pontos"] == 100
    assert resultado["dimensoes"]["possibilidade"]["pontos"] == 100


def test_scoring_sem_icp_encaixe_zero_mas_nao_quebra():
    resultado = scoring.pontuar_lead(_lead_completo(), None)
    assert resultado["dimensoes"]["encaixe"]["pontos"] == 0
    detalhe = resultado["dimensoes"]["encaixe"]["detalhes"][0]
    assert detalhe["status"] == "ausente"
    assert detalhe["campo"] == "icp"


def test_scoring_marca_certo_incerto_ausente():
    lead = _lead_completo(setor="", regiao="Recife-PE", porte="pequena",
                          confianca={"regiao": "incerta"})
    resultado = scoring.pontuar_lead(lead, _icp())
    detalhes = {d["campo"]: d for d in resultado["dimensoes"]["encaixe"]["detalhes"]}
    assert detalhes["setor"]["status"] == "ausente"
    assert detalhes["setor"]["pontos"] == 0
    assert detalhes["regiao"]["status"] == "incerta"
    assert detalhes["porte"]["status"] == "certa"
    # Só 2 de 3 campos do ICP presentes: 100/3 ≈ 33 por campo.
    assert resultado["dimensoes"]["encaixe"]["pontos"] == 67


def test_scoring_sem_dor_urgencia_zero_e_ausente():
    lead = _lead_completo(dor="")
    resultado = scoring.pontuar_lead(lead, _icp())
    detalhe = resultado["dimensoes"]["urgencia"]["detalhes"][0]
    assert detalhe["status"] == "ausente"
    assert resultado["dimensoes"]["urgencia"]["pontos"] == 0


def test_scoring_pesos_configuraveis():
    lead = _lead_completo()
    resultado = scoring.pontuar_lead(
        lead, _icp(), pesos={"encaixe": 100, "urgencia": 0, "possibilidade": 0})
    assert resultado["pontuacao"] == 100
    resultado = scoring.pontuar_lead(
        _lead_completo(dor=""), _icp(),
        pesos={"encaixe": 0, "urgencia": 100, "possibilidade": 0})
    assert resultado["pontuacao"] == 0


def test_scoring_lead_frio_sem_contato():
    lead = _lead_completo(
        setor="moda", regiao="São Paulo-SP", porte="grande",
        email="", telefone="", cargo="", dor="Quero crescer.")
    resultado = scoring.pontuar_lead(lead, _icp())
    assert resultado["dimensoes"]["possibilidade"]["pontos"] == 0
    assert resultado["dimensoes"]["encaixe"]["pontos"] == 0
    assert resultado["pontuacao"] == 15
    assert resultado["faixa"] == "frio"


# ---------------------------------------------------------- copygen

def test_copy_email_usa_dados_do_lead():
    rascunho = copygen.gerar_copy(_lead_completo(), "email", 0)
    assert "Maria Silva" in rascunho["corpo"]
    assert "Suplementos Boa Forma" in rascunho["corpo"]
    assert rascunho["assunto"]
    assert rascunho["placeholders_ausentes"] == []


def test_copy_nunca_inventa_dado_ausente():
    lead = _lead_completo(dor="", setor="", regiao="")
    rascunho = copygen.gerar_copy(lead, "email", 0)
    assert PLACEHOLDER_AUSENTE in rascunho["corpo"]
    assert "dor" in rascunho["placeholders_ausentes"]
    assert "setor" in rascunho["placeholders_ausentes"]
    assert "regiao" in rascunho["placeholders_ausentes"]


def test_copy_variacao_muda_o_texto():
    lead = _lead_completo()
    copia0 = copygen.gerar_copy(lead, "email", 0)
    copia1 = copygen.gerar_copy(lead, "email", 1)
    copia3 = copygen.gerar_copy(lead, "email", 3)
    assert copia0["corpo"] != copia1["corpo"]
    assert copia0["assunto"] != copia1["assunto"]
    # Rodízio determinístico: variação 3 repete a abertura da variação 0.
    assert copia0["corpo"].split("\n")[0] == copia3["corpo"].split("\n")[0]


def test_copy_linkedin_sem_assunto_e_curto():
    rascunho = copygen.gerar_copy(_lead_completo(), "linkedin", 0)
    assert rascunho["assunto"] == ""
    assert len(rascunho["corpo"]) < 600


def test_copy_proposta_tem_secoes():
    rascunho = copygen.gerar_copy(_lead_completo(), "proposta", 0)
    assert "O desafio" in rascunho["corpo"]
    assert "A proposta" in rascunho["corpo"]
    assert "Próximo passo" in rascunho["corpo"]


def test_copy_follow_up_menciona_contato_anterior():
    rascunho = copygen.gerar_copy(_lead_completo(), "follow_up", 0)
    assert "retomar" in rascunho["corpo"].lower()


def test_copy_tipo_desconhecido_erro():
    with pytest.raises(ValueError, match="Tipo de copy desconhecido"):
        copygen.gerar_copy(_lead_completo(), "telegram", 0)


# ---------------------------------------------------------- CRM

def test_crm_transicao_valida_e_historico():
    lead = store.criar_lead(_lead_completo())
    atualizado = crm.mudar_estagio(lead["id"], "contatado")
    assert atualizado["estagio"] == "contatado"
    eventos = crm.historico(lead["id"])
    assert any(e["tipo"] == "estagio" for e in eventos)


def test_crm_pular_etapa_rejeitado():
    lead = store.criar_lead(_lead_completo())
    with pytest.raises(ValueError, match="Transição inválida"):
        crm.mudar_estagio(lead["id"], "proposta")


def test_crm_ganho_e_terminal():
    lead = store.criar_lead(_lead_completo())
    for estagio in ("contatado", "qualificado", "proposta", "negociacao", "ganho"):
        crm.mudar_estagio(lead["id"], estagio)
    assert store.buscar_lead(lead["id"])["estagio"] == "ganho"
    with pytest.raises(ValueError, match="Transição inválida"):
        crm.mudar_estagio(lead["id"], "novo")


def test_crm_perdido_reabre_como_novo():
    lead = store.criar_lead(_lead_completo())
    crm.mudar_estagio(lead["id"], "perdido")
    assert crm.mudar_estagio(lead["id"], "novo")["estagio"] == "novo"


def test_crm_proxima_acao():
    lead = store.criar_lead(_lead_completo())
    atualizado = crm.definir_proxima_acao(lead["id"], "Ligar para apresentar proposta", "2026-12-10")
    assert atualizado["proxima_acao"] == "Ligar para apresentar proposta"
    assert atualizado["proxima_acao_data"] == "2026-12-10"


def test_crm_resumo_funil_e_taxa():
    store.criar_lead(_lead_completo())
    lead2 = store.criar_lead(_lead_completo(nome="João", empresa="Empresa B"))
    crm.mudar_estagio(lead2["id"], "contatado")
    crm.mudar_estagio(lead2["id"], "qualificado")
    resumo = crm.resumo_funil()
    assert resumo["total_leads"] == 2
    assert resumo["por_estagio"]["novo"] == 1
    assert resumo["por_estagio"]["qualificado"] == 1
    assert resumo["taxa_qualificacao"] == 0.5


def test_crm_exportar_csv_tem_cabecalho_e_leads():
    store.criar_lead(_lead_completo())
    texto = crm.exportar_csv()
    assert texto.startswith("id,nome,empresa,setor")
    assert "Maria Silva" in texto
    assert "boaforma.com.br" in texto


# ---------------------------------------------------------- compliance

def test_compliance_cadastro_sem_origem_recusado():
    with pytest.raises(ValueError, match="origem_dados"):
        compliance.validar_cadastro_lead(_lead_completo(origem_dados=""))


def test_compliance_cadastro_sem_consentimento_recusado():
    with pytest.raises(ValueError, match="consentimento"):
        compliance.validar_cadastro_lead(_lead_completo(consentimento=False))


def test_compliance_cadastro_email_invalido_recusado():
    with pytest.raises(ValueError, match="formato inválido"):
        compliance.validar_cadastro_lead(_lead_completo(email="nao-e-email"))


def test_compliance_pode_contatar_lead_ok():
    pode, motivo = compliance.pode_contatar(_lead_completo())
    assert pode is True
    assert motivo == "ok"


def test_compliance_opt_out_bloqueia():
    pode, motivo = compliance.pode_contatar(_lead_completo(opt_out=True))
    assert pode is False
    assert "opt-out" in motivo


def test_compliance_lista_de_bloqueio_bloqueia_email_e_dominio():
    store.bloquear("maria@boaforma.com.br", "email", "pediu para não receber")
    assert compliance.pode_contatar(_lead_completo())[0] is False
    store.bloquear("concorrente.com.br", "dominio", "concorrente")
    lead = _lead_completo(email="alguem@concorrente.com.br")
    assert compliance.pode_contatar(lead)[0] is False
    # Outro e-mail do mesmo domínio bloqueado por e-mail NÃO é afetado.
    outro = _lead_completo(email="outra@boaforma.com.br")
    assert compliance.pode_contatar(outro)[0] is True


def test_compliance_limite_diario():
    dentro, enviados, limite = compliance.verificar_limite(None)
    assert dentro is True
    assert enviados == 0
    assert limite == 20


# ---------------------------------------------------------- prospecção

def test_prospeccao_csv_importa_e_rejeita():
    linhas = [
        {"nome": "Ana", "empresa": "Empresa A", "email": "ana@empresa-a.com.br",
         "origem_dados": "feira", "consentimento": "sim"},
        {"nome": "Beto", "empresa": "Empresa B",
         "origem_dados": "feira", "consentimento": "não"},
        {"nome": "", "empresa": "Empresa C",
         "origem_dados": "feira", "consentimento": "sim"},
        {"nome": "Cris", "empresa": "Empresa D", "email": "email-ruim",
         "origem_dados": "site", "consentimento": "sim"},
    ]
    resultado = prospeccao.ProvedorCSV().importar(linhas)
    assert len(resultado["importados"]) == 1
    assert resultado["importados"][0]["nome"] == "Ana"
    assert len(resultado["rejeitados"]) == 3


def test_prospeccao_demo_e_ficticia_e_nao_contatavel():
    candidatos = prospeccao.ProvedorDemo().buscar()
    assert len(candidatos) == 3
    for candidato in candidatos:
        assert candidato["email"].endswith(".invalid")
        assert candidato["consentimento"] is False
        assert candidato["demo"] is True
        pode, _ = compliance.pode_contatar(candidato)
        assert pode is False


def test_prospeccao_demo_filtra_por_icp():
    candidatos = prospeccao.ProvedorDemo().buscar({"setor": "beleza"})
    assert len(candidatos) == 1
    assert candidatos[0]["setor"] == "beleza"


def test_validar_email_formatos():
    assert prospeccao.validar_email("a@b")["status"] == "formato_invalido"
    assert prospeccao.validar_email("")["status"] == "formato_invalido"
    resultado = prospeccao.validar_email("maria@boaforma.com.br")
    assert resultado["formato_ok"] is True
    assert resultado["status"] == "nao_verificado"


def test_provedor_desconhecido_erro():
    with pytest.raises(ValueError, match="Provedor desconhecido"):
        prospeccao.provedor_por_nome("linkedin_secreto")


# ---------------------------------------------------------- envio (stub)

def _lead_e_mensagem_aprovada():
    lead = store.criar_lead(_lead_completo())
    mensagem = store.criar_mensagem(lead["id"], "email", "Assunto", "Corpo")
    aprovacao = store.buscar_aprovacao_por_mensagem(mensagem["id"])
    return lead, mensagem, aprovacao


def test_envio_sem_aprovacao_recusado():
    _, mensagem, _ = _lead_e_mensagem_aprovada()
    resultado = envio.enviar_mensagem(mensagem["id"])
    assert resultado["ok"] is False
    assert resultado["motivo"] == "sem_aprovacao"


def test_envio_aprovado_sem_credencial_recusado():
    _, mensagem, aprovacao = _lead_e_mensagem_aprovada()
    store.atualizar_aprovacao(aprovacao["id"], estado="aprovado")
    resultado = envio.enviar_mensagem(mensagem["id"])
    assert resultado["ok"] is False
    assert resultado["motivo"] == "sem_credencial"
    assert "SMTP_HOST" in resultado["erro"]


def test_envio_aprovado_com_credencial_e_simulado(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.exemplo.com")
    monkeypatch.setenv("SMTP_USER", "usuario@exemplo.com")
    _, mensagem, aprovacao = _lead_e_mensagem_aprovada()
    store.atualizar_aprovacao(aprovacao["id"], estado="aprovado")
    resultado = envio.enviar_mensagem(mensagem["id"])
    assert resultado["ok"] is True
    assert resultado["simulado"] is True
    assert store.buscar_mensagem(mensagem["id"])["estado"] == "enviada"


def test_envio_lead_opt_out_recusado_mesmo_aprovado(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.exemplo.com")
    monkeypatch.setenv("SMTP_USER", "usuario@exemplo.com")
    lead = store.criar_lead(_lead_completo())
    store.atualizar_lead(lead["id"], opt_out=True)
    mensagem = store.criar_mensagem(lead["id"], "email", "Assunto", "Corpo")
    aprovacao = store.buscar_aprovacao_por_mensagem(mensagem["id"])
    store.atualizar_aprovacao(aprovacao["id"], estado="aprovado")
    resultado = envio.enviar_mensagem(mensagem["id"])
    assert resultado["ok"] is False
    assert resultado["motivo"] == "compliance"


def test_envio_limite_diario_bloqueia_segundo_envio(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.exemplo.com")
    monkeypatch.setenv("SMTP_USER", "usuario@exemplo.com")
    campanha = store.criar_campanha("Campanha Teste", limite_diario=1)
    _, mensagem, aprovacao = _lead_e_mensagem_aprovada()
    store.atualizar_mensagem(mensagem["id"], estado="aprovada")
    store.atualizar_aprovacao(aprovacao["id"], estado="aprovado")
    # Associa a mensagem à campanha para o limite contar.
    import sqlite3
    from app.store import caminho_banco
    with sqlite3.connect(caminho_banco()) as conexao:
        conexao.execute(
            "UPDATE sdr_mensagens SET campanha_id = ? WHERE id = ?",
            (campanha["id"], mensagem["id"]))
    assert envio.enviar_mensagem(mensagem["id"])["ok"] is True
    mensagem2 = store.criar_mensagem(1, "email", "A", "B", campanha_id=campanha["id"])
    aprovacao2 = store.buscar_aprovacao_por_mensagem(mensagem2["id"])
    store.atualizar_aprovacao(aprovacao2["id"], estado="aprovado")
    resultado = envio.enviar_mensagem(mensagem2["id"])
    assert resultado["ok"] is False
    assert resultado["motivo"] == "limite_diario"
