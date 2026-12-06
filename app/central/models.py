"""Central de Atendimento — modelos e constantes.

A Central é a caixa de entrada unificada da agência: recebe mensagens
de WhatsApp, Instagram, Facebook, Telegram e webchat, responde
automaticamente dentro de limites configurados e encaminha para um
humano o que é complexo, sensível ou comercial.

Referências de arquitetura (conceitos, NADA copiado — Chatwoot e
Typebot são AGPL e o código aqui é original):
- Chatwoot: caixa de entrada por canal (inbox), conversa com status e
  prioridade, contato, agente responsável, fila, horário de
  atendimento e mensagem fora de horário.
- Typebot: fluxo conversacional como grafo de blocos (mensagem,
  pergunta, condição, transferência) ligados por arestas, com
  variáveis guardadas durante a conversa.

Regras da casa (aplicadas em código, não só no README):
- Nenhum envio real sem credencial configurada E aprovação humana
  explícita quando a mensagem é comercial/sensível. Os adaptadores
  nascem como mocks: registram "envio simulado".
- Compras, vendas e dados pessoais caem em transferência humana por
  padrão — a IA nunca responde esses temas sozinha.
- LGPD: opt-out e bloqueio barram qualquer contato; a exclusão apaga
  os dados pessoais do contato (as métricas ficam anonimizadas).
- SQLite agora; PostgreSQL/Redis só como opção futura documentada.
"""

import os

# ---------------------------------------------------------------- canais

# Canais de entrada. Cada um tem um adaptador em adaptadores.py — todos
# nascem como mocks (sem credencial, sem envio real).
CANAIS = ["whatsapp", "instagram", "facebook", "telegram", "webchat"]

# Nomes de exibição dos canais.
CANAL_NOMES = {
    "whatsapp": "WhatsApp",
    "instagram": "Instagram",
    "facebook": "Facebook",
    "telegram": "Telegram",
    "webchat": "Webchat",
}

# ---------------------------------------------------------------- conversas

# Status da conversa (inspirado no ciclo do Chatwoot: aberta → em
# atendimento → resolvida; "aguardando_humano" é a fila de transferência).
STATUS_CONVERSA = ["aberta", "em_atendimento", "aguardando_humano", "resolvida"]
STATUS_FINAL = "resolvida"

PRIORIDADES = ["baixa", "media", "alta", "urgente"]
PRIORIDADE_ORDEM = {"baixa": 0, "media": 1, "alta": 2, "urgente": 3}

# Filas de atendimento humano.
FILAS = ["geral", "vendas", "suporte", "financeiro"]

# ---------------------------------------------------------------- mensagens

# Direção da mensagem dentro da conversa.
DIRECOES = ["entrada", "saida"]

# Quem enviou: o contato, a IA, um humano ou o sistema.
REMETENTES = ["contato", "ia", "humano", "sistema"]

# Estado de uma mensagem de saída (a aprovação humana só existe para
# as sensíveis/comerciais — ver central/compliance.py).
ESTADOS_MENSAGEM = ["rascunho", "aprovada", "enviada", "recusada", "simulada"]

# ---------------------------------------------------------------- contatos

TIPOS_CONTATO = ["visitante", "lead", "cliente"]

# ---------------------------------------------------------------- fluxos (Typebot: grafo de blocos)

# Tipos de bloco de um fluxo conversacional.
TIPOS_BLOCO = ["mensagem", "pergunta", "condicao", "buscar_base", "transferir", "encerrar"]

# Operadores da condição.
OPERADORES_CONDICAO = ["contem", "igual", "comeca_com"]

# ---------------------------------------------------------------- temas sensíveis

# Palavras que marcam um tema como sensível (compra, venda ou dado
# pessoal). Mensagem de entrada com um desses temas NÃO recebe resposta
# automática sobre o assunto: vai para transferência humana. Mensagem de
# saída com um desses temas precisa de aprovação humana antes do envio.
PALAVRAS_SENSIVEIS = [
    "comprar", "compra", "vender", "venda", "vendas", "pedido",
    "preco", "preço", "pagamento", "pagar", "pix", "boleto",
    "cartao", "cartão", "reembolso", "troca", "devolucao", "devolução",
    "cpf", "cnpj", "senha", "dados pessoais", "endereco", "endereço",
    "desconto", "cupom", "oferta",
]

# ---------------------------------------------------------------- configuração (env vars, com padrões seguros)

def config_memoria_max() -> int:
    """Quantas mensagens recentes entram no contexto da conversa."""
    try:
        return max(1, int(os.environ.get("CENTRAL_MEMORIA_MAX", "20")))
    except ValueError:
        return 20


def config_auto_max_por_conversa() -> int:
    """Quantas respostas automáticas a IA pode dar numa mesma conversa."""
    try:
        return max(0, int(os.environ.get("CENTRAL_AUTO_MAX_POR_CONVERSA", "5")))
    except ValueError:
        return 5


def config_horario_inicio() -> str:
    return os.environ.get("CENTRAL_HORARIO_INICIO", "09:00")


def config_horario_fim() -> str:
    return os.environ.get("CENTRAL_HORARIO_FIM", "18:00")


def config_fila_padrao() -> str:
    return os.environ.get("CENTRAL_FILA_PADRAO", "geral")
