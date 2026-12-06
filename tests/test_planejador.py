"""Testes do planejador (Gerente v2): decomposição determinística."""

from app.planejador import planejar


def test_campanha_vira_quatro_subtarefas_ordenadas():
    passos = planejar(
        "Preparar campanha de ofertas da semana",
        "Campanha com os relógios em oferta",
        "campanhas",
        {"produto": "relógio"},
    )
    assert len(passos) == 4
    assert [p["ordem"] for p in passos] == [1, 2, 3, 4]
    assert [p["bot"] for p in passos] == ["pesquisa", "afiliados", "redes_sociais", "dados"]
    assert passos[0]["depende_de"] == []
    assert passos[1]["depende_de"] == [1]
    assert passos[2]["depende_de"] == [2]
    assert passos[3]["depende_de"] == [3]
    assert passos[0]["prioridade"] > passos[3]["prioridade"]
    assert passos[2]["entrada"]["acao"] == "preparar_post"
    assert passos[3]["entrada"].get("usar_resumo_anterior") is True


def test_post_com_pesquisa_vira_dois_passos():
    passos = planejar("Preparar post", "Pesquisar e postar sobre o relógio", "redes_sociais", {})
    assert len(passos) == 2
    assert passos[0]["bot"] == "pesquisa"
    assert passos[1]["bot"] == "redes_sociais"
    assert passos[1]["depende_de"] == [1]


def test_post_simples_vira_um_passo():
    passos = planejar("Preparar post do relógio", "", "redes_sociais",
                      {"tema": "Relógio em oferta", "plataforma": "instagram"})
    assert len(passos) == 1
    assert passos[0]["bot"] == "redes_sociais"
    assert passos[0]["entrada"]["acao"] == "preparar_post"


def test_roteiro_vai_para_afiliados():
    passos = planejar("Escrever roteiro do Poedagar", "", "qualquer", {})
    assert len(passos) == 1
    assert passos[0]["bot"] == "afiliados"
    assert passos[0]["entrada"]["acao"] == "roteiro"


def test_landing_vai_para_afiliados():
    passos = planejar("Criar landing page do relógio", "", "qualquer", {})
    assert len(passos) == 1
    assert passos[0]["bot"] == "afiliados"
    assert passos[0]["entrada"]["acao"] == "landing"


def test_prospeccao_de_marca_vai_para_caca_clientes():
    passos = planejar("Prospectar marca de suplemento", "", "qualquer",
                      {"marca": "Growth", "nicho": "suplementos"})
    assert len(passos) == 1
    assert passos[0]["bot"] == "caca_clientes"


def test_funil_e_lead_vai_para_sdr():
    passos = planejar("Qualificar lead do funil", "", "qualquer", {})
    assert len(passos) == 1
    assert passos[0]["bot"] == "sdr"
    passos = planejar("Ver o funil de vendas", "", "qualquer", {})
    assert passos[0]["bot"] == "sdr"


def test_tarefa_desconhecida_nao_inventa_executor():
    passos = planejar("Fazer café", "", "cozinha", {})
    assert len(passos) == 1
    assert passos[0]["bot"] is None  # o roteador decide (e falha se ninguém pontuar)
    assert passos[0]["capacidade"] == "cozinha"


def test_tema_vem_da_entrada():
    passos = planejar("Escrever roteiro", "", "qualquer", {"produto": "Poedagar"})
    assert "Poedagar" in passos[0]["titulo"]
    assert passos[0]["entrada"]["produto"] == "Poedagar"
