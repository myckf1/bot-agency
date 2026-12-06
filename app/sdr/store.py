"""Persistência do SDR em SQLite.

Reaproveita o MESMO banco da agência (variável BOT_AGENCY_DB, ver
app/store.py): só adiciona tabelas com prefixo `sdr_`. Nada de
Postgres/Redis no MVP — ficam como opção futura via configuração.

Tabelas:
- sdr_icps: perfil do cliente ideal.
- sdr_leads: leads com estágio do funil, pontuação e próxima ação.
- sdr_campanhas: campanhas ligadas a um ICP, com passos de cadência.
- sdr_mensagens: copies gerados (rascunhos) para um lead.
- sdr_aprovacoes: decisão humana sobre cada mensagem.
- sdr_eventos: histórico de tudo que aconteceu com cada lead.
- sdr_bloqueios: lista de bloqueio (opt-out) — e-mail ou domínio.
- sdr_envios: registro de cada decisão de envio (ou de não-envio).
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


def init_sdr_db() -> None:
    """Cria as tabelas do SDR se ainda não existirem."""
    with _conectar() as conexao:
        conexao.executescript(
            """
            CREATE TABLE IF NOT EXISTS sdr_icps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                setor TEXT NOT NULL DEFAULT '',
                regiao TEXT NOT NULL DEFAULT '',
                porte TEXT NOT NULL DEFAULT '',
                dor TEXT NOT NULL DEFAULT '',
                criterios TEXT NOT NULL DEFAULT '{}',
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sdr_leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                empresa TEXT NOT NULL,
                setor TEXT NOT NULL DEFAULT '',
                regiao TEXT NOT NULL DEFAULT '',
                porte TEXT NOT NULL DEFAULT '',
                dor TEXT NOT NULL DEFAULT '',
                email TEXT NOT NULL DEFAULT '',
                telefone TEXT NOT NULL DEFAULT '',
                cargo TEXT NOT NULL DEFAULT '',
                origem_dados TEXT NOT NULL,
                consentimento INTEGER NOT NULL DEFAULT 0,
                confianca TEXT NOT NULL DEFAULT '{}',
                opt_out INTEGER NOT NULL DEFAULT 0,
                bloqueado INTEGER NOT NULL DEFAULT 0,
                estagio TEXT NOT NULL DEFAULT 'novo',
                pontuacao INTEGER,
                detalhes_pontuacao TEXT,
                proxima_acao TEXT NOT NULL DEFAULT '',
                proxima_acao_data TEXT NOT NULL DEFAULT '',
                criado_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sdr_campanhas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                icp_id INTEGER,
                passos TEXT NOT NULL DEFAULT '[]',
                limite_diario INTEGER NOT NULL DEFAULT 20,
                ativa INTEGER NOT NULL DEFAULT 1,
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sdr_mensagens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id INTEGER NOT NULL,
                campanha_id INTEGER,
                tipo TEXT NOT NULL,
                assunto TEXT NOT NULL DEFAULT '',
                corpo TEXT NOT NULL,
                variacao INTEGER NOT NULL DEFAULT 0,
                estado TEXT NOT NULL DEFAULT 'rascunho',
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sdr_aprovacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mensagem_id INTEGER NOT NULL,
                estado TEXT NOT NULL DEFAULT 'em_revisao',
                revisado_por TEXT NOT NULL DEFAULT '',
                comentario TEXT NOT NULL DEFAULT '',
                reagendar_para TEXT NOT NULL DEFAULT '',
                decidido_em TEXT,
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sdr_eventos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id INTEGER NOT NULL,
                tipo TEXT NOT NULL,
                detalhe TEXT NOT NULL DEFAULT '',
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sdr_bloqueios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                valor TEXT NOT NULL UNIQUE,
                tipo TEXT NOT NULL DEFAULT 'email',
                motivo TEXT NOT NULL DEFAULT '',
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sdr_envios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mensagem_id INTEGER,
                campanha_id INTEGER,
                resultado TEXT NOT NULL,
                detalhe TEXT NOT NULL DEFAULT '',
                criado_em TEXT NOT NULL
            );
            """
        )


def _garantir_tabelas() -> None:
    """Cria as tabelas se preciso (a API e os testes chamam sem cerimônia)."""
    init_sdr_db()


# ---------------------------------------------------------------- ICP

def criar_icp(nome: str, setor: str = "", regiao: str = "", porte: str = "",
              dor: str = "", criterios: dict | None = None) -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO sdr_icps (nome, setor, regiao, porte, dor, criterios, criado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (nome, setor, regiao, porte, dor,
             json.dumps(criterios or {}, ensure_ascii=False), agora),
        )
        icp_id = cursor.lastrowid
    return buscar_icp(icp_id)


def buscar_icp(icp_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute("SELECT * FROM sdr_icps WHERE id = ?", (icp_id,)).fetchone()
    return _icp_para_dict(linha) if linha else None


def listar_icps() -> list:
    _garantir_tabelas()
    with _conectar() as conexao:
        linhas = conexao.execute("SELECT * FROM sdr_icps ORDER BY id").fetchall()
    return [_icp_para_dict(linha) for linha in linhas]


def _icp_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "nome": linha["nome"],
        "setor": linha["setor"],
        "regiao": linha["regiao"],
        "porte": linha["porte"],
        "dor": linha["dor"],
        "criterios": json.loads(linha["criterios"] or "{}"),
        "criado_em": linha["criado_em"],
    }


# ---------------------------------------------------------------- leads

def criar_lead(dados: dict) -> dict:
    """Cria um lead. `origem_dados` é obrigatório (LGPD); o consentimento
    é validado em compliance.py antes de chegar aqui."""
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO sdr_leads (nome, empresa, setor, regiao, porte, dor,"
            " email, telefone, cargo, origem_dados, consentimento, confianca,"
            " opt_out, bloqueado, estagio, criado_em, atualizado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 'novo', ?, ?)",
            (
                dados["nome"], dados["empresa"], dados.get("setor", ""),
                dados.get("regiao", ""), dados.get("porte", ""),
                dados.get("dor", ""), dados.get("email", ""),
                dados.get("telefone", ""), dados.get("cargo", ""),
                dados["origem_dados"], int(bool(dados.get("consentimento", False))),
                json.dumps(dados.get("confianca", {}), ensure_ascii=False),
                agora, agora,
            ),
        )
        lead_id = cursor.lastrowid
    registrar_evento(lead_id, "criado",
                     f"Lead cadastrado (origem: {dados['origem_dados']}).")
    return buscar_lead(lead_id)


def buscar_lead(lead_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute("SELECT * FROM sdr_leads WHERE id = ?", (lead_id,)).fetchone()
    return _lead_para_dict(linha) if linha else None


def listar_leads(estagio: str | None = None, busca: str | None = None) -> list:
    _garantir_tabelas()
    sql = "SELECT * FROM sdr_leads"
    condicoes, params = [], []
    if estagio:
        condicoes.append("estagio = ?")
        params.append(estagio)
    if busca:
        condicoes.append("(nome LIKE ? OR empresa LIKE ? OR email LIKE ?)")
        params.extend([f"%{busca}%"] * 3)
    if condicoes:
        sql += " WHERE " + " AND ".join(condicoes)
    sql += " ORDER BY id"
    with _conectar() as conexao:
        linhas = conexao.execute(sql, params).fetchall()
    return [_lead_para_dict(linha) for linha in linhas]


def atualizar_lead(lead_id: int, **campos) -> dict | None:
    permitidos = {
        "nome", "empresa", "setor", "regiao", "porte", "dor", "email",
        "telefone", "cargo", "origem_dados", "consentimento", "confianca",
        "opt_out", "bloqueado", "estagio", "pontuacao",
        "detalhes_pontuacao", "proxima_acao", "proxima_acao_data",
    }
    alteracoes = {k: v for k, v in campos.items() if k in permitidos}
    if not alteracoes:
        return buscar_lead(lead_id)
    if "confianca" in alteracoes:
        alteracoes["confianca"] = json.dumps(alteracoes["confianca"], ensure_ascii=False)
    if "detalhes_pontuacao" in alteracoes and alteracoes["detalhes_pontuacao"] is not None:
        alteracoes["detalhes_pontuacao"] = json.dumps(
            alteracoes["detalhes_pontuacao"], ensure_ascii=False)
    if "consentimento" in alteracoes:
        alteracoes["consentimento"] = int(bool(alteracoes["consentimento"]))
    for booleano in ("opt_out", "bloqueado"):
        if booleano in alteracoes:
            alteracoes[booleano] = int(bool(alteracoes[booleano]))
    alteracoes["atualizado_em"] = _agora()
    partes = ", ".join(f"{campo} = ?" for campo in alteracoes)
    with _conectar() as conexao:
        conexao.execute(
            f"UPDATE sdr_leads SET {partes} WHERE id = ?",
            (*alteracoes.values(), lead_id),
        )
    return buscar_lead(lead_id)


def _lead_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "nome": linha["nome"],
        "empresa": linha["empresa"],
        "setor": linha["setor"],
        "regiao": linha["regiao"],
        "porte": linha["porte"],
        "dor": linha["dor"],
        "email": linha["email"],
        "telefone": linha["telefone"],
        "cargo": linha["cargo"],
        "origem_dados": linha["origem_dados"],
        "consentimento": bool(linha["consentimento"]),
        "confianca": json.loads(linha["confianca"] or "{}"),
        "opt_out": bool(linha["opt_out"]),
        "bloqueado": bool(linha["bloqueado"]),
        "estagio": linha["estagio"],
        "pontuacao": linha["pontuacao"],
        "detalhes_pontuacao": json.loads(linha["detalhes_pontuacao"])
        if linha["detalhes_pontuacao"] else None,
        "proxima_acao": linha["proxima_acao"],
        "proxima_acao_data": linha["proxima_acao_data"],
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


# ---------------------------------------------------------------- campanhas

def criar_campanha(nome: str, icp_id: int | None = None,
                   passos: list | None = None, limite_diario: int = 20) -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO sdr_campanhas (nome, icp_id, passos, limite_diario, ativa, criado_em)"
            " VALUES (?, ?, ?, ?, 1, ?)",
            (nome, icp_id, json.dumps(passos or [], ensure_ascii=False), limite_diario, agora),
        )
        campanha_id = cursor.lastrowid
    return buscar_campanha(campanha_id)


def buscar_campanha(campanha_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM sdr_campanhas WHERE id = ?", (campanha_id,)).fetchone()
    return _campanha_para_dict(linha) if linha else None


def listar_campanhas() -> list:
    _garantir_tabelas()
    with _conectar() as conexao:
        linhas = conexao.execute("SELECT * FROM sdr_campanhas ORDER BY id").fetchall()
    return [_campanha_para_dict(linha) for linha in linhas]


def _campanha_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "nome": linha["nome"],
        "icp_id": linha["icp_id"],
        "passos": json.loads(linha["passos"] or "[]"),
        "limite_diario": linha["limite_diario"],
        "ativa": bool(linha["ativa"]),
        "criado_em": linha["criado_em"],
    }


# ---------------------------------------------------------------- mensagens

def criar_mensagem(lead_id: int, tipo: str, assunto: str, corpo: str,
                   variacao: int = 0, campanha_id: int | None = None) -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO sdr_mensagens (lead_id, campanha_id, tipo, assunto, corpo,"
            " variacao, estado, criado_em) VALUES (?, ?, ?, ?, ?, ?, 'rascunho', ?)",
            (lead_id, campanha_id, tipo, assunto, corpo, variacao, agora),
        )
        mensagem_id = cursor.lastrowid
    # Todo rascunho nasce aguardando revisão humana.
    criar_aprovacao(mensagem_id)
    return buscar_mensagem(mensagem_id)


def buscar_mensagem(mensagem_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM sdr_mensagens WHERE id = ?", (mensagem_id,)).fetchone()
    return _mensagem_para_dict(linha) if linha else None


def listar_mensagens(lead_id: int | None = None, campanha_id: int | None = None) -> list:
    _garantir_tabelas()
    sql = "SELECT * FROM sdr_mensagens"
    condicoes, params = [], []
    if lead_id is not None:
        condicoes.append("lead_id = ?")
        params.append(lead_id)
    if campanha_id is not None:
        condicoes.append("campanha_id = ?")
        params.append(campanha_id)
    if condicoes:
        sql += " WHERE " + " AND ".join(condicoes)
    sql += " ORDER BY id"
    with _conectar() as conexao:
        linhas = conexao.execute(sql, params).fetchall()
    return [_mensagem_para_dict(linha) for linha in linhas]


def atualizar_mensagem(mensagem_id: int, **campos) -> dict | None:
    permitidos = {"assunto", "corpo", "estado", "variacao"}
    alteracoes = {k: v for k, v in campos.items() if k in permitidos}
    if not alteracoes:
        return buscar_mensagem(mensagem_id)
    partes = ", ".join(f"{campo} = ?" for campo in alteracoes)
    with _conectar() as conexao:
        conexao.execute(
            f"UPDATE sdr_mensagens SET {partes} WHERE id = ?",
            (*alteracoes.values(), mensagem_id),
        )
    return buscar_mensagem(mensagem_id)


def _mensagem_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "lead_id": linha["lead_id"],
        "campanha_id": linha["campanha_id"],
        "tipo": linha["tipo"],
        "assunto": linha["assunto"],
        "corpo": linha["corpo"],
        "variacao": linha["variacao"],
        "estado": linha["estado"],
        "criado_em": linha["criado_em"],
    }


# ---------------------------------------------------------------- aprovações

def criar_aprovacao(mensagem_id: int) -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO sdr_aprovacoes (mensagem_id, estado, criado_em)"
            " VALUES (?, 'em_revisao', ?)",
            (mensagem_id, agora),
        )
        aprovacao_id = cursor.lastrowid
    return buscar_aprovacao(aprovacao_id)


def buscar_aprovacao(aprovacao_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM sdr_aprovacoes WHERE id = ?", (aprovacao_id,)).fetchone()
    return _aprovacao_para_dict(linha) if linha else None


def buscar_aprovacao_por_mensagem(mensagem_id: int):
    _garantir_tabelas()
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM sdr_aprovacoes WHERE mensagem_id = ? ORDER BY id DESC LIMIT 1",
            (mensagem_id,),
        ).fetchone()
    return _aprovacao_para_dict(linha) if linha else None


def listar_aprovacoes(estado: str | None = None) -> list:
    _garantir_tabelas()
    sql = "SELECT * FROM sdr_aprovacoes"
    params: list = []
    if estado:
        sql += " WHERE estado = ?"
        params.append(estado)
    sql += " ORDER BY id"
    with _conectar() as conexao:
        linhas = conexao.execute(sql, params).fetchall()
    return [_aprovacao_para_dict(linha) for linha in linhas]


def atualizar_aprovacao(aprovacao_id: int, **campos) -> dict | None:
    permitidos = {"estado", "revisado_por", "comentario", "reagendar_para", "decidido_em"}
    alteracoes = {k: v for k, v in campos.items() if k in permitidos}
    if not alteracoes:
        return buscar_aprovacao(aprovacao_id)
    partes = ", ".join(f"{campo} = ?" for campo in alteracoes)
    with _conectar() as conexao:
        conexao.execute(
            f"UPDATE sdr_aprovacoes SET {partes} WHERE id = ?",
            (*alteracoes.values(), aprovacao_id),
        )
    return buscar_aprovacao(aprovacao_id)


def _aprovacao_para_dict(linha) -> dict:
    return {
        "id": linha["id"],
        "mensagem_id": linha["mensagem_id"],
        "estado": linha["estado"],
        "revisado_por": linha["revisado_por"],
        "comentario": linha["comentario"],
        "reagendar_para": linha["reagendar_para"],
        "decidido_em": linha["decidido_em"],
        "criado_em": linha["criado_em"],
    }


# ---------------------------------------------------------------- eventos (histórico)

def registrar_evento(lead_id: int, tipo: str, detalhe: str = "") -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO sdr_eventos (lead_id, tipo, detalhe, criado_em) VALUES (?, ?, ?, ?)",
            (lead_id, tipo, detalhe, agora),
        )
        evento_id = cursor.lastrowid
        linha = conexao.execute(
            "SELECT * FROM sdr_eventos WHERE id = ?", (evento_id,)).fetchone()
    return dict(linha)


def listar_eventos(lead_id: int) -> list:
    _garantir_tabelas()
    with _conectar() as conexao:
        linhas = conexao.execute(
            "SELECT * FROM sdr_eventos WHERE lead_id = ? ORDER BY id", (lead_id,)
        ).fetchall()
    return [dict(linha) for linha in linhas]


# ---------------------------------------------------------------- bloqueios (opt-out)

def bloquear(valor: str, tipo: str = "email", motivo: str = "") -> dict:
    """Adiciona e-mail ou domínio à lista de bloqueio."""
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        conexao.execute(
            "INSERT OR IGNORE INTO sdr_bloqueios (valor, tipo, motivo, criado_em)"
            " VALUES (?, ?, ?, ?)",
            (valor.strip().lower(), tipo, motivo, agora),
        )
        linha = conexao.execute(
            "SELECT * FROM sdr_bloqueios WHERE valor = ?", (valor.strip().lower(),)
        ).fetchone()
    return dict(linha)


def esta_bloqueado(email: str) -> bool:
    """True se o e-mail ou o domínio dele está na lista de bloqueio."""
    _garantir_tabelas()
    if not email:
        return False
    email = email.strip().lower()
    dominio = email.split("@")[-1] if "@" in email else ""
    with _conectar() as conexao:
        linha = conexao.execute(
            "SELECT 1 FROM sdr_bloqueios WHERE valor IN (?, ?) LIMIT 1",
            (email, dominio),
        ).fetchone()
    return linha is not None


def listar_bloqueios() -> list:
    _garantir_tabelas()
    with _conectar() as conexao:
        linhas = conexao.execute("SELECT * FROM sdr_bloqueios ORDER BY id").fetchall()
    return [dict(linha) for linha in linhas]


# ---------------------------------------------------------------- envios (registro de decisões)

def registrar_envio(mensagem_id: int | None, campanha_id: int | None,
                    resultado: str, detalhe: str = "") -> dict:
    _garantir_tabelas()
    agora = _agora()
    with _conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO sdr_envios (mensagem_id, campanha_id, resultado, detalhe, criado_em)"
            " VALUES (?, ?, ?, ?, ?)",
            (mensagem_id, campanha_id, resultado, detalhe, agora),
        )
        envio_id = cursor.lastrowid
        linha = conexao.execute(
            "SELECT * FROM sdr_envios WHERE id = ?", (envio_id,)).fetchone()
    return dict(linha)


def contar_envios_hoje(campanha_id: int | None) -> int:
    """Envios (simulados ou reais) da campanha no dia atual (UTC)."""
    _garantir_tabelas()
    hoje = datetime.now(timezone.utc).date().isoformat()
    with _conectar() as conexao:
        if campanha_id is None:
            linha = conexao.execute(
                "SELECT COUNT(*) AS total FROM sdr_envios"
                " WHERE campanha_id IS NULL AND resultado = 'enviado'"
                " AND substr(criado_em, 1, 10) = ?",
                (hoje,),
            ).fetchone()
        else:
            linha = conexao.execute(
                "SELECT COUNT(*) AS total FROM sdr_envios"
                " WHERE campanha_id = ? AND resultado = 'enviado'"
                " AND substr(criado_em, 1, 10) = ?",
                (campanha_id, hoje),
            ).fetchone()
    return linha["total"]


def listar_envios(limite: int = 100) -> list:
    _garantir_tabelas()
    with _conectar() as conexao:
        linhas = conexao.execute(
            "SELECT * FROM sdr_envios ORDER BY id DESC LIMIT ?", (limite,)
        ).fetchall()
    return [dict(linha) for linha in linhas]
