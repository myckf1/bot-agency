"""Registro de bots da agência.

O arquivo bots.yaml lista os bots iniciais. Na inicialização, o registro
sincroniza o YAML com o banco (só insere quem ainda não existe, sem
apagar bots adicionados depois via API). O orquestrador só distribui
tarefas para bots ativos.
"""

import os

import yaml

from app.bots.afiliados import AfiliadosBot
from app.bots.atendimento import AtendimentoBot
from app.bots.automacao import AutomacaoBot
from app.bots.caca_clientes import CacaClientesBot
from app.bots.central import CentralBot
from app.bots.dados import DadosBot
from app.bots.marketplace import MarketplaceBot
from app.bots.pesquisa import PesquisaBot
from app.bots.redes_sociais import RedesSociaisBot
from app.bots.sdr import SDRBot
from app import store

# Nome (slug) -> classe do bot. Um bot novo entra aqui e no bots.yaml.
CLASSES_DISPONIVEIS = {
    "atendimento": AtendimentoBot,
    "redes_sociais": RedesSociaisBot,
    "marketplace": MarketplaceBot,
    "afiliados": AfiliadosBot,
    "pesquisa": PesquisaBot,
    "dados": DadosBot,
    "automacao": AutomacaoBot,
    "caca_clientes": CacaClientesBot,
    "sdr": SDRBot,
    "central": CentralBot,
}

CAMINHO_YAML_PADRAO = os.path.join(os.path.dirname(os.path.dirname(__file__)), "bots.yaml")


def carregar_yaml(caminho: str = CAMINHO_YAML_PADRAO) -> list[dict]:
    """Lê o bots.yaml e devolve a lista de bots declarados."""
    if not os.path.exists(caminho):
        return []
    with open(caminho, encoding="utf-8") as arquivo:
        dados = yaml.safe_load(arquivo) or {}
    return dados.get("bots", [])


def sincronizar_bots(caminho_yaml: str = CAMINHO_YAML_PADRAO) -> list[dict]:
    """Insere no banco os bots do YAML que ainda não existem (e atualiza
    papel/prioridade/descrição/capacidades/skills dos que já existem)."""
    store.init_db()
    sincronizados = []
    for bot in carregar_yaml(caminho_yaml):
        nome = bot["nome"]
        if nome not in CLASSES_DISPONIVEIS:
            continue  # classe desconhecida: não entra no registro
        classe = CLASSES_DISPONIVEIS[nome]
        store.salvar_bot(
            nome=nome,
            descricao=bot.get("descricao", classe.descricao),
            capacidades=bot.get("capacidades", classe.capacidades),
            ativo=bot.get("ativo", True),
            papel=bot.get("papel", getattr(classe, "papel", "")),
            prioridade=bot.get("prioridade", getattr(classe, "prioridade", 5)),
            skills=bot.get("skills", getattr(classe, "skills", [])),
        )
        sincronizados.append(store.buscar_bot(nome))
    return sincronizados


def instanciar(nome: str):
    """Cria a instância do bot pelo nome. Levanta ValueError se desconhecido."""
    classe = CLASSES_DISPONIVEIS.get(nome)
    if classe is None:
        raise ValueError(f"Bot desconhecido: '{nome}'")
    return classe()
