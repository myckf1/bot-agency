"""Persistência da Bot Agency.

Tudo fica num SQLite local (tarefas, bots e logs). O caminho do banco vem
da variável de ambiente BOT_AGENCY_DB (padrão: data/bot-agency.db).
Nenhum dado sensível é guardado aqui: só títulos, estados e resultados
das tarefas.
"""

import json
import os
import sqlite3
from datetime import datetime, timezone


def caminho_banco() -> str:
    """Caminho do banco, lido a cada chamada para testes poderem trocar."""
    return os.environ.get("BOT_AGENCY_DB", "data/bot-agency.db")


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


def init_db() -> None:
    """Cria as tabelas se ainda não existirem (e migra bancos antigos)."""
    with _conectar() as conexao:
        conexao.executescript(
            """
            CREATE TABLE IF NOT EXISTS bots (
                nome TEXT PRIMARY KEY,
                descricao TEXT NOT NULL,
                capacidades TEXT NOT NULL,
                ativo INTEGER NOT NULL DEFAULT 1,
                papel TEXT NOT NULL DEFAULT '',
                prioridade INTEGER NOT NULL DEFAULT 5,
                skills TEXT NOT NULL DEFAULT '[]',
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tarefas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                descricao TEXT NOT NULL DEFAULT '',
                capacidade TEXT NOT NULL,
                bot_id TEXT,
                estado TEXT NOT NULL DEFAULT 'pendente',
                entrada TEXT NOT NULL DEFAULT '{}',
                resultado TEXT,
                erro TEXT,
                tentativas INTEGER NOT NULL DEFAULT 0,
                roteamento TEXT,
                criado_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tarefa_id INTEGER,
                nivel TEXT NOT NULL,
                mensagem TEXT NOT NULL,
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS pedidos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                numero TEXT NOT NULL UNIQUE,
                produto TEXT NOT NULL,
                quantidade INTEGER NOT NULL,
                preco_unitario REAL NOT NULL,
                total REAL NOT NULL,
                estado TEXT NOT NULL DEFAULT 'criado',
                criado_em TEXT NOT NULL
            );
            """
        )
        _migrar(conexao)


def _migrar(conexao) -> None:
    """Adiciona colunas novas a bancos criados por versões antigas."""
    colunas_bots = {linha[1] for linha in conexao.execute("PRAGMA table_info(bots)")}
    for coluna, definicao in (
        ("papel", "TEXT NOT NULL DEFAULT ''"),
        ("prioridade", "INTEGER NOT NULL DEFAULT 5"),
        ("skills", "TEXT NOT NULL DEFAULT '[]'"),
    ):
        if coluna not in colunas_bots:
            conexao.execute(f"ALTER TABLE bots ADD COLUMN {coluna} {definicao}")
    colunas_tarefas = {linha[1] for linha in conexao.execute("PRAGMA table_info(tarefas)")}
    if "roteamento" not in colunas_tarefas:
        conexao.execute("ALTER TABLE tarefas ADD COLUMN roteamento TEXT")


# ---------------------------------------------------------------- bots

def salvar_bot(
    nome: str,
    descricao: str,
    capacidades: list,
    ativo: bool = True,
    papel: str = "",
    prioridade: int = 5,
    skills: list | None = None,
) -> dict:
    with _conectar() as conexao:
        conexao.execute(
            "INSERT INTO bots (nome, descricao, capacidades, ativo, papel, prioridade, skills, criado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(nome) DO UPDATE SET descricao=excluded.descricao,"
            " capacidades=excluded.capacidades, papel=excluded.papel,"
            " prioridade=excluded.prioridade, skills=excluded.skills",
            (
                nome,
                descricao,
                json.dumps(capacidades, ensure_ascii=False),
                int(ativo),
                papel,
                prioridade,
                json.dumps(skills or [], ensure_ascii=False),
                _agora(),
            ),
        )
    return buscar_bot(nome)


def buscar_bot(nome: str):
    with _conectar() as conexao:
        linha = conexao.execute("SELECT * FROM bots WHERE nome = ?", (nome,)).fetchone()
    return _bot_para_dict(linha) if linha else None


def listar_bots(somente_ativos: bool = False) -> list:
    sql = "SELECT * FROM bots"
    if somente_ativos:
        sql += " WHERE ativo = 1"
    sql += " ORDER BY nome"
    with _conectar() as conexao:
        linhas = conexao.execute(sql).fetchall()
    return [_bot_para_dict(linha) for linha in linhas]


def remover_bot(nome: str) -> bool:
    with _conectar() as conexao:
        cursor = conexao.execute("DELETE FROM bots WHERE nome = ?", (nome,))
        return cursor.rowcount > 0


def definir_bot_ativo(nome: str, ativo: bool) -> dict | None:
    with _conectar() as conexao:
        conexao.execute("UPDATE bots SET ativo = ? WHERE nome = ?", (int(ativo), nome))
    return buscar_bot(nome)


def _bot_para_dict(linha) -> dict:
    return {
        "nome": linha["nome"],
        "descricao": linha["descricao"],
        "capacidades": json.loads(linha["capacidades"]),
        "ativo": bool(linha["ativo"]),
        "papel": linha["papel"] if "papel" in linha.keys() else "",
        "prioridade": linha["prioridade"] if "prioridade" in linha.keys() else 5,
        "skills": json.loads(linha["skills"]) if "skills" in linha.keys() and linha["skills"] else [],
        "criado_em": linha["criado_em"],
    }


# ---------------------------------------------------------------- tarefas

def criar_tarefa(titulo: str, descricao: str, capacidade: str, entrada: dict) -> dict:
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO tarefas (titulo, descricao, capacidade, estado, entrada,"
            " criado_em, atualizado_em) VALUES (?, ?, ?, 'pendente', ?, ?, ?)",
            (titulo, descricao, capacidade, json.dumps(entrada or {}, ensure_ascii=False), agora, agora),
        )
        tarefa_id = cursor.lastrowid
    return buscar_tarefa(tarefa_id)


def buscar_tarefa(tarefa_id: int):
    with _conectar() as conexao:
        linha = conexao.execute("SELECT * FROM tarefas WHERE id = ?", (tarefa_id,)).fetchone()
    return _tarefa_para_dict(linha) if linha else None


def listar_tarefas(estado: str | None = None, limite: int = 100) -> list:
    if estado:
        sql = "SELECT * FROM tarefas WHERE estado = ? ORDER BY id DESC LIMIT ?"
        params = (estado, limite)
    else:
        sql = "SELECT * FROM tarefas ORDER BY id DESC LIMIT ?"
        params = (limite,)
    with _conectar() as conexao:
        linhas = conexao.execute(sql, params).fetchall()
    return [_tarefa_para_dict(linha) for linha in linhas]


def atualizar_tarefa(tarefa_id: int, **campos) -> dict | None:
    permitidos = {"bot_id", "estado", "resultado", "erro", "tentativas", "roteamento"}
    alteracoes = {k: v for k, v in campos.items() if k in permitidos}
    if "resultado" in alteracoes and alteracoes["resultado"] is not None:
        alteracoes["resultado"] = json.dumps(alteracoes["resultado"], ensure_ascii=False)
    if "roteamento" in alteracoes and alteracoes["roteamento"] is not None:
        alteracoes["roteamento"] = json.dumps(alteracoes["roteamento"], ensure_ascii=False)
    if not alteracoes:
        return buscar_tarefa(tarefa_id)
    alteracoes["atualizado_em"] = _agora()
    partes = ", ".join(f"{campo} = ?" for campo in alteracoes)
    with _conectar() as conexao:
        conexao.execute(
            f"UPDATE tarefas SET {partes} WHERE id = ?",
            (*alteracoes.values(), tarefa_id),
        )
    return buscar_tarefa(tarefa_id)


def _tarefa_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "titulo": linha["titulo"],
        "descricao": linha["descricao"],
        "capacidade": linha["capacidade"],
        "bot_id": linha["bot_id"],
        "estado": linha["estado"],
        "entrada": json.loads(linha["entrada"] or "{}"),
        "resultado": json.loads(linha["resultado"]) if linha["resultado"] else None,
        "erro": linha["erro"],
        "tentativas": linha["tentativas"],
        "roteamento": json.loads(linha["roteamento"]) if linha["roteamento"] else None,
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


# ---------------------------------------------------------------- pedidos (bot marketplace)

def criar_pedido(numero: str, produto: str, quantidade: int, preco_unitario: float) -> dict:
    """Registra um pedido de exemplo (dados locais, sem integração real)."""
    total = round(quantidade * preco_unitario, 2)
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO pedidos (numero, produto, quantidade, preco_unitario, total, estado, criado_em)"
            " VALUES (?, ?, ?, ?, ?, 'criado', ?)",
            (numero, produto, quantidade, preco_unitario, total, agora),
        )
        pedido_id = cursor.lastrowid
    with _conectar() as conexao:
        linha = conexao.execute("SELECT * FROM pedidos WHERE id = ?", (pedido_id,)).fetchone()
    return dict(linha)


def listar_pedidos(limite: int = 100) -> list:
    with _conectar() as conexao:
        linhas = conexao.execute("SELECT * FROM pedidos ORDER BY id DESC LIMIT ?", (limite,)).fetchall()
    return [dict(linha) for linha in linhas]


# ---------------------------------------------------------------- logs

def registrar_log(tarefa_id: int | None, nivel: str, mensagem: str) -> None:
    with _conectar() as conexao:
        conexao.execute(
            "INSERT INTO logs (tarefa_id, nivel, mensagem, criado_em) VALUES (?, ?, ?, ?)",
            (tarefa_id, nivel, mensagem, _agora()),
        )


def listar_logs(tarefa_id: int | None = None, limite: int = 200) -> list:
    if tarefa_id is not None:
        sql = "SELECT * FROM logs WHERE tarefa_id = ? ORDER BY id DESC LIMIT ?"
        params = (tarefa_id, limite)
    else:
        sql = "SELECT * FROM logs ORDER BY id DESC LIMIT ?"
        params = (limite,)
    with _conectar() as conexao:
        linhas = conexao.execute(sql, params).fetchall()
    return [
        {
            "id": linha["id"],
            "tarefa_id": linha["tarefa_id"],
            "nivel": linha["nivel"],
            "mensagem": linha["mensagem"],
            "criado_em": linha["criado_em"],
        }
        for linha in linhas
    ]
