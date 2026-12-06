"""Motor de fluxos conversacionais da Central.

Um fluxo é um grafo de blocos (inspirado no Typebot: blocos ligados por
arestas, variáveis guardadas durante a conversa). Cada bloco:

    {"id": "b1", "tipo": "mensagem", "texto": "Olá, {nome}!", "proximo": "b2"}
    {"id": "b2", "tipo": "pergunta", "texto": "Qual seu nome?", "variavel": "nome", "proximo": "b3"}
    {"id": "b3", "tipo": "condicao", "variavel": "nome", "operador": "contem",
     "valor": "myck", "proximo": {"sim": "b4", "nao": "b5"}}
    {"id": "b4", "tipo": "buscar_base", "proximo": "b6"}
    {"id": "b5", "tipo": "transferir", "fila": "vendas", "motivo": "cliente pediu humano"}
    {"id": "b6", "tipo": "encerrar"}

Tipos: mensagem, pergunta, condicao, buscar_base, transferir, encerrar.
A execução anda bloco a bloco; "pergunta" pausa e espera a próxima
mensagem do contato (a resposta vira variável). O motor (motor.py) é
quem chama este módulo quando a conversa tem um fluxo ativo.

Limite de segurança: no máximo 50 passos por execução (nunca entra em
loop infinito por fluxo mal desenhado).
"""

from app.central import base_conhecimento, models, store

MAX_PASSOS = 50


def validar_fluxo(blocos: list) -> list:
    """Valida a definição de um fluxo. Devolve a lista de erros (vazia = ok)."""
    erros = []
    if not isinstance(blocos, list) or not blocos:
        return ["O fluxo precisa ter ao menos um bloco."]
    ids = [b.get("id") for b in blocos if isinstance(b, dict)]
    if len(ids) != len(set(ids)):
        erros.append("Há blocos com 'id' repetido.")
    if any(not b.get("id") for b in blocos if isinstance(b, dict)):
        erros.append("Todo bloco precisa de um 'id'.")
    ids_set = set(ids)
    for bloco in blocos:
        if not isinstance(bloco, dict):
            erros.append(f"Bloco inválido (não é um objeto): {bloco!r}.")
            continue
        tipo = bloco.get("tipo")
        if tipo not in models.TIPOS_BLOCO:
            erros.append(f"Bloco '{bloco.get('id')}': tipo desconhecido '{tipo}'.")
            continue
        if tipo in ("mensagem", "pergunta") and not (bloco.get("texto") or "").strip():
            erros.append(f"Bloco '{bloco['id']}': '{tipo}' precisa de 'texto'.")
        if tipo == "pergunta" and not (bloco.get("variavel") or "").strip():
            erros.append(f"Bloco '{bloco['id']}': 'pergunta' precisa de 'variavel'.")
        if tipo == "condicao":
            for campo in ("variavel", "operador", "valor"):
                if not (bloco.get(campo) or "").strip():
                    erros.append(f"Bloco '{bloco['id']}': 'condicao' precisa de '{campo}'.")
            if bloco.get("operador") not in models.OPERADORES_CONDICAO:
                erros.append(f"Bloco '{bloco['id']}': operador inválido '{bloco.get('operador')}'.")
            proximo = bloco.get("proximo")
            if not isinstance(proximo, dict) or "sim" not in proximo or "nao" not in proximo:
                erros.append(f"Bloco '{bloco['id']}': 'condicao' precisa de 'proximo' com 'sim' e 'nao'.")
            else:
                for alvo in proximo.values():
                    if alvo not in ids_set:
                        erros.append(f"Bloco '{bloco['id']}': destino inexistente '{alvo}'.")
        elif tipo != "encerrar":
            proximo = bloco.get("proximo")
            if proximo is not None and proximo not in ids_set:
                erros.append(f"Bloco '{bloco['id']}': destino inexistente '{proximo}'.")
    return erros


def _interpolar(texto: str, variaveis: dict) -> str:
    """Troca {nome} pelo valor da variável (o que não existe fica vazio)."""
    saida = texto or ""
    for chave, valor in (variaveis or {}).items():
        saida = saida.replace("{" + str(chave) + "}", str(valor))
    return saida


def _avaliar_condicao(bloco: dict, variaveis: dict) -> bool:
    valor = str(variaveis.get(bloco.get("variavel", ""), "")).strip().lower()
    alvo = str(bloco.get("valor", "")).strip().lower()
    operador = bloco.get("operador")
    if operador == "contem":
        return alvo in valor
    if operador == "igual":
        return valor == alvo
    if operador == "comeca_com":
        return valor.startswith(alvo)
    return False


def _blocos_por_id(blocos: list) -> dict:
    return {b["id"]: b for b in blocos if isinstance(b, dict) and b.get("id")}


def iniciar_fluxo(conversa_id: int, fluxo_id: int) -> dict:
    """Ativa um fluxo na conversa (começa no primeiro bloco)."""
    conversa = store.buscar_conversa(conversa_id)
    fluxo = store.buscar_fluxo(fluxo_id)
    if conversa is None:
        return {"ok": False, "erro": f"Conversa {conversa_id} não encontrada."}
    if fluxo is None:
        return {"ok": False, "erro": f"Fluxo {fluxo_id} não encontrado."}
    if not fluxo["ativo"]:
        return {"ok": False, "erro": f"Fluxo {fluxo_id} está inativo."}
    erros = validar_fluxo(fluxo["blocos"])
    if erros:
        return {"ok": False, "erro": "Fluxo inválido: " + "; ".join(erros)}
    primeiro = fluxo["blocos"][0]["id"]
    store.atualizar_conversa(conversa_id, fluxo_id=fluxo_id, fluxo_bloco=primeiro)
    store.registrar_evento(conversa_id, "fluxo_iniciado", f"Fluxo '{fluxo['nome']}' iniciado.")
    return {"ok": True, "fluxo": fluxo["nome"], "bloco_atual": primeiro}


def encerrar_fluxo(conversa_id: int, motivo: str = "") -> None:
    store.atualizar_conversa(conversa_id, fluxo_id=None, fluxo_bloco="")
    store.registrar_evento(conversa_id, "fluxo_encerrado", motivo or "Fluxo encerrado.")


def executar_passo(conversa: dict, texto_entrada: str,
                   enviar=None) -> dict:
    """Executa o fluxo da conversa a partir do bloco atual.

    `enviar` é uma função (conversa_id, texto, origem) -> dict que
    registra a resposta (o motor passa a sua; nos testes, um mock).
    Devolve {"ok", "acoes": [...], "aguardando_resposta": bool}.
    """
    fluxo = store.buscar_fluxo(conversa["fluxo_id"]) if conversa.get("fluxo_id") else None
    if fluxo is None:
        return {"ok": False, "erro": "Conversa sem fluxo ativo.", "acoes": []}
    blocos = _blocos_por_id(fluxo["blocos"])
    bloco_id = conversa.get("fluxo_bloco") or (fluxo["blocos"][0]["id"] if fluxo["blocos"] else None)
    variaveis = dict(conversa.get("variaveis") or {})
    acoes: list = []
    passos = 0
    while bloco_id and passos < MAX_PASSOS:
        passos += 1
        bloco = blocos.get(bloco_id)
        if bloco is None:
            encerrar_fluxo(conversa["id"], f"Bloco '{bloco_id}' não existe — fluxo encerrado.")
            acoes.append({"tipo": "erro", "detalhe": f"Bloco '{bloco_id}' não existe."})
            break
        tipo = bloco["tipo"]
        if tipo == "mensagem":
            texto = _interpolar(bloco.get("texto", ""), variaveis)
            if enviar is not None:
                enviar(conversa["id"], texto, "fluxo")
            acoes.append({"tipo": "mensagem", "texto": texto, "bloco": bloco_id})
            bloco_id = bloco.get("proximo")
        elif tipo == "pergunta":
            # O estado "aguardando resposta" vive nas variáveis da conversa
            # (chave reservada __aguardando): sem ele, a pergunta ainda não
            # foi feita; com ele, a mensagem que chegou É a resposta.
            if variaveis.get("__aguardando") == bloco_id and texto_entrada is not None:
                variaveis.pop("__aguardando", None)
                variaveis[bloco["variavel"]] = texto_entrada.strip()
                store.atualizar_conversa(conversa["id"], variaveis=variaveis)
                acoes.append({"tipo": "resposta", "variavel": bloco["variavel"],
                              "valor": texto_entrada.strip(), "bloco": bloco_id})
                texto_entrada = None
                bloco_id = bloco.get("proximo")
                continue
            texto = _interpolar(bloco.get("texto", ""), variaveis)
            if enviar is not None:
                enviar(conversa["id"], texto, "fluxo")
                acoes.append({"tipo": "pergunta", "texto": texto, "bloco": bloco_id})
            # Marca que a próxima mensagem do contato responde esta pergunta.
            variaveis["__aguardando"] = bloco_id
            store.atualizar_conversa(
                conversa["id"], fluxo_bloco=bloco_id, variaveis=variaveis)
            store.registrar_evento(conversa["id"], "aguardando_resposta",
                                   f"Aguardando resposta para o bloco '{bloco_id}'.")
            return {"ok": True, "acoes": acoes, "aguardando_resposta": True}
        elif tipo == "condicao":
            ramo = "sim" if _avaliar_condicao(bloco, variaveis) else "nao"
            acoes.append({"tipo": "condicao", "ramo": ramo, "bloco": bloco_id})
            bloco_id = (bloco.get("proximo") or {}).get(ramo)
        elif tipo == "buscar_base":
            pergunta = " ".join(str(v) for v in variaveis.values()) or texto_entrada or ""
            resultado = base_conhecimento.responder(pergunta)
            if enviar is not None:
                enviar(conversa["id"], resultado["resposta"], "fluxo_base")
            acoes.append({"tipo": "buscar_base", "encontrado": resultado["encontrado"],
                          "fonte": resultado["fonte"], "bloco": bloco_id})
            bloco_id = bloco.get("proximo")
        elif tipo == "transferir":
            fila = bloco.get("fila") or "geral"
            motivo = bloco.get("motivo") or "transferência pelo fluxo"
            store.atualizar_conversa(
                conversa["id"], status="aguardando_humano", fila=fila,
                motivo_transferencia=motivo)
            store.registrar_evento(conversa["id"], "transferencia",
                                   f"Transferido para a fila '{fila}': {motivo}.")
            acoes.append({"tipo": "transferir", "fila": fila, "motivo": motivo,
                          "bloco": bloco_id})
            encerrar_fluxo(conversa["id"], "Transferido para humano pelo fluxo.")
            return {"ok": True, "acoes": acoes, "aguardando_resposta": False,
                    "transferido": True}
        elif tipo == "encerrar":
            acoes.append({"tipo": "encerrar", "bloco": bloco_id})
            encerrar_fluxo(conversa["id"], "Fluxo concluído.")
            return {"ok": True, "acoes": acoes, "aguardando_resposta": False}
        else:
            acoes.append({"tipo": "erro", "detalhe": f"Tipo desconhecido: {tipo}."})
            break
    if passos >= MAX_PASSOS:
        encerrar_fluxo(conversa["id"], "Limite de passos do fluxo atingido — encerrado por segurança.")
        acoes.append({"tipo": "erro", "detalhe": "Limite de passos atingido."})
    else:
        store.atualizar_conversa(conversa["id"], fluxo_bloco=bloco_id or "")
        if not bloco_id:
            encerrar_fluxo(conversa["id"], "Fluxo concluído (sem próximo bloco).")
    return {"ok": True, "acoes": acoes, "aguardando_resposta": False}


def simular_fluxo(blocos: list, respostas: list) -> dict:
    """Simulação seca de um fluxo (sem tocar no banco): anda os blocos
    com as respostas dadas e devolve os textos que seriam enviados e as
    variáveis finais. Serve para testar o desenho antes de publicar."""
    erros = validar_fluxo(blocos)
    if erros:
        return {"ok": False, "erros": erros}
    por_id = _blocos_por_id(blocos)
    bloco_id = blocos[0]["id"]
    variaveis: dict = {}
    enviadas: list = []
    fila_respostas = list(respostas or [])
    passos = 0
    while bloco_id and passos < MAX_PASSOS:
        passos += 1
        bloco = por_id.get(bloco_id)
        if bloco is None:
            return {"ok": False, "erros": [f"Bloco '{bloco_id}' não existe."],
                    "enviadas": enviadas, "variaveis": variaveis}
        tipo = bloco["tipo"]
        if tipo == "mensagem":
            enviadas.append(_interpolar(bloco.get("texto", ""), variaveis))
            bloco_id = bloco.get("proximo")
        elif tipo == "pergunta":
            if "__aguardando" in variaveis:
                resposta = fila_respostas.pop(0) if fila_respostas else ""
                variaveis.pop("__aguardando", None)
                variaveis[bloco["variavel"]] = resposta.strip()
                bloco_id = bloco.get("proximo")
                continue
            enviadas.append(_interpolar(bloco.get("texto", ""), variaveis))
            variaveis["__aguardando"] = bloco_id
            if not fila_respostas:
                return {"ok": True, "aguardando_resposta": True,
                        "enviadas": enviadas, "variaveis": variaveis}
        elif tipo == "condicao":
            ramo = "sim" if _avaliar_condicao(bloco, variaveis) else "nao"
            bloco_id = (bloco.get("proximo") or {}).get(ramo)
        elif tipo == "buscar_base":
            pergunta = " ".join(str(v) for v in variaveis.values())
            resultado = base_conhecimento.responder(pergunta)
            enviadas.append(resultado["resposta"])
            bloco_id = bloco.get("proximo")
        elif tipo == "transferir":
            return {"ok": True, "transferido": True,
                    "fila": bloco.get("fila") or "geral",
                    "enviadas": enviadas, "variaveis": variaveis}
        elif tipo == "encerrar":
            return {"ok": True, "encerrado": True,
                    "enviadas": enviadas, "variaveis": variaveis}
    return {"ok": True, "enviadas": enviadas, "variaveis": variaveis}


def bloco_atual(conversa: dict):
    """Devolve o bloco atual do fluxo da conversa (ou None)."""
    if not conversa.get("fluxo_id"):
        return None
    fluxo = store.buscar_fluxo(conversa["fluxo_id"])
    if fluxo is None:
        return None
    blocos = _blocos_por_id(fluxo["blocos"])
    return blocos.get(conversa.get("fluxo_bloco") or "")
