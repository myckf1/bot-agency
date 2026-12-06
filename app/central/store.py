"""Persistência da Central de Atendimento em SQLite.

Reaproveita o MESMO banco da agência (variável BOT_AGENCY_DB, ver
app/store.py): só adiciona tabelas com prefixo `central_`. Nada de
Postgres/Redis no MVP — ficam como opção futura documentada.

Tabelas:
- central_canais: canais de entrada (um por plataforma, com adaptador).
- central_contatos: quem fala com a agência (visitante/lead/cliente),
  com opt-out e bloqueio (LGPD) e vínculo opcional com lead do SDR.
- central_conversas: a conversa de um contato num canal, com status,
  prioridade, fila e responsável.
- central_mensagens: histórico completo da conversa (entrada e saída),
  com origem (fluxo/ia/humano) e marcação de sensível.
- central_fluxos: fluxos conversacionais (blocos em JSON, grafo).
- central_eventos: log de tudo que aconteceu na conversa.
- central_base_conhecimento: documentos da base (RAG local).
- central_config: configuração chave/valor (horário, limites).
- central_aprovacoes: aprovação humana de mensagem sensível/comercial.
- central_bloqueios: lista de bloqueio por canal + identificador.
- central_envios: registro de cada decisão de envio (ou não-envio).
"""

import json
import os
import sqlite3
from datetime import datetime, timezone

from app.store import caminho_banco


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _conectar():
    caminho = caminho_banco()
    pasta = os.path.dirname(caminho)
    if pasta:
        os.makedirs(pasta, exist_ok=True)
    conexao = sqlite3.connect(caminho)
    conexao.row_factory = sqlite3.Row
    return conexao


def init_central_db() -> None:
    """Cria as tabelas da Central se ainda não existirem."""
    with _conectar() as conexao:
        conexao.executescript(
            """
            CREATE TABLE IF NOT EXISTS central_canais (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                tipo TEXT NOT NULL,
                adaptador TEXT NOT NULL DEFAULT 'mock',
                ativo INTEGER NOT NULL DEFAULT 1,
                config TEXT NOT NULL DEFAULT '{}',
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS central_contatos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                canal_id INTEGER NOT NULL,
                identificador TEXT NOT NULL,
                nome TEXT NOT NULL DEFAULT '',
                tipo TEXT NOT NULL DEFAULT 'visitante',
                telefone TEXT NOT NULL DEFAULT '',
                email TEXT NOT NULL DEFAULT '',
                lead_id INTEGER,
                opt_out INTEGER NOT NULL DEFAULT 0,
                bloqueado INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL,
                UNIQUE(canal_id, identificador)
            );
            CREATE TABLE IF NOT EXISTS central_conversas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                canal_id INTEGER NOT NULL,
                contato_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'aberta',
                prioridade TEXT NOT NULL DEFAULT 'media',
                fila TEXT NOT NULL DEFAULT 'geral',
                responsavel TEXT NOT NULL DEFAULT '',
                fluxo_id INTEGER,
                fluxo_bloco TEXT NOT NULL DEFAULT '',
                variaveis TEXT NOT NULL DEFAULT '{}',
                respostas_automaticas INTEGER NOT NULL DEFAULT 0,
                primeira_resposta_em TEXT,
                ultima_mensagem_em TEXT,
                motivo_transferencia TEXT NOT NULL DEFAULT '',
                criado_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS central_mensagens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversa_id INTEGER NOT NULL,
                direcao TEXT NOT NULL,
                remetente TEXT NOT NULL,
                texto TEXT NOT NULL,
                origem TEXT NOT NULL DEFAULT '',
                sensivel INTEGER NOT NULL DEFAULT 0,
                estado TEXT NOT NULL DEFAULT 'enviada',
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS central_fluxos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                descricao TEXT NOT NULL DEFAULT '',
                ativo INTEGER NOT NULL DEFAULT 1,
                blocos TEXT NOT NULL DEFAULT '[]',
                criado_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS central_eventos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversa_id INTEGER,
                tipo TEXT NOT NULL,
                detalhe TEXT NOT NULL DEFAULT '',
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS central_base_conhecimento (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                conteudo TEXT NOT NULL,
                fonte TEXT NOT NULL DEFAULT '',
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS central_config (
                chave TEXT PRIMARY KEY,
                valor TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS central_aprovacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversa_id INTEGER NOT NULL,
                texto TEXT NOT NULL,
                motivo_sensivel TEXT NOT NULL DEFAULT '',
                estado TEXT NOT NULL DEFAULT 'pendente',
                decidido_por TEXT NOT NULL DEFAULT '',
                decidido_em TEXT,
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS central_bloqueios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                canal TEXT NOT NULL,
                identificador TEXT NOT NULL,
                motivo TEXT NOT NULL DEFAULT '',
                criado_em TEXT NOT NULL,
                UNIQUE(canal, identificador)
            );
            CREATE TABLE IF NOT EXISTS central_envios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversa_id INTEGER,
                aprovacao_id INTEGER,
                resultado TEXT NOT NULL,
                detalhe TEXT NOT NULL DEFAULT '',
                criado_em TEXT NOT NULL
            );
            """
        )
    _semear_exemplos()


def _semear_exemplos() -> None:
    """Na primeira inicialização (tabelas vazias), carrega o fluxo de
    exemplo e os documentos de exemplo de app/central/data/. São só
    exemplos — dá para apagar pela API (DELETE /central/fluxos/{id}
    e DELETE /central/base/{id})."""
    pasta_dados = os.path.join(os.path.dirname(__file__), "data")
    with _conectar() as conexao:
        vazio_fluxos = conexao.execute(
            "SELECT COUNT(*) AS total FROM central_fluxos").fetchone()["total"] == 0
        vazio_base = conexao.execute(
            "SELECT COUNT(*) AS total FROM central_base_conhecimento").fetchone()["total"] == 0
    agora = _agora()
    if vazio_fluxos:
        caminho = os.path.join(pasta_dados, "fluxo_boas_vindas.json")
        if os.path.exists(caminho):
            with open(caminho, encoding="utf-8") as arquivo:
                fluxo = json.load(arquivo)
            with _conectar() as conexao:
                conexao.execute(
                    "INSERT INTO central_fluxos (nome, descricao, ativo, blocos,"
                    " criado_em, atualizado_em) VALUES (?, ?, 1, ?, ?, ?)",
                    (fluxo["nome"], fluxo.get("descricao", ""),
                     json.dumps(fluxo["blocos"], ensure_ascii=False), agora, agora))
    if vazio_base:
        caminho = os.path.join(pasta_dados, "base_exemplo.json")
        if os.path.exists(caminho):
            with open(caminho, encoding="utf-8") as arquivo:
                documentos = json.load(arquivo)
            with _conectar() as conexao:
                for documento in documentos:
                    conexao.execute(
                        "INSERT INTO central_base_conhecimento (titulo, conteudo,"
                        " fonte, criado_em) VALUES (?, ?, ?, ?)",
                        (documento["titulo"], documento["conteudo"],
                         documento.get("fonte", ""), agora))


def _garantir_tabelas() -> None:
    init_central_db()


# ---------------------------------------------------------------- canais

def criar_canal(nome: str, tipo: str, adaptador: str = "mock",
                config: dict | None = None) -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO central_canais (nome, tipo, adaptador, ativo, config, criado_em)"
            " VALUES (?, ?, ?, 1, ?, ?)",
            (nome, tipo, adaptador, json.dumps(config or {}, ensure_ascii=False), agora),
        )
        canal_id = cursor.lastrowid
    return buscar_canal(canal_id)


def buscar_canal(canal_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM central_canais WHERE id = ?", (canal_id,)).fetchone()
    return _canal_para_dict(linha) if linha else None


def buscar_canal_por_tipo(tipo: str):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM central_canais WHERE tipo = ? ORDER BY id LIMIT 1",
            (tipo,)).fetchone()
    return _canal_para_dict(linha) if linha else None


def listar_canais(somente_ativos: bool = False) -> list:
    _garantir_tabelas()
    sql = "SELECT * FROM central_canais"
    if somente_ativos:
        sql += " WHERE ativo = 1"
    sql += " ORDER BY id"
    with _conectar() as conexao:
        linhas = conexao.execute(sql).fetchall()
    return [_canal_para_dict(linha) for linha in linhas]


def atualizar_canal(canal_id: int, **campos) -> dict | None:
    permitidos = {"nome", "adaptador", "ativo", "config"}
    alteracoes = {k: v for k, v in campos.items() if k in permitidos}
    if not alteracoes:
        return buscar_canal(canal_id)
    if "config" in alteracoes:
        alteracoes["config"] = json.dumps(alteracoes["config"], ensure_ascii=False)
    if "ativo" in alteracoes:
        alteracoes["ativo"] = int(bool(alteracoes["ativo"]))
    partes = ", ".join(f"{campo} = ?" for campo in alteracoes)
    with _conectar() as conexao:
        conexao.execute(
            f"UPDATE central_canais SET {partes} WHERE id = ?",
            (*alteracoes.values(), canal_id),
        )
    return buscar_canal(canal_id)


def _canal_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "nome": linha["nome"],
        "tipo": linha["tipo"],
        "adaptador": linha["adaptador"],
        "ativo": bool(linha["ativo"]),
        "config": json.loads(linha["config"] or "{}"),
        "criado_em": linha["criado_em"],
    }


# ---------------------------------------------------------------- contatos

def criar_contato(canal_id: int, identificador: str, nome: str = "",
                  tipo: str = "visitante", telefone: str = "",
                  email: str = "", lead_id: int | None = None) -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO central_contatos (canal_id, identificador, nome, tipo,"
            " telefone, email, lead_id, opt_out, bloqueado, criado_em, atualizado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)",
            (canal_id, identificador, nome, tipo, telefone, email, lead_id, agora, agora),
        )
        contato_id = cursor.lastrowid
    return buscar_contato(contato_id)


def buscar_contato(contato_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM central_contatos WHERE id = ?", (contato_id,)).fetchone()
    return _contato_para_dict(linha) if linha else None


def buscar_contato_por_identificador(canal_id: int, identificador: str):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM central_contatos WHERE canal_id = ? AND identificador = ?",
            (canal_id, identificador)).fetchone()
    return _contato_para_dict(linha) if linha else None


def buscar_contato_por_email(email: str):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM central_contatos WHERE email = ? AND email != ''"
            " ORDER BY id LIMIT 1", (email.strip().lower(),)).fetchone()
    return _contato_para_dict(linha) if linha else None


def listar_contatos(canal_id: int | None = None) -> list:
    _garantir_tabelas()
    sql = "SELECT * FROM central_contatos"
    params: list = []
    if canal_id is not None:
        sql += " WHERE canal_id = ?"
        params.append(canal_id)
    sql += " ORDER BY id"
    with _conectar() as conexao:
        linhas = conexao.execute(sql, params).fetchall()
    return [_contato_para_dict(linha) for linha in linhas]


def atualizar_contato(contato_id: int, **campos) -> dict | None:
    permitidos = {"nome", "tipo", "telefone", "email", "lead_id", "opt_out", "bloqueado"}
    alteracoes = {k: v for k, v in campos.items() if k in permitidos}
    if not alteracoes:
        return buscar_contato(contato_id)
    for booleano in ("opt_out", "bloqueado"):
        if booleano in alteracoes:
            alteracoes[booleano] = int(bool(alteracoes[booleano]))
    alteracoes["atualizado_em"] = _agora()
    partes = ", ".join(f"{campo} = ?" for campo in alteracoes)
    with _conectar() as conexao:
        conexao.execute(
            f"UPDATE central_contatos SET {partes} WHERE id = ?",
            (*alteracoes.values(), contato_id),
        )
    return buscar_contato(contato_id)


def excluir_contato_dados(contato_id: int) -> dict | None:
    """LGPD — exclusão: apaga os dados pessoais do contato e anonimiza
    o que fica (o histórico de mensagens vira '[excluído]' e o nome some).
    A conversa e as métricas continuam existindo, sem identificar ninguém."""
    _garantir_tabelas()
    contato = buscar_contato(contato_id)
    if contato is None:
        return None
    agora = _agora()
    with _conectar() as conexao:
        conexao.execute(
            "UPDATE central_contatos SET nome = '', telefone = '', email = '',"
            " identificador = ?, opt_out = 1, bloqueado = 1, atualizado_em = ?"
            " WHERE id = ?",
            (f"excluido-{contato_id}", agora, contato_id),
        )
        conversas = conexao.execute(
            "SELECT id FROM central_conversas WHERE contato_id = ?",
            (contato_id,)).fetchall()
        for (conversa_id,) in conversas:
            conexao.execute(
                "UPDATE central_mensagens SET texto = '[mensagem excluída (LGPD)]'"
                " WHERE conversa_id = ? AND direcao = 'entrada'",
                (conversa_id,),
            )
            conexao.execute(
                "INSERT INTO central_eventos (conversa_id, tipo, detalhe, criado_em)"
                " VALUES (?, 'exclusao_lgpd', 'Dados pessoais do contato excluídos a pedido.', ?)",
                (conversa_id, agora),
            )
    return buscar_contato(contato_id)


def _contato_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "canal_id": linha["canal_id"],
        "identificador": linha["identificador"],
        "nome": linha["nome"],
        "tipo": linha["tipo"],
        "telefone": linha["telefone"],
        "email": linha["email"],
        "lead_id": linha["lead_id"],
        "opt_out": bool(linha["opt_out"]),
        "bloqueado": bool(linha["bloqueado"]),
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


# ---------------------------------------------------------------- conversas

def criar_conversa(canal_id: int, contato_id: int, fila: str = "geral",
                   prioridade: str = "media") -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO central_conversas (canal_id, contato_id, status,"
            " prioridade, fila, criado_em, atualizado_em)"
            " VALUES (?, ?, 'aberta', ?, ?, ?, ?)",
            (canal_id, contato_id, prioridade, fila, agora, agora),
        )
        conversa_id = cursor.lastrowid
    return buscar_conversa(conversa_id)


def buscar_conversa(conversa_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM central_conversas WHERE id = ?", (conversa_id,)).fetchone()
    return _conversa_para_dict(linha) if linha else None


def buscar_conversa_aberta(canal_id: int, contato_id: int):
    """A conversa ativa do contato (qualquer status que não seja resolvida)."""
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM central_conversas WHERE canal_id = ? AND contato_id = ?"
            " AND status != 'resolvida' ORDER BY id DESC LIMIT 1",
            (canal_id, contato_id)).fetchone()
    return _conversa_para_dict(linha) if linha else None


def listar_conversas(status: str | None = None, canal_id: int | None = None,
                     fila: str | None = None, prioridade: str | None = None,
                     limite: int = 100) -> list:
    _garantir_tabelas()
    sql = "SELECT * FROM central_conversas"
    condicoes, params = [], []
    if status:
        condicoes.append("status = ?")
        params.append(status)
    if canal_id is not None:
        condicoes.append("canal_id = ?")
        params.append(canal_id)
    if fila:
        condicoes.append("fila = ?")
        params.append(fila)
    if prioridade:
        condicoes.append("prioridade = ?")
        params.append(prioridade)
    if condicoes:
        sql += " WHERE " + " AND ".join(condicoes)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limite)
    with _conectar() as conexao:
        linhas = conexao.execute(sql, params).fetchall()
    return [_conversa_para_dict(linha) for linha in linhas]


def atualizar_conversa(conversa_id: int, **campos) -> dict | None:
    permitidos = {
        "status", "prioridade", "fila", "responsavel", "fluxo_id",
        "fluxo_bloco", "variaveis", "respostas_automaticas",
        "primeira_resposta_em", "ultima_mensagem_em", "motivo_transferencia",
    }
    alteracoes = {k: v for k, v in campos.items() if k in permitidos}
    if not alteracoes:
        return buscar_conversa(conversa_id)
    if "variaveis" in alteracoes and alteracoes["variaveis"] is not None:
        alteracoes["variaveis"] = json.dumps(alteracoes["variaveis"], ensure_ascii=False)
    alteracoes["atualizado_em"] = _agora()
    partes = ", ".join(f"{campo} = ?" for campo in alteracoes)
    with _conectar() as conexao:
        conexao.execute(
            f"UPDATE central_conversas SET {partes} WHERE id = ?",
            (*alteracoes.values(), conversa_id),
        )
    return buscar_conversa(conversa_id)


def _conversa_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "canal_id": linha["canal_id"],
        "contato_id": linha["contato_id"],
        "status": linha["status"],
        "prioridade": linha["prioridade"],
        "fila": linha["fila"],
        "responsavel": linha["responsavel"],
        "fluxo_id": linha["fluxo_id"],
        "fluxo_bloco": linha["fluxo_bloco"],
        "variaveis": json.loads(linha["variaveis"] or "{}"),
        "respostas_automaticas": linha["respostas_automaticas"],
        "primeira_resposta_em": linha["primeira_resposta_em"],
        "ultima_mensagem_em": linha["ultima_mensagem_em"],
        "motivo_transferencia": linha["motivo_transferencia"],
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


# ---------------------------------------------------------------- mensagens

def criar_mensagem(conversa_id: int, direcao: str, remetente: str, texto: str,
                   origem: str = "", sensivel: bool = False,
                   estado: str = "enviada") -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO central_mensagens (conversa_id, direcao, remetente,"
            " texto, origem, sensivel, estado, criado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (conversa_id, direcao, remetente, texto, origem, int(bool(sensivel)), estado, agora),
        )
        mensagem_id = cursor.lastrowid
        conexao.execute(
            "UPDATE central_conversas SET ultima_mensagem_em = ? WHERE id = ?",
            (agora, conversa_id),
        )
    return buscar_mensagem(mensagem_id)


def buscar_mensagem(mensagem_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM central_mensagens WHERE id = ?", (mensagem_id,)).fetchone()
    return _mensagem_para_dict(linha) if linha else None


def listar_mensagens(conversa_id: int, limite: int | None = None) -> list:
    """Histórico completo da conversa, na ordem. Com `limite`, devolve só
    as N mensagens mais recentes (memória limitada do motor)."""
    _garantir_tabelas()
    if limite is not None:
        sql = ("SELECT * FROM (SELECT * FROM central_mensagens"
               " WHERE conversa_id = ? ORDER BY id DESC LIMIT ?)"
               " ORDER BY id")
        params = (conversa_id, limite)
    else:
        sql = "SELECT * FROM central_mensagens WHERE conversa_id = ? ORDER BY id"
        params = (conversa_id,)
    with _conectar() as conexao:
        linhas = conexao.execute(sql, params).fetchall()
    return [_mensagem_para_dict(linha) for linha in linhas]


def atualizar_mensagem(mensagem_id: int, **campos) -> dict | None:
    permitidos = {"texto", "estado", "sensivel"}
    alteracoes = {k: v for k, v in campos.items() if k in permitidos}
    if not alteracoes:
        return buscar_mensagem(mensagem_id)
    if "sensivel" in alteracoes:
        alteracoes["sensivel"] = int(bool(alteracoes["sensivel"]))
    partes = ", ".join(f"{campo} = ?" for campo in alteracoes)
    with _conectar() as conexao:
        conexao.execute(
            f"UPDATE central_mensagens SET {partes} WHERE id = ?",
            (*alteracoes.values(), mensagem_id),
        )
    return buscar_mensagem(mensagem_id)


def _mensagem_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "conversa_id": linha["conversa_id"],
        "direcao": linha["direcao"],
        "remetente": linha["remetente"],
        "texto": linha["texto"],
        "origem": linha["origem"],
        "sensivel": bool(linha["sensivel"]),
        "estado": linha["estado"],
        "criado_em": linha["criado_em"],
    }


# ---------------------------------------------------------------- fluxos

def criar_fluxo(nome: str, descricao: str = "", blocos: list | None = None) -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO central_fluxos (nome, descricao, ativo, blocos, criado_em, atualizado_em)"
            " VALUES (?, ?, 1, ?, ?, ?)",
            (nome, descricao, json.dumps(blocos or [], ensure_ascii=False), agora, agora),
        )
        fluxo_id = cursor.lastrowid
    return buscar_fluxo(fluxo_id)


def buscar_fluxo(fluxo_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM central_fluxos WHERE id = ?", (fluxo_id,)).fetchone()
    return _fluxo_para_dict(linha) if linha else None


def listar_fluxos(somente_ativos: bool = False) -> list:
    _garantir_tabelas()
    sql = "SELECT * FROM central_fluxos"
    if somente_ativos:
        sql += " WHERE ativo = 1"
    sql += " ORDER BY id"
    with _conectar() as conexao:
        linhas = conexao.execute(sql).fetchall()
    return [_fluxo_para_dict(linha) for linha in linhas]


def atualizar_fluxo(fluxo_id: int, **campos) -> dict | None:
    permitidos = {"nome", "descricao", "ativo", "blocos"}
    alteracoes = {k: v for k, v in campos.items() if k in permitidos}
    if not alteracoes:
        return buscar_fluxo(fluxo_id)
    if "blocos" in alteracoes:
        alteracoes["blocos"] = json.dumps(alteracoes["blocos"], ensure_ascii=False)
    if "ativo" in alteracoes:
        alteracoes["ativo"] = int(bool(alteracoes["ativo"]))
    alteracoes["atualizado_em"] = _agora()
    partes = ", ".join(f"{campo} = ?" for campo in alteracoes)
    with _conectar() as conexao:
        conexao.execute(
            f"UPDATE central_fluxos SET {partes} WHERE id = ?",
            (*alteracoes.values(), fluxo_id),
        )
    return buscar_fluxo(fluxo_id)


def remover_fluxo(fluxo_id: int) -> bool:
    _garantir_tabelas()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "DELETE FROM central_fluxos WHERE id = ?", (fluxo_id,))
        return cursor.rowcount > 0


def _fluxo_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "nome": linha["nome"],
        "descricao": linha["descricao"],
        "ativo": bool(linha["ativo"]),
        "blocos": json.loads(linha["blocos"] or "[]"),
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


# ---------------------------------------------------------------- eventos (logs da central)

def registrar_evento(conversa_id: int | None, tipo: str, detalhe: str = "") -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO central_eventos (conversa_id, tipo, detalhe, criado_em)"
            " VALUES (?, ?, ?, ?)",
            (conversa_id, tipo, detalhe, agora),
        )
        evento_id = cursor.lastrowid
        linha = conexao.execute(
            "SELECT * FROM central_eventos WHERE id = ?", (evento_id,)).fetchone()
    return dict(linha)


def listar_eventos(conversa_id: int | None = None, limite: int = 200) -> list:
    _garantir_tabelas()
    if conversa_id is not None:
        sql = "SELECT * FROM central_eventos WHERE conversa_id = ? ORDER BY id DESC LIMIT ?"
        params = (conversa_id, limite)
    else:
        sql = "SELECT * FROM central_eventos ORDER BY id DESC LIMIT ?"
        params = (limite,)
    with _conectar() as conexao:
        linhas = conexao.execute(sql, params).fetchall()
    return [dict(linha) for linha in linhas]


# ---------------------------------------------------------------- base de conhecimento (RAG local)

def criar_documento(titulo: str, conteudo: str, fonte: str = "") -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO central_base_conhecimento (titulo, conteudo, fonte, criado_em)"
            " VALUES (?, ?, ?, ?)",
            (titulo, conteudo, fonte, agora),
        )
        doc_id = cursor.lastrowid
    return buscar_documento(doc_id)


def buscar_documento(doc_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM central_base_conhecimento WHERE id = ?", (doc_id,)).fetchone()
    return dict(linha) if linha else None


def listar_documentos() -> list:
    _garantir_tabelas()
    with _conectar() as conexao:
        linhas = conexao.execute(
            "SELECT * FROM central_base_conhecimento ORDER BY id").fetchall()
    return [dict(linha) for linha in linhas]


def remover_documento(doc_id: int) -> bool:
    _garantir_tabelas()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "DELETE FROM central_base_conhecimento WHERE id = ?", (doc_id,))
        return cursor.rowcount > 0


# ---------------------------------------------------------------- configuração

def definir_config(chave: str, valor: str) -> None:
    _garantir_tabelas()
    with _conectar() as conexao:
        conexao.execute(
            "INSERT INTO central_config (chave, valor) VALUES (?, ?)"
            " ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (chave, valor),
        )


def buscar_config(chave: str, padrao: str = "") -> str:
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT valor FROM central_config WHERE chave = ?", (chave,)).fetchone()
    return linha["valor"] if linha else padrao


def listar_config() -> dict:
    _garantir_tabelas()
    with _conectar() as conexao:
        linhas = conexao.execute("SELECT chave, valor FROM central_config").fetchall()
    return {linha["chave"]: linha["valor"] for linha in linhas}


# ---------------------------------------------------------------- aprovações (mensagem sensível/comercial)

def criar_aprovacao(conversa_id: int, texto: str, motivo_sensivel: str = "") -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO central_aprovacoes (conversa_id, texto, motivo_sensivel,"
            " estado, criado_em) VALUES (?, ?, ?, 'pendente', ?)",
            (conversa_id, texto, motivo_sensivel, agora),
        )
        aprovacao_id = cursor.lastrowid
    return buscar_aprovacao(aprovacao_id)


def buscar_aprovacao(aprovacao_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM central_aprovacoes WHERE id = ?", (aprovacao_id,)).fetchone()
    return _aprovacao_para_dict(linha) if linha else None


def listar_aprovacoes(estado: str | None = None) -> list:
    _garantir_tabelas()
    sql = "SELECT * FROM central_aprovacoes"
    params: list = []
    if estado:
        sql += " WHERE estado = ?"
        params.append(estado)
    sql += " ORDER BY id DESC"
    with _conectar() as conexao:
        linhas = conexao.execute(sql, params).fetchall()
    return [_aprovacao_para_dict(linha) for linha in linhas]


def decidir_aprovacao(aprovacao_id: int, novo_estado: str,
                      decidido_por: str = "") -> dict | None:
    if novo_estado not in ("aprovada", "rejeitada"):
        raise ValueError(f"Estado de aprovação inválido: '{novo_estado}'")
    aprovacao = buscar_aprovacao(aprovacao_id)
    if aprovacao is None:
        return None
    if aprovacao["estado"] != "pendente":
        raise ValueError(f"Aprovação {aprovacao_id} já foi decidida ({aprovacao['estado']})")
    with _conectar() as conexao:
        conexao.execute(
            "UPDATE central_aprovacoes SET estado = ?, decidido_por = ?,"
            " decidido_em = ? WHERE id = ?",
            (novo_estado, decidido_por, _agora(), aprovacao_id),
        )
    return buscar_aprovacao(aprovacao_id)


def _aprovacao_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "conversa_id": linha["conversa_id"],
        "texto": linha["texto"],
        "motivo_sensivel": linha["motivo_sensivel"],
        "estado": linha["estado"],
        "decidido_por": linha["decidido_por"],
        "decidido_em": linha["decidido_em"],
        "criado_em": linha["criado_em"],
    }


# ---------------------------------------------------------------- bloqueios (opt-out por canal)

def bloquear(canal: str, identificador: str, motivo: str = "") -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        conexao.execute(
            "INSERT OR IGNORE INTO central_bloqueios (canal, identificador, motivo, criado_em)"
            " VALUES (?, ?, ?, ?)",
            (canal, identificador, motivo, agora),
        )
        linha = conexao.execute(
            "SELECT * FROM central_bloqueios WHERE canal = ? AND identificador = ?",
            (canal, identificador)).fetchone()
    return dict(linha)


def esta_bloqueado(canal: str, identificador: str) -> bool:
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT 1 FROM central_bloqueios WHERE canal = ? AND identificador = ? LIMIT 1",
            (canal, identificador)).fetchone()
    return linha is not None


def listar_bloqueios() -> list:
    _garantir_tabelas()
    with _conectar() as conexao:
        linhas = conexao.execute("SELECT * FROM central_bloqueios ORDER BY id").fetchall()
    return [dict(linha) for linha in linhas]


# ---------------------------------------------------------------- envios (registro de decisões)

def registrar_envio(conversa_id: int | None, aprovacao_id: int | None,
                    resultado: str, detalhe: str = "") -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO central_envios (conversa_id, aprovacao_id, resultado, detalhe, criado_em)"
            " VALUES (?, ?, ?, ?, ?)",
            (conversa_id, aprovacao_id, resultado, detalhe, agora),
        )
        envio_id = cursor.lastrowid
        linha = conexao.execute(
            "SELECT * FROM central_envios WHERE id = ?", (envio_id,)).fetchone()
    return dict(linha)


def listar_envios(limite: int = 100) -> list:
    _garantir_tabelas()
    with _conectar() as conexao:
        linhas = conexao.execute(
            "SELECT * FROM central_envios ORDER BY id DESC LIMIT ?", (limite,)).fetchall()
    return [dict(linha) for linha in linhas]
