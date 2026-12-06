"""Motor de resposta da Central.

Decide o que acontece quando uma mensagem de entrada chega:

1. LGPD: contato em opt-out/bloqueado → registra e NÃO responde.
2. Horário: fora do atendimento → mensagem de fora de horário e a
   conversa fica aguardando (sem acordar ninguém).
3. Tema sensível (compra, venda, dado pessoal) → transferência humana
   (a IA não responde o assunto; só avisa que vai passar adiante).
4. Fluxo ativo → o motor de fluxos anda os blocos.
5. Limite de respostas automáticas → transferência humana.
6. Base de conhecimento → resposta com fonte; sem base → transferência.

Respostas automáticas são registradas na conversa como "simuladas":
existem na caixa de entrada e seriam entregues pelo adaptador do canal
quando a credencial dele estiver configurada. Nenhum envio real
acontece aqui — o envio real passa pelo adaptador (adaptadores.py),
com as travas de credencial e aprovação.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from app.central import base_conhecimento, compliance, fluxos, models, store

MENSAGEM_FORA_HORARIO = (
    "Olá! Nosso atendimento funciona em dias úteis, das {inicio} às {fim} "
    "(horário de Brasília). Sua mensagem foi registrada e respondemos assim "
    "que voltarmos. Obrigado!"
)

MENSAGEM_TRANSFERENCIA = (
    "Vou passar sua mensagem para um atendente humano, que responde por "
    "aqui mesmo. Obrigado pela paciência!"
)

MENSAGEM_LIMITE_AUTO = (
    "Para te atender melhor, vou passar nossa conversa para um atendente "
    "humano. Obrigado!"
)


def _config(chave: str, padrao: str) -> str:
    return store.buscar_config(chave, padrao)


def dentro_do_horario(agora: datetime | None = None) -> bool:
    """True se agora está dentro do horário de atendimento configurado."""
    fuso = _config("fuso_horario", "America/Sao_Paulo")
    try:
        zona = ZoneInfo(fuso)
    except Exception:
        zona = ZoneInfo("America/Sao_Paulo")
    agora = agora or datetime.now(zona)
    inicio = _config("horario_inicio", models.config_horario_inicio())
    fim = _config("horario_fim", models.config_horario_fim())
    try:
        hora_inicio = datetime.strptime(inicio, "%H:%M").time()
        hora_fim = datetime.strptime(fim, "%H:%M").time()
    except ValueError:
        return True
    return hora_inicio <= agora.time() <= hora_fim


def responder_simulado(conversa_id: int, texto: str, origem: str) -> dict:
    """Registra uma resposta automática na conversa (estado 'simulada').

    É o que a IA "responde": a mensagem fica na caixa de entrada e o
    adaptador do canal a entregaria de verdade quando houver credencial.
    """
    mensagem = store.criar_mensagem(conversa_id, "saida", "ia", texto,
                                    origem=origem, estado="simulada")
    conversa = store.buscar_conversa(conversa_id)
    if conversa is not None:
        if conversa.get("primeira_resposta_em") is None:
            store.atualizar_conversa(
                conversa_id, primeira_resposta_em=mensagem["criado_em"],
                respostas_automaticas=conversa["respostas_automaticas"] + 1)
        else:
            store.atualizar_conversa(
                conversa_id,
                respostas_automaticas=conversa["respostas_automaticas"] + 1)
    return mensagem


def transferir_para_humano(conversa_id: int, motivo: str,
                           fila: str | None = None,
                           avisar: bool = True) -> dict:
    """Move a conversa para a fila humana. `avisar` controla se a IA
    manda a mensagem neutra de transferência (não responde o assunto)."""
    conversa = store.buscar_conversa(conversa_id)
    if conversa is None:
        return {"ok": False, "erro": f"Conversa {conversa_id} não encontrada."}
    fila = fila or _config("fila_padrao", models.config_fila_padrao())
    store.atualizar_conversa(conversa_id, status="aguardando_humano",
                             fila=fila, motivo_transferencia=motivo)
    fluxos.encerrar_fluxo(conversa_id, "Transferido para humano.")
    store.registrar_evento(conversa_id, "transferencia",
                           f"Transferido para a fila '{fila}': {motivo}.")
    if avisar:
        responder_simulado(conversa_id, MENSAGEM_TRANSFERENCIA, "transferencia")
    return {"ok": True, "fila": fila, "motivo": motivo}


def processar_entrada(conversa_id: int, texto: str) -> dict:
    """Processa uma mensagem de entrada já registrada. Devolve o que a
    Central decidiu fazer (resposta, transferência ou silêncio)."""
    conversa = store.buscar_conversa(conversa_id)
    if conversa is None:
        return {"ok": False, "erro": f"Conversa {conversa_id} não encontrada."}
    contato = store.buscar_contato(conversa["contato_id"])
    if contato is None:
        return {"ok": False, "erro": "Contato da conversa não encontrado."}

    # 1. LGPD: opt-out/bloqueado → silêncio total.
    pode, motivo = compliance.pode_contatar(contato)
    if not pode:
        store.registrar_evento(
            conversa_id, "entrada_ignorada",
            f"Mensagem de contato que não pode ser contatado ({motivo}) — sem resposta.")
        return {"ok": True, "acao": "ignorado", "motivo": motivo}

    # 2. Horário de atendimento.
    if not dentro_do_horario():
        inicio = _config("horario_inicio", models.config_horario_inicio())
        fim = _config("horario_fim", models.config_horario_fim())
        responder_simulado(
            conversa_id,
            MENSAGEM_FORA_HORARIO.format(inicio=inicio, fim=fim),
            "fora_de_horario")
        store.registrar_evento(conversa_id, "fora_de_horario",
                               "Mensagem recebida fora do horário de atendimento.")
        return {"ok": True, "acao": "fora_de_horario"}

    # 3. Tema sensível → humano (a IA não responde o assunto).
    sensivel = compliance.detectar_tema_sensivel(texto)
    if sensivel:
        fila = "vendas" if sensivel in (
            "comprar", "compra", "vender", "venda", "vendas", "pedido",
            "preco", "preço", "pagamento", "pagar", "pix", "boleto",
            "cartao", "cartão", "reembolso", "troca", "devolucao",
            "devolução", "desconto", "cupom", "oferta") else "suporte"
        resultado = transferir_para_humano(
            conversa_id, f"Tema sensível detectado: '{sensivel}'", fila=fila)
        return {"ok": True, "acao": "transferencia", **resultado}

    # 4. Fluxo ativo → anda os blocos.
    if conversa.get("fluxo_id"):
        conversa_atual = store.buscar_conversa(conversa_id)
        resultado = fluxos.executar_passo(
            conversa_atual, texto,
            enviar=lambda cid, txt, origem: responder_simulado(cid, txt, origem))
        if resultado.get("transferido"):
            return {"ok": True, "acao": "transferencia", "via": "fluxo"}
        return {"ok": True, "acao": "fluxo", "resultado": resultado}

    # 5. Limite de respostas automáticas por conversa.
    limite = int(_config("auto_max_por_conversa",
                         str(models.config_auto_max_por_conversa())))
    if conversa["respostas_automaticas"] >= limite:
        responder_simulado(conversa_id, MENSAGEM_LIMITE_AUTO, "limite_auto")
        resultado = transferir_para_humano(
            conversa_id,
            f"Limite de {limite} respostas automáticas atingido",
            avisar=False)
        return {"ok": True, "acao": "transferencia", **resultado}

    # 6. Base de conhecimento: com fonte, ou transferência sem inventar.
    resposta = base_conhecimento.responder(texto)
    if resposta["encontrado"]:
        responder_simulado(conversa_id, resposta["resposta"], "base_conhecimento")
        store.registrar_evento(
            conversa_id, "resposta_ia",
            f"Resposta da base (fonte: {resposta['fonte']}).")
        return {"ok": True, "acao": "resposta_ia", "fonte": resposta["fonte"]}
    resultado = transferir_para_humano(
        conversa_id, "Pergunta fora da base de conhecimento", avisar=False)
    responder_simulado(conversa_id, resposta["resposta"], "sem_base")
    return {"ok": True, "acao": "transferencia", **resultado}


def resolver_conversa(conversa_id: int, por: str = "humano") -> dict | None:
    """Marca a conversa como resolvida e registra quem resolveu (para as
    métricas de IA vs humano)."""
    conversa = store.buscar_conversa(conversa_id)
    if conversa is None:
        return None
    store.atualizar_conversa(conversa_id, status="resolvida")
    fluxos.encerrar_fluxo(conversa_id, "Conversa resolvida.")
    store.registrar_evento(conversa_id, f"resolvida_{por}",
                           f"Conversa resolvida por {por}.")
    return store.buscar_conversa(conversa_id)


def contexto_memoria(conversa_id: int) -> list:
    """As N mensagens mais recentes da conversa (memória limitada,
    configurável em CENTRAL_MEMORIA_MAX). É o contexto que o motor e os
    fluxos enxergam — nada além disso."""
    limite = int(_config("memoria_max", str(models.config_memoria_max())))
    return store.listar_mensagens(conversa_id, limite=limite)
