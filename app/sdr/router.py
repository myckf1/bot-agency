"""API REST do SDR (prefixo /sdr).

Rotas:
- ICPs: POST/GET /sdr/icps
- Leads: POST/GET /sdr/leads, GET /sdr/leads/{id}, PATCH /sdr/leads/{id}
  (inclui mudança de estágio com validação), POST /sdr/leads/{id}/pontuar,
  POST /sdr/leads/importar, GET /sdr/leads/export.csv
- Copy: POST /sdr/copy/gerar
- Campanhas: POST/GET /sdr/campanhas
- Aprovações: GET /sdr/aprovacoes, POST /sdr/aprovacoes/{id}/aprovar|editar|
  descartar|reagendar
- Envio (simulado no MVP): POST /sdr/mensagens/{id}/enviar
- Bloqueios: GET/POST /sdr/bloqueios
- Métricas: GET /sdr/metricas

Erros de regra (ValueError) viram 400 com a mensagem em pt-BR.
"""

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.sdr import compliance, copygen, crm, envio, prospeccao, scoring, store
from app.sdr.models import ESTADOS_APROVACAO, TIPOS_MENSAGEM

router = APIRouter(prefix="/sdr", tags=["sdr"])


def _erro_regra(erro: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(erro))


def _nao_encontrado(o_que: str, ident: int) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{o_que} {ident} não encontrado")


# ---------------------------------------------------------------- modelos

class NovoICP(BaseModel):
    nome: str = Field(..., min_length=1)
    setor: str = ""
    regiao: str = ""
    porte: str = ""
    dor: str = ""
    criterios: dict = {}
    solucao: str = ""


class NovoLead(BaseModel):
    nome: str = Field(..., min_length=1)
    empresa: str = Field(..., min_length=1)
    setor: str = ""
    regiao: str = ""
    porte: str = ""
    dor: str = ""
    email: str = ""
    telefone: str = ""
    cargo: str = ""
    origem_dados: str = Field(..., min_length=1)
    consentimento: bool = False
    confianca: dict = {}


class AtualizarLead(BaseModel):
    nome: str | None = None
    empresa: str | None = None
    setor: str | None = None
    regiao: str | None = None
    porte: str | None = None
    dor: str | None = None
    email: str | None = None
    telefone: str | None = None
    cargo: str | None = None
    opt_out: bool | None = None
    bloqueado: bool | None = None
    estagio: str | None = None
    proxima_acao: str | None = None
    proxima_acao_data: str | None = None


class PontuarLead(BaseModel):
    icp_id: int | None = None
    pesos: dict | None = None


class ImportarLeads(BaseModel):
    origem: str = "csv"
    linhas: list[dict] = []


class GerarCopy(BaseModel):
    lead_id: int
    tipo: str = "email"
    variacao: int = 0
    icp_id: int | None = None
    campanha_id: int | None = None


class NovaCampanha(BaseModel):
    nome: str = Field(..., min_length=1)
    icp_id: int | None = None
    passos: list[dict] = []
    limite_diario: int = 20


class DecisaoAprovacao(BaseModel):
    revisado_por: str = ""
    comentario: str = ""
    reagendar_para: str = ""
    assunto: str | None = None
    corpo: str | None = None


class NovoBloqueio(BaseModel):
    valor: str = Field(..., min_length=1)
    tipo: str = "email"
    motivo: str = ""


# ---------------------------------------------------------------- ICP

@router.post("/icps", status_code=201)
def criar_icp(icp: NovoICP):
    criterios = dict(icp.criterios or {})
    if icp.solucao:
        criterios["solucao"] = icp.solucao
    return store.criar_icp(
        icp.nome, icp.setor, icp.regiao, icp.porte, icp.dor, criterios)


@router.get("/icps")
def listar_icps():
    return store.listar_icps()


@router.get("/icps/{icp_id}")
def detalhe_icp(icp_id: int):
    icp = store.buscar_icp(icp_id)
    if icp is None:
        raise _nao_encontrado("ICP", icp_id)
    return icp


# ---------------------------------------------------------------- leads

@router.post("/leads", status_code=201)
def criar_lead(lead: NovoLead):
    dados = lead.model_dump()
    try:
        compliance.validar_cadastro_lead(dados)
    except ValueError as erro:
        raise _erro_regra(erro)
    return store.criar_lead(dados)


@router.get("/leads")
def listar_leads(estagio: str | None = None, busca: str | None = None):
    return store.listar_leads(estagio=estagio, busca=busca)


@router.get("/leads/export.csv")
def exportar_leads_csv():
    csv_texto = crm.exportar_csv()
    return Response(content=csv_texto, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="leads.csv"'})


@router.get("/leads/{lead_id}")
def detalhe_lead(lead_id: int):
    lead = store.buscar_lead(lead_id)
    if lead is None:
        raise _nao_encontrado("Lead", lead_id)
    return {**lead, "historico": store.listar_eventos(lead_id)}


@router.patch("/leads/{lead_id}")
def atualizar_lead(lead_id: int, dados: AtualizarLead):
    lead = store.buscar_lead(lead_id)
    if lead is None:
        raise _nao_encontrado("Lead", lead_id)
    alteracoes = {k: v for k, v in dados.model_dump().items() if v is not None}
    if "estagio" in alteracoes:
        try:
            return crm.mudar_estagio(lead_id, alteracoes.pop("estagio"))
        except ValueError as erro:
            raise _erro_regra(erro)
    if alteracoes:
        return store.atualizar_lead(lead_id, **alteracoes)
    return lead


@router.post("/leads/{lead_id}/pontuar")
def pontuar_lead(lead_id: int, corpo: PontuarLead | None = None):
    lead = store.buscar_lead(lead_id)
    if lead is None:
        raise _nao_encontrado("Lead", lead_id)
    icp = None
    if corpo and corpo.icp_id is not None:
        icp = store.buscar_icp(corpo.icp_id)
        if icp is None:
            raise _nao_encontrado("ICP", corpo.icp_id)
    resultado = scoring.pontuar_lead(
        lead, icp, pesos=corpo.pesos if corpo else None)
    store.atualizar_lead(
        lead_id, pontuacao=resultado["pontuacao"],
        detalhes_pontuacao=resultado)
    store.registrar_evento(
        lead_id, "pontuacao",
        f"Lead pontuado: {resultado['pontuacao']}/100 ({resultado['faixa']}).")
    return resultado


@router.post("/leads/importar", status_code=201)
def importar_leads(corpo: ImportarLeads):
    if corpo.origem != "csv":
        raise HTTPException(status_code=400,
                            detail=f"Origem de importação desconhecida: '{corpo.origem}'. Use 'csv'.")
    resultado = prospeccao.ProvedorCSV().importar(corpo.linhas)
    criados = []
    for dados in resultado["importados"]:
        try:
            compliance.validar_cadastro_lead(dados)
            criados.append(store.criar_lead(dados))
        except ValueError as erro:
            resultado["rejeitados"].append({"linha": "?", "motivos": [str(erro)]})
    return {"criados": criados, "rejeitados": resultado["rejeitados"]}


@router.get("/leads/{lead_id}/validar-email")
def validar_email_lead(lead_id: int, verificar_dominio: bool = False):
    lead = store.buscar_lead(lead_id)
    if lead is None:
        raise _nao_encontrado("Lead", lead_id)
    return prospeccao.validar_email(lead.get("email", ""), verificar_dominio)


# ---------------------------------------------------------------- copy

@router.post("/copy/gerar", status_code=201)
def gerar_copy(corpo: GerarCopy):
    if corpo.tipo not in TIPOS_MENSAGEM:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo de copy desconhecido: '{corpo.tipo}'. Use: {', '.join(TIPOS_MENSAGEM)}.")
    lead = store.buscar_lead(corpo.lead_id)
    if lead is None:
        raise _nao_encontrado("Lead", corpo.lead_id)
    pode, motivo = compliance.pode_contatar(lead)
    if not pode:
        raise HTTPException(status_code=400, detail=f"Copy recusado (compliance): {motivo}.")
    icp = None
    if corpo.icp_id is not None:
        icp = store.buscar_icp(corpo.icp_id)
        if icp is None:
            raise _nao_encontrado("ICP", corpo.icp_id)
    try:
        rascunho = copygen.gerar_copy(lead, corpo.tipo, corpo.variacao, icp)
    except ValueError as erro:
        raise _erro_regra(erro)
    mensagem = store.criar_mensagem(
        lead["id"], corpo.tipo, rascunho["assunto"], rascunho["corpo"],
        variacao=corpo.variacao, campanha_id=corpo.campanha_id)
    store.registrar_evento(
        lead["id"], "copy_gerado",
        f"Copy {corpo.tipo} (variação {corpo.variacao}) gerado — aguardando aprovação.")
    return {**mensagem, "placeholders_ausentes": rascunho["placeholders_ausentes"],
            "aviso": rascunho["aviso"]}


# ---------------------------------------------------------------- campanhas

@router.post("/campanhas", status_code=201)
def criar_campanha(campanha: NovaCampanha):
    if campanha.icp_id is not None and store.buscar_icp(campanha.icp_id) is None:
        raise _nao_encontrado("ICP", campanha.icp_id)
    if campanha.limite_diario < 1:
        raise HTTPException(status_code=400, detail="limite_diario precisa ser ao menos 1.")
    return store.criar_campanha(
        campanha.nome, campanha.icp_id, campanha.passos, campanha.limite_diario)


@router.get("/campanhas")
def listar_campanhas():
    return store.listar_campanhas()


@router.get("/campanhas/{campanha_id}")
def detalhe_campanha(campanha_id: int):
    campanha = store.buscar_campanha(campanha_id)
    if campanha is None:
        raise _nao_encontrado("Campanha", campanha_id)
    return {**campanha,
            "envios_hoje": store.contar_envios_hoje(campanha_id),
            "mensagens": store.listar_mensagens(campanha_id=campanha_id)}


# ---------------------------------------------------------------- aprovações

@router.get("/aprovacoes")
def listar_aprovacoes(estado: str | None = None):
    if estado and estado not in ESTADOS_APROVACAO:
        raise HTTPException(
            status_code=400,
            detail=f"Estado inválido: '{estado}'. Use: {', '.join(ESTADOS_APROVACAO)}.")
    aprovacoes = store.listar_aprovacoes(estado=estado)
    saida = []
    for aprovacao in aprovacoes:
        mensagem = store.buscar_mensagem(aprovacao["mensagem_id"])
        saida.append({**aprovacao, "mensagem": mensagem})
    return saida


def _decidir_aprovacao(aprovacao_id: int, novo_estado: str,
                       dados: DecisaoAprovacao | None = None):
    aprovacao = store.buscar_aprovacao(aprovacao_id)
    if aprovacao is None:
        raise _nao_encontrado("Aprovação", aprovacao_id)
    if aprovacao["estado"] not in ("em_revisao", "reagendado"):
        raise HTTPException(
            status_code=400,
            detail=f"Aprovação {aprovacao_id} já foi decidida ({aprovacao['estado']}).")
    from datetime import datetime, timezone
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    campos: dict = {"estado": novo_estado, "decidido_em": agora}
    if dados is not None:
        if dados.revisado_por:
            campos["revisado_por"] = dados.revisado_por
        if dados.comentario:
            campos["comentario"] = dados.comentario
        if dados.reagendar_para:
            campos["reagendar_para"] = dados.reagendar_para
    atualizado = store.atualizar_aprovacao(aprovacao_id, **campos)
    mensagem = store.buscar_mensagem(aprovacao["mensagem_id"])
    if mensagem is not None:
        if novo_estado == "aprovado":
            store.atualizar_mensagem(mensagem["id"], estado="aprovada")
        elif novo_estado == "editado" and dados is not None:
            alteracoes: dict = {"estado": "aprovada"}
            if dados.assunto is not None:
                alteracoes["assunto"] = dados.assunto
            if dados.corpo is not None:
                alteracoes["corpo"] = dados.corpo
            store.atualizar_mensagem(mensagem["id"], **alteracoes)
        elif novo_estado == "descartado":
            store.atualizar_mensagem(mensagem["id"], estado="descartada")
        elif novo_estado == "reagendado":
            store.atualizar_mensagem(mensagem["id"], estado="reagendada")
        store.registrar_evento(
            mensagem["lead_id"], "aprovacao",
            f"Mensagem {mensagem['id']} ({mensagem['tipo']}): {novo_estado}.")
    return atualizado


@router.post("/aprovacoes/{aprovacao_id}/aprovar")
def aprovar(aprovacao_id: int, dados: DecisaoAprovacao | None = None):
    return _decidir_aprovacao(aprovacao_id, "aprovado", dados)


@router.post("/aprovacoes/{aprovacao_id}/editar")
def editar(aprovacao_id: int, dados: DecisaoAprovacao):
    if dados.corpo is None and dados.assunto is None:
        raise HTTPException(
            status_code=400,
            detail="Para editar, envie 'corpo' e/ou 'assunto' com o novo texto.")
    return _decidir_aprovacao(aprovacao_id, "editado", dados)


@router.post("/aprovacoes/{aprovacao_id}/descartar")
def descartar(aprovacao_id: int, dados: DecisaoAprovacao | None = None):
    return _decidir_aprovacao(aprovacao_id, "descartado", dados)


@router.post("/aprovacoes/{aprovacao_id}/reagendar")
def reagendar(aprovacao_id: int, dados: DecisaoAprovacao):
    if not dados.reagendar_para:
        raise HTTPException(
            status_code=400,
            detail="Para reagendar, envie 'reagendar_para' com a data (ex.: 2026-12-10).")
    return _decidir_aprovacao(aprovacao_id, "reagendado", dados)


# ---------------------------------------------------------------- envio (simulado no MVP)

@router.post("/mensagens/{mensagem_id}/enviar")
def enviar(mensagem_id: int):
    return envio.enviar_mensagem(mensagem_id)


@router.get("/mensagens/{mensagem_id}")
def detalhe_mensagem(mensagem_id: int):
    mensagem = store.buscar_mensagem(mensagem_id)
    if mensagem is None:
        raise _nao_encontrado("Mensagem", mensagem_id)
    return {**mensagem,
            "aprovacao": store.buscar_aprovacao_por_mensagem(mensagem_id)}


# ---------------------------------------------------------------- bloqueios

@router.post("/bloqueios", status_code=201)
def criar_bloqueio(bloqueio: NovoBloqueio):
    return store.bloquear(bloqueio.valor, bloqueio.tipo, bloqueio.motivo)


@router.get("/bloqueios")
def listar_bloqueios():
    return store.listar_bloqueios()


# ---------------------------------------------------------------- métricas

@router.get("/metricas")
def metricas():
    funil = crm.resumo_funil()
    mensagens = store.listar_mensagens()
    por_estado: dict = {}
    for mensagem in mensagens:
        por_estado[mensagem["estado"]] = por_estado.get(mensagem["estado"], 0) + 1
    aprovacoes = store.listar_aprovacoes()
    por_aprovacao: dict = {}
    for aprovacao in aprovacoes:
        por_aprovacao[aprovacao["estado"]] = por_aprovacao.get(aprovacao["estado"], 0) + 1
    return {
        "funil": funil,
        "mensagens_por_estado": por_estado,
        "aprovacoes_por_estado": por_aprovacao,
        "total_mensagens": len(mensagens),
        "total_aprovacoes": len(aprovacoes),
        "envios_registrados": len(store.listar_envios()),
    }
