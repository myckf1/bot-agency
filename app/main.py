"""Bot Agency — API REST + dashboard web.

Endpoints:
- GET  /                -> dashboard (HTML)
- GET  /api/saude       -> saúde da API
- GET  /bots            -> lista de bots (papel, prioridade, status)
- GET  /bots/{nome}     -> detalhe do bot: resultados e histórico de execuções
- POST /bots            -> cadastra bot de uma classe conhecida
- DELETE /bots/{nome}   -> remove um bot
- POST /bots/{nome}/ativar | /desativar
- GET  /pedidos         -> pedidos registrados pelo bot marketplace
- POST /tasks           -> cria tarefa na fila (processa em background)
- GET  /tasks           -> lista tarefas (filtro ?estado=)
- GET  /tasks/{id}      -> detalhe da tarefa (com subtarefas e decisões)
- POST /tasks/{id}/repetir | /cancelar
- POST /tasks/{id}/aprovar | /rejeitar -> decide a aprovação pendente
- GET  /aprovacoes      -> fila de aprovação humana (filtro ?estado=)
- GET  /logs            -> logs de execução (?tarefa_id=)
- SDR (prefixo /sdr): ICPs, leads, pontuação, copy, campanhas,
  aprovações, envio (simulado no MVP), bloqueios, métricas e CSV.
- Central de Atendimento (prefixo /central): caixa de entrada unificada
  (WhatsApp, Instagram, Facebook, Telegram, webchat), fluxos
  conversacionais, base de conhecimento, transferência humana, aprovação
  de mensagem sensível, LGPD (opt-out, bloqueio, exclusão) e métricas.
  O envio é simulado no MVP — nada sai de verdade.

Nada aqui exige credencial: os bots usam só dados locais e páginas
públicas. O bot de redes sociais nunca publica sem aprovação humana.
O SDR nunca envia sem aprovação humana explícita (e o envio é
simulado enquanto não houver credencial configurada).
"""

import os
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import registry, store
from app.central import store as central_store
from app.central.router import router as central_router
from app.orchestrator import Orquestrador
from app.sdr import store as sdr_store
from app.sdr.router import router as sdr_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init_db()
    sdr_store.init_sdr_db()
    central_store.init_central_db()
    registry.sincronizar_bots()
    yield


app = FastAPI(title="Bot Agency", version="1.2.0", lifespan=lifespan)
app.include_router(sdr_router)
app.include_router(central_router)
orquestrador = Orquestrador()


class NovaTarefa(BaseModel):
    titulo: str = Field(..., min_length=1)
    capacidade: str = Field(..., min_length=1)
    descricao: str = ""
    entrada: dict = {}


class NovoBot(BaseModel):
    nome: str = Field(..., min_length=1)
    descricao: str = ""
    capacidades: list[str] = []
    ativo: bool = True
    papel: str = ""
    prioridade: int = 5
    skills: list[str] = []


class DecisaoAprovacao(BaseModel):
    decidido_por: str = ""
    motivo: str = ""


@app.get("/", include_in_schema=False)
def dashboard():
    caminho = os.path.join(os.path.dirname(__file__), "static", "index.html")
    return FileResponse(caminho, media_type="text/html")


@app.get("/api/saude")
def saude():
    return {"status": "ok", "servico": "bot-agency", "versao": "1.2.0"}


# ---------------------------------------------------------------- bots

@app.get("/bots")
def listar_bots():
    return store.listar_bots()


@app.get("/bots/{nome}")
def detalhe_bot(nome: str):
    """Bot com papel, prioridade, status, resultados e histórico."""
    bot = store.buscar_bot(nome)
    if bot is None:
        raise HTTPException(status_code=404, detail=f"Bot '{nome}' não encontrado")
    tarefas = [t for t in store.listar_tarefas(limite=1000) if t.get("bot_id") == nome]
    concluidas = [t for t in tarefas if t["estado"] == "concluída"]
    falhadas = [t for t in tarefas if t["estado"] == "falhou"]
    ultimos_resultados = [
        {"tarefa_id": t["id"], "titulo": t["titulo"], "estado": t["estado"],
         "resultado": (t.get("resultado") or {}).get("resumo") if t.get("resultado") else None,
         "atualizado_em": t["atualizado_em"]}
        for t in tarefas[:10]
    ]
    return {
        **bot,
        "resultados": {
            "total_execucoes": len(tarefas),
            "concluidas": len(concluidas),
            "falhadas": len(falhadas),
            "pendentes": len([t for t in tarefas if t["estado"] in ("pendente", "em_execução")]),
        },
        "historico": ultimos_resultados,
    }


@app.get("/pedidos")
def listar_pedidos():
    return store.listar_pedidos()


@app.post("/bots", status_code=201)
def cadastrar_bot(bot: NovoBot):
    if bot.nome not in registry.CLASSES_DISPONIVEIS:
        raise HTTPException(
            status_code=400,
            detail=f"Classe de bot desconhecida: '{bot.nome}'. "
            f"Classes disponíveis: {sorted(registry.CLASSES_DISPONIVEIS)}",
        )
    if store.buscar_bot(bot.nome):
        raise HTTPException(status_code=409, detail=f"Bot '{bot.nome}' já existe")
    criado = store.salvar_bot(
        bot.nome, bot.descricao, bot.capacidades, bot.ativo, bot.papel, bot.prioridade, bot.skills
    )
    store.registrar_log(None, "info", f"Bot '{bot.nome}' cadastrado")
    return criado


@app.delete("/bots/{nome}")
def remover_bot(nome: str):
    if not store.remover_bot(nome):
        raise HTTPException(status_code=404, detail=f"Bot '{nome}' não encontrado")
    store.registrar_log(None, "info", f"Bot '{nome}' removido")
    return {"removido": nome}


@app.post("/bots/{nome}/ativar")
def ativar_bot(nome: str):
    bot = store.definir_bot_ativo(nome, True)
    if bot is None:
        raise HTTPException(status_code=404, detail=f"Bot '{nome}' não encontrado")
    return bot


@app.post("/bots/{nome}/desativar")
def desativar_bot(nome: str):
    bot = store.definir_bot_ativo(nome, False)
    if bot is None:
        raise HTTPException(status_code=404, detail=f"Bot '{nome}' não encontrado")
    return bot


# ---------------------------------------------------------------- tarefas

@app.post("/tasks", status_code=201)
def criar_tarefa(tarefa: NovaTarefa, background: BackgroundTasks):
    criada = orquestrador.criar_tarefa(
        titulo=tarefa.titulo,
        capacidade=tarefa.capacidade,
        descricao=tarefa.descricao,
        entrada=tarefa.entrada,
    )
    background.add_task(orquestrador.processar_tarefa, criada["id"])
    return criada


@app.get("/tasks")
def listar_tarefas(estado: str | None = None):
    return store.listar_tarefas(estado=estado)


@app.get("/tasks/{tarefa_id}")
def detalhe_tarefa(tarefa_id: int):
    tarefa = store.buscar_tarefa(tarefa_id)
    if tarefa is None:
        raise HTTPException(status_code=404, detail=f"Tarefa {tarefa_id} não encontrada")
    return {
        **tarefa,
        "subtarefas": store.listar_subtarefas(tarefa_id),
        "decisoes": store.listar_decisoes(tarefa_id),
    }


@app.post("/tasks/{tarefa_id}/aprovar")
def aprovar_tarefa(tarefa_id: int, dados: DecisaoAprovacao | None = None):
    """Aprova a aprovação pendente e retoma a tarefa (não publica nada)."""
    if store.buscar_tarefa(tarefa_id) is None:
        raise HTTPException(status_code=404, detail=f"Tarefa {tarefa_id} não encontrada")
    try:
        return orquestrador.aprovar_tarefa(tarefa_id, (dados or DecisaoAprovacao()).decidido_por)
    except ValueError as erro:
        raise HTTPException(status_code=400, detail=str(erro))


@app.post("/tasks/{tarefa_id}/rejeitar")
def rejeitar_tarefa(tarefa_id: int, dados: DecisaoAprovacao | None = None):
    """Rejeita a aprovação pendente e cancela a tarefa."""
    if store.buscar_tarefa(tarefa_id) is None:
        raise HTTPException(status_code=404, detail=f"Tarefa {tarefa_id} não encontrada")
    dados = dados or DecisaoAprovacao()
    try:
        return orquestrador.rejeitar_tarefa(tarefa_id, dados.motivo, dados.decidido_por)
    except ValueError as erro:
        raise HTTPException(status_code=400, detail=str(erro))


@app.get("/aprovacoes")
def listar_aprovacoes(estado: str | None = None):
    return store.listar_aprovacoes(estado=estado)


@app.post("/tasks/{tarefa_id}/repetir")
def repetir_tarefa(tarefa_id: int, background: BackgroundTasks):
    try:
        tarefa = orquestrador.repetir_tarefa(tarefa_id)
    except ValueError as erro:
        raise HTTPException(status_code=400, detail=str(erro))
    background.add_task(orquestrador.processar_tarefa, tarefa_id)
    return tarefa


@app.post("/tasks/{tarefa_id}/cancelar")
def cancelar_tarefa(tarefa_id: int):
    try:
        return orquestrador.cancelar_tarefa(tarefa_id)
    except ValueError as erro:
        raise HTTPException(status_code=400, detail=str(erro))


# ---------------------------------------------------------------- logs

@app.get("/logs")
def listar_logs(tarefa_id: int | None = None):
    return store.listar_logs(tarefa_id=tarefa_id)
