"""API REST da Central de Atendimento (prefixo /central).

Rotas:
- Canais: POST/GET /central/canais, GET/PATCH /central/canais/{id}
- Webhook simulado: POST /central/webhook/{canal_tipo}
  (recebe a mensagem e o motor decide a resposta)
- Contatos: GET /central/contatos, GET/PATCH /central/contatos/{id},
  POST /central/contatos/{id}/opt-out, POST /central/contatos/{id}/excluir
  (LGPD), POST /central/contatos/{id}/vincular-lead
- Conversas (caixa de entrada unificada): GET /central/conversas,
  GET /central/conversas/{id} (histórico completo + contato + lead),
  PATCH /central/conversas/{id}, POST /central/conversas/{id}/transferir,
  POST /central/conversas/{id}/resolver, POST /central/conversas/{id}/responder,
  POST /central/conversas/{id}/rascunhos, POST /central/conversas/{id}/iniciar-fluxo,
  GET /central/conversas/{id}/eventos
- Fluxos: POST/GET /central/fluxos, GET/PATCH/DELETE /central/fluxos/{id},
  GET /central/fluxos/{id}/visualizar (nós + arestas p/ o editor visual),
  POST /central/fluxos/{id}/testar (simulação seca)
- Base de conhecimento: POST/GET /central/base, DELETE /central/base/{id},
  POST /central/base/buscar
- Aprovações (mensagem sensível/comercial): GET /central/aprovacoes,
  POST /central/aprovacoes/{id}/aprovar|rejeitar|enviar
- Bloqueios: GET/POST /central/bloqueios
- Configuração: GET/PUT /central/config
- Métricas: GET /central/metricas

Erros de regra (ValueError) viram 400 com a mensagem em pt-BR.
Nenhum envio real acontece aqui: o adaptador só registra envio
simulado (e exige credencial + aprovação quando a regra pede).
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.central import (adaptadores, base_conhecimento, compliance,
                         fluxos, metricas, models, motor, store)
from app.sdr import store as sdr_store

router = APIRouter(prefix="/central", tags=["central"])


def _erro_regra(erro: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(erro))


def _nao_encontrado(o_que: str, ident) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{o_que} {ident} não encontrado")


def _tentar_vincular_lead(contato: dict) -> dict:
    """Se o e-mail do contato casa com um lead do SDR, vincula
    automaticamente (integração CRM)."""
    email = (contato.get("email") or "").strip().lower()
    if not email or contato.get("lead_id"):
        return contato
    for lead in sdr_store.listar_leads():
        if (lead.get("email") or "").strip().lower() == email:
            return store.atualizar_contato(contato["id"], lead_id=lead["id"]) or contato
    return contato


# ---------------------------------------------------------------- modelos

class NovoCanal(BaseModel):
    nome: str = Field(..., min_length=1)
    tipo: str = Field(..., min_length=1)
    adaptador: str = "mock"
    config: dict = {}


class AtualizarCanal(BaseModel):
    nome: str | None = None
    adaptador: str | None = None
    ativo: bool | None = None
    config: dict | None = None


class MensagemEntrada(BaseModel):
    identificador: str = Field(..., min_length=1)
    texto: str = Field(..., min_length=1)
    nome: str = ""


class AtualizarContato(BaseModel):
    nome: str | None = None
    tipo: str | None = None
    telefone: str | None = None
    email: str | None = None


class VincularLead(BaseModel):
    lead_id: int


class AtualizarConversa(BaseModel):
    status: str | None = None
    prioridade: str | None = None
    fila: str | None = None
    responsavel: str | None = None


class Transferir(BaseModel):
    motivo: str = Field(..., min_length=1)
    fila: str | None = None


class Responder(BaseModel):
    texto: str = Field(..., min_length=1)


class NovoFluxo(BaseModel):
    nome: str = Field(..., min_length=1)
    descricao: str = ""
    blocos: list = []


class AtualizarFluxo(BaseModel):
    nome: str | None = None
    descricao: str | None = None
    ativo: bool | None = None
    blocos: list | None = None


class TestarFluxo(BaseModel):
    respostas: list[str] = []


class NovoDocumento(BaseModel):
    titulo: str = Field(..., min_length=1)
    conteudo: str = Field(..., min_length=1)
    fonte: str = ""


class BuscarBase(BaseModel):
    pergunta: str = Field(..., min_length=1)


class NovoBloqueio(BaseModel):
    canal: str = Field(..., min_length=1)
    identificador: str = Field(..., min_length=1)
    motivo: str = ""


class DecisaoAprovacao(BaseModel):
    decidido_por: str = ""


# ---------------------------------------------------------------- canais

@router.post("/canais", status_code=201)
def criar_canal(canal: NovoCanal):
    if canal.tipo not in models.CANAIS:
        raise HTTPException(
            status_code=400,
            detail=f"Canal desconhecido: '{canal.tipo}'. Use: {', '.join(models.CANAIS)}.")
    return store.criar_canal(canal.nome, canal.tipo, canal.adaptador, canal.config)


@router.get("/canais")
def listar_canais(somente_ativos: bool = False):
    return store.listar_canais(somente_ativos=somente_ativos)


@router.get("/canais/{canal_id}")
def detalhe_canal(canal_id: int):
    canal = store.buscar_canal(canal_id)
    if canal is None:
        raise _nao_encontrado("Canal", canal_id)
    return canal


@router.patch("/canais/{canal_id}")
def atualizar_canal(canal_id: int, dados: AtualizarCanal):
    canal = store.buscar_canal(canal_id)
    if canal is None:
        raise _nao_encontrado("Canal", canal_id)
    alteracoes = {k: v for k, v in dados.model_dump().items() if v is not None}
    return store.atualizar_canal(canal_id, **alteracoes) or canal


# ---------------------------------------------------------------- webhook simulado (entrada)

@router.post("/webhook/{canal_tipo}")
def receber_webhook(canal_tipo: str, mensagem: MensagemEntrada):
    """Simula a chegada de uma mensagem pelo canal (o webhook real do
    provedor pluga aqui depois). Cria o canal como mock se não existir,
    registra a entrada e deixa o motor decidir a resposta."""
    if canal_tipo not in models.CANAIS:
        raise HTTPException(
            status_code=400,
            detail=f"Canal desconhecido: '{canal_tipo}'. Use: {', '.join(models.CANAIS)}.")
    canal = store.buscar_canal_por_tipo(canal_tipo)
    if canal is None:
        canal = store.criar_canal(models.CANAL_NOMES[canal_tipo], canal_tipo, "mock")
    adaptador = adaptadores.adaptador_para(canal_tipo)
    recebido = adaptador.receber(canal["id"], mensagem.identificador,
                                 mensagem.texto, nome=mensagem.nome)
    if not recebido.get("ok"):
        raise HTTPException(status_code=400, detail=recebido.get("erro", "Falha ao receber."))
    decisao = motor.processar_entrada(recebido["conversa"]["id"], mensagem.texto)
    return {**recebido, "decisao": decisao}


# ---------------------------------------------------------------- contatos

@router.get("/contatos")
def listar_contatos(canal_id: int | None = None):
    return store.listar_contatos(canal_id=canal_id)


@router.get("/contatos/{contato_id}")
def detalhe_contato(contato_id: int):
    contato = store.buscar_contato(contato_id)
    if contato is None:
        raise _nao_encontrado("Contato", contato_id)
    saida = dict(contato)
    if contato.get("lead_id"):
        saida["lead"] = sdr_store.buscar_lead(contato["lead_id"])
    saida["conversas"] = [
        c["id"] for c in store.listar_conversas(limite=10000)
        if c["contato_id"] == contato_id
    ]
    return saida


@router.patch("/contatos/{contato_id}")
def atualizar_contato(contato_id: int, dados: AtualizarContato):
    contato = store.buscar_contato(contato_id)
    if contato is None:
        raise _nao_encontrado("Contato", contato_id)
    if dados.tipo is not None and dados.tipo not in models.TIPOS_CONTATO:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo inválido: '{dados.tipo}'. Use: {', '.join(models.TIPOS_CONTATO)}.")
    alteracoes = {k: v for k, v in dados.model_dump().items() if v is not None}
    atualizado = store.atualizar_contato(contato_id, **alteracoes) or contato
    return _tentar_vincular_lead(atualizado)


@router.post("/contatos/{contato_id}/opt-out")
def opt_out_contato(contato_id: int):
    contato = compliance.registrar_opt_out(contato_id)
    if contato is None:
        raise _nao_encontrado("Contato", contato_id)
    return contato


@router.post("/contatos/{contato_id}/excluir")
def excluir_contato(contato_id: int):
    """LGPD: apaga os dados pessoais do contato (nome, telefone, e-mail,
    identificador) e anonimiza as mensagens de entrada dele."""
    contato = store.excluir_contato_dados(contato_id)
    if contato is None:
        raise _nao_encontrado("Contato", contato_id)
    return contato


@router.post("/contatos/{contato_id}/vincular-lead")
def vincular_lead(contato_id: int, dados: VincularLead):
    contato = store.buscar_contato(contato_id)
    if contato is None:
        raise _nao_encontrado("Contato", contato_id)
    lead = sdr_store.buscar_lead(dados.lead_id)
    if lead is None:
        raise _nao_encontrado("Lead", dados.lead_id)
    return store.atualizar_contato(contato_id, lead_id=lead["id"])


# ---------------------------------------------------------------- conversas (caixa de entrada)

@router.get("/conversas")
def listar_conversas(status: str | None = None, canal_id: int | None = None,
                     fila: str | None = None, prioridade: str | None = None):
    if status and status not in models.STATUS_CONVERSA:
        raise HTTPException(
            status_code=400,
            detail=f"Status inválido: '{status}'. Use: {', '.join(models.STATUS_CONVERSA)}.")
    if prioridade and prioridade not in models.PRIORIDADES:
        raise HTTPException(
            status_code=400,
            detail=f"Prioridade inválida: '{prioridade}'. Use: {', '.join(models.PRIORIDADES)}.")
    conversas = store.listar_conversas(status=status, canal_id=canal_id,
                                       fila=fila, prioridade=prioridade)
    canais = {c["id"]: c for c in store.listar_canais()}
    saida = []
    for conversa in conversas:
        contato = store.buscar_contato(conversa["contato_id"])
        saida.append({**conversa, "canal": canais.get(conversa["canal_id"]),
                      "contato": contato})
    return saida


@router.get("/conversas/{conversa_id}")
def detalhe_conversa(conversa_id: int):
    conversa = store.buscar_conversa(conversa_id)
    if conversa is None:
        raise _nao_encontrado("Conversa", conversa_id)
    contato = store.buscar_contato(conversa["contato_id"])
    saida = {**conversa,
             "canal": store.buscar_canal(conversa["canal_id"]),
             "contato": contato,
             "historico": store.listar_mensagens(conversa_id),
             "eventos": store.listar_eventos(conversa_id)}
    if contato and contato.get("lead_id"):
        saida["lead"] = sdr_store.buscar_lead(contato["lead_id"])
    return saida


@router.get("/conversas/{conversa_id}/eventos")
def eventos_conversa(conversa_id: int):
    if store.buscar_conversa(conversa_id) is None:
        raise _nao_encontrado("Conversa", conversa_id)
    return store.listar_eventos(conversa_id)


@router.patch("/conversas/{conversa_id}")
def atualizar_conversa(conversa_id: int, dados: AtualizarConversa):
    conversa = store.buscar_conversa(conversa_id)
    if conversa is None:
        raise _nao_encontrado("Conversa", conversa_id)
    if dados.status is not None and dados.status not in models.STATUS_CONVERSA:
        raise HTTPException(
            status_code=400,
            detail=f"Status inválido: '{dados.status}'. Use: {', '.join(models.STATUS_CONVERSA)}.")
    if dados.prioridade is not None and dados.prioridade not in models.PRIORIDADES:
        raise HTTPException(
            status_code=400,
            detail=f"Prioridade inválida: '{dados.prioridade}'. Use: {', '.join(models.PRIORIDADES)}.")
    if dados.fila is not None and dados.fila not in models.FILAS:
        raise HTTPException(
            status_code=400,
            detail=f"Fila inválida: '{dados.fila}'. Use: {', '.join(models.FILAS)}.")
    alteracoes = {k: v for k, v in dados.model_dump().items() if v is not None}
    return store.atualizar_conversa(conversa_id, **alteracoes) or conversa


@router.post("/conversas/{conversa_id}/transferir")
def transferir_conversa(conversa_id: int, dados: Transferir):
    if dados.fila is not None and dados.fila not in models.FILAS:
        raise HTTPException(
            status_code=400,
            detail=f"Fila inválida: '{dados.fila}'. Use: {', '.join(models.FILAS)}.")
    resultado = motor.transferir_para_humano(conversa_id, dados.motivo,
                                             fila=dados.fila)
    if not resultado.get("ok"):
        raise _nao_encontrado("Conversa", conversa_id)
    return resultado


@router.post("/conversas/{conversa_id}/resolver")
def resolver_conversa(conversa_id: int, por: str = "humano"):
    if por not in ("humano", "ia"):
        raise HTTPException(
            status_code=400, detail="Parâmetro 'por' precisa ser 'humano' ou 'ia'.")
    resolvida = motor.resolver_conversa(conversa_id, por=por)
    if resolvida is None:
        raise _nao_encontrado("Conversa", conversa_id)
    return resolvida


@router.post("/conversas/{conversa_id}/responder")
def responder_conversa(conversa_id: int, dados: Responder):
    """Envio manual (humano) pela conversa. Mensagem sensível/comercial
    é recusada aqui — ela precisa nascer como rascunho e passar pela
    aprovação (POST /rascunhos). O envio é simulado no MVP."""
    conversa = store.buscar_conversa(conversa_id)
    if conversa is None:
        raise _nao_encontrado("Conversa", conversa_id)
    if compliance.eh_sensivel(dados.texto):
        raise HTTPException(
            status_code=400,
            detail="Mensagem sensível/comercial: crie um rascunho "
                   "(POST /central/conversas/{id}/rascunhos) e aguarde aprovação.")
    adaptador = adaptadores.adaptador_para_conversa(conversa_id)
    if adaptador is None:
        raise _nao_encontrado("Conversa", conversa_id)
    return adaptador.enviar(conversa_id, dados.texto)


@router.post("/conversas/{conversa_id}/rascunhos", status_code=201)
def criar_rascunho(conversa_id: int, dados: Responder):
    """Rascunho de mensagem sensível/comercial: nasce pendente e só sai
    depois de aprovado (POST /central/aprovacoes/{id}/aprovar) e enviado
    (POST /central/aprovacoes/{id}/enviar)."""
    conversa = store.buscar_conversa(conversa_id)
    if conversa is None:
        raise _nao_encontrado("Conversa", conversa_id)
    motivo = compliance.detectar_tema_sensivel(dados.texto)
    return store.criar_aprovacao(conversa_id, dados.texto, motivo_sensivel=motivo)


@router.post("/conversas/{conversa_id}/iniciar-fluxo")
def iniciar_fluxo(conversa_id: int, fluxo_id: int):
    try:
        resultado = fluxos.iniciar_fluxo(conversa_id, fluxo_id)
    except ValueError as erro:
        raise _erro_regra(erro)
    if not resultado.get("ok"):
        raise HTTPException(status_code=400, detail=resultado.get("erro", "Falha."))
    conversa = store.buscar_conversa(conversa_id)
    passo = fluxos.executar_passo(
        conversa, None,
        enviar=lambda cid, txt, origem: motor.responder_simulado(cid, txt, origem))
    return {**resultado, "passo": passo}


# ---------------------------------------------------------------- fluxos

@router.post("/fluxos", status_code=201)
def criar_fluxo(fluxo: NovoFluxo):
    erros = fluxos.validar_fluxo(fluxo.blocos)
    if erros:
        raise HTTPException(status_code=400, detail="Fluxo inválido: " + "; ".join(erros))
    return store.criar_fluxo(fluxo.nome, fluxo.descricao, fluxo.blocos)


@router.get("/fluxos")
def listar_fluxos(somente_ativos: bool = False):
    return store.listar_fluxos(somente_ativos=somente_ativos)


@router.get("/fluxos/{fluxo_id}")
def detalhe_fluxo(fluxo_id: int):
    fluxo = store.buscar_fluxo(fluxo_id)
    if fluxo is None:
        raise _nao_encontrado("Fluxo", fluxo_id)
    return fluxo


@router.get("/fluxos/{fluxo_id}/visualizar")
def visualizar_fluxo(fluxo_id: int):
    """Nós + arestas do fluxo, prontos para o editor visual do
    dashboard (posições simples em coluna; o editor permite arrastar)."""
    fluxo = store.buscar_fluxo(fluxo_id)
    if fluxo is None:
        raise _nao_encontrado("Fluxo", fluxo_id)
    nos = []
    arestas = []
    for indice, bloco in enumerate(fluxo["blocos"]):
        rotulo = bloco.get("texto") or bloco.get("tipo")
        if bloco["tipo"] == "condicao":
            rotulo = f"Se {bloco.get('variavel')} {bloco.get('operador')} {bloco.get('valor')}"
        elif bloco["tipo"] == "transferir":
            rotulo = f"Transferir → {bloco.get('fila', 'geral')}"
        nos.append({"id": bloco["id"], "tipo": bloco["tipo"], "rotulo": rotulo,
                    "x": 0, "y": indice * 120})
        proximo = bloco.get("proximo")
        if isinstance(proximo, dict):
            for ramo, destino in proximo.items():
                arestas.append({"de": bloco["id"], "para": destino, "rotulo": ramo})
        elif proximo:
            arestas.append({"de": bloco["id"], "para": proximo, "rotulo": ""})
    return {"fluxo_id": fluxo_id, "nome": fluxo["nome"], "nos": nos, "arestas": arestas}


@router.post("/fluxos/{fluxo_id}/testar")
def testar_fluxo(fluxo_id: int, dados: TestarFluxo):
    fluxo = store.buscar_fluxo(fluxo_id)
    if fluxo is None:
        raise _nao_encontrado("Fluxo", fluxo_id)
    return fluxos.simular_fluxo(fluxo["blocos"], dados.respostas)


@router.patch("/fluxos/{fluxo_id}")
def atualizar_fluxo(fluxo_id: int, dados: AtualizarFluxo):
    fluxo = store.buscar_fluxo(fluxo_id)
    if fluxo is None:
        raise _nao_encontrado("Fluxo", fluxo_id)
    alteracoes = {k: v for k, v in dados.model_dump().items() if v is not None}
    if "blocos" in alteracoes:
        erros = fluxos.validar_fluxo(alteracoes["blocos"])
        if erros:
            raise HTTPException(status_code=400, detail="Fluxo inválido: " + "; ".join(erros))
    return store.atualizar_fluxo(fluxo_id, **alteracoes) or fluxo


@router.delete("/fluxos/{fluxo_id}")
def remover_fluxo(fluxo_id: int):
    if not store.remover_fluxo(fluxo_id):
        raise _nao_encontrado("Fluxo", fluxo_id)
    return {"removido": fluxo_id}


# ---------------------------------------------------------------- base de conhecimento

@router.post("/base", status_code=201)
def criar_documento(documento: NovoDocumento):
    return store.criar_documento(documento.titulo, documento.conteudo, documento.fonte)


@router.get("/base")
def listar_base():
    return store.listar_documentos()


@router.delete("/base/{doc_id}")
def remover_documento(doc_id: int):
    if not store.remover_documento(doc_id):
        raise _nao_encontrado("Documento", doc_id)
    return {"removido": doc_id}


@router.post("/base/buscar")
def buscar_base(dados: BuscarBase):
    return {"pergunta": dados.pergunta, "resultados": base_conhecimento.buscar(dados.pergunta)}


# ---------------------------------------------------------------- aprovações

@router.get("/aprovacoes")
def listar_aprovacoes(estado: str | None = None):
    if estado and estado not in ("pendente", "aprovada", "rejeitada"):
        raise HTTPException(
            status_code=400,
            detail="Estado inválido: 'pendente', 'aprovada' ou 'rejeitada'.")
    return store.listar_aprovacoes(estado=estado)


@router.post("/aprovacoes/{aprovacao_id}/aprovar")
def aprovar_aprovacao(aprovacao_id: int, dados: DecisaoAprovacao | None = None):
    try:
        aprovada = store.decidir_aprovacao(
            aprovacao_id, "aprovada", (dados or DecisaoAprovacao()).decidido_por)
    except ValueError as erro:
        raise _erro_regra(erro)
    if aprovada is None:
        raise _nao_encontrado("Aprovação", aprovacao_id)
    return aprovada


@router.post("/aprovacoes/{aprovacao_id}/rejeitar")
def rejeitar_aprovacao(aprovacao_id: int, dados: DecisaoAprovacao | None = None):
    try:
        rejeitada = store.decidir_aprovacao(
            aprovacao_id, "rejeitada", (dados or DecisaoAprovacao()).decidido_por)
    except ValueError as erro:
        raise _erro_regra(erro)
    if rejeitada is None:
        raise _nao_encontrado("Aprovação", aprovacao_id)
    return rejeitada


@router.post("/aprovacoes/{aprovacao_id}/enviar")
def enviar_aprovacao(aprovacao_id: int):
    """Envia (simulado) uma mensagem já aprovada, pelo adaptador do canal
    da conversa — com as travas de credencial e compliance."""
    aprovacao = store.buscar_aprovacao(aprovacao_id)
    if aprovacao is None:
        raise _nao_encontrado("Aprovação", aprovacao_id)
    if aprovacao["estado"] != "aprovada":
        raise HTTPException(
            status_code=400,
            detail=f"Aprovação {aprovacao_id} não está aprovada ({aprovacao['estado']}).")
    adaptador = adaptadores.adaptador_para_conversa(aprovacao["conversa_id"])
    if adaptador is None:
        raise _nao_encontrado("Conversa", aprovacao["conversa_id"])
    return adaptador.enviar(aprovacao["conversa_id"], aprovacao["texto"],
                            aprovacao_id=aprovacao_id)


# ---------------------------------------------------------------- bloqueios

@router.post("/bloqueios", status_code=201)
def criar_bloqueio(bloqueio: NovoBloqueio):
    if bloqueio.canal not in models.CANAIS:
        raise HTTPException(
            status_code=400,
            detail=f"Canal desconhecido: '{bloqueio.canal}'. Use: {', '.join(models.CANAIS)}.")
    return store.bloquear(bloqueio.canal, bloqueio.identificador, bloqueio.motivo)


@router.get("/bloqueios")
def listar_bloqueios():
    return store.listar_bloqueios()


# ---------------------------------------------------------------- configuração

@router.get("/config")
def ler_config():
    padroes = {
        "horario_inicio": models.config_horario_inicio(),
        "horario_fim": models.config_horario_fim(),
        "fuso_horario": "America/Sao_Paulo",
        "memoria_max": str(models.config_memoria_max()),
        "auto_max_por_conversa": str(models.config_auto_max_por_conversa()),
        "fila_padrao": models.config_fila_padrao(),
        "responder_fora_do_horario": "true",
    }
    atuais = store.listar_config()
    return {**padroes, **atuais}


@router.put("/config")
def salvar_config(valores: dict):
    permitidas = {"horario_inicio", "horario_fim", "fuso_horario",
                  "memoria_max", "auto_max_por_conversa", "fila_padrao",
                  "responder_fora_do_horario"}
    for chave, valor in valores.items():
        if chave not in permitidas:
            raise HTTPException(
                status_code=400, detail=f"Chave de configuração desconhecida: '{chave}'.")
        store.definir_config(chave, str(valor))
    return store.listar_config()


# ---------------------------------------------------------------- métricas

@router.get("/metricas")
def metricas_central():
    return metricas.resumo()
