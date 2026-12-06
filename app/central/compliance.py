"""Compliance da Central (LGPD, opt-out, temas sensíveis).

Regras aplicadas em código — não são só texto no README:
- Contato em opt-out ou bloqueado nunca recebe mensagem (a entrada é
  registrada e descartada, sem resposta automática).
- Exclusão (LGPD): apaga os dados pessoais do contato e anonimiza as
  mensagens de entrada dele; as métricas ficam, sem identificar ninguém.
- Temas sensíveis (compra, venda, dados pessoais): a IA nunca responde
  o assunto sozinha — a conversa vai para transferência humana e a
  mensagem de saída sobre o tema só sai depois de aprovação humana.
- Cada decisão de envio ou não-envio fica registrada (central_envios).
"""

import re
import unicodedata

from app.central import models, store


def _normalizar(texto: str) -> str:
    """Minúsculas, sem acento e só letras/números/espaços."""
    texto = unicodedata.normalize("NFKD", (texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", texto)


def detectar_tema_sensivel(texto: str) -> str:
    """Devolve a palavra sensível encontrada (ou '' se não houver)."""
    normalizado = _normalizar(texto)
    palavras = set(normalizado.split())
    for palavra in models.PALAVRAS_SENSIVEIS:
        if " " in palavra:
            if palavra in normalizado:
                return palavra
        elif palavra in palavras:
            return palavra
    return ""


def eh_sensivel(texto: str) -> bool:
    return detectar_tema_sensivel(texto) != ""


def pode_contatar(contato: dict) -> tuple[bool, str]:
    """(pode, motivo). False barra qualquer envio para o contato."""
    if contato.get("opt_out"):
        return False, "contato pediu opt-out"
    if contato.get("bloqueado"):
        return False, "contato marcado como bloqueado"
    canal = store.buscar_canal(contato["canal_id"])
    tipo_canal = canal["tipo"] if canal else ""
    if store.esta_bloqueado(tipo_canal, contato.get("identificador", "")):
        return False, "identificador na lista de bloqueio"
    return True, "ok"


def registrar_opt_out(contato_id: int, motivo: str = "pedido do contato") -> dict | None:
    """Marca o contato como opt-out e o coloca na lista de bloqueio."""
    contato = store.buscar_contato(contato_id)
    if contato is None:
        return None
    store.atualizar_contato(contato_id, opt_out=True)
    canal = store.buscar_canal(contato["canal_id"])
    if canal:
        store.bloquear(canal["tipo"], contato["identificador"], motivo)
    conversa = store.buscar_conversa_aberta(contato["canal_id"], contato_id)
    if conversa is not None:
        store.registrar_evento(
            conversa["id"], "opt_out",
            f"Contato pediu para não receber mais mensagens ({motivo}).")
    return store.buscar_contato(contato_id)


def registrar_decisao_envio(conversa_id: int | None, aprovacao_id: int | None,
                            resultado: str, detalhe: str = "") -> dict:
    """Registra cada decisão de envio/não-envio (auditoria)."""
    return store.registrar_envio(conversa_id, aprovacao_id, resultado, detalhe)
