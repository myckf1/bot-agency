"""Adaptadores de canal da Central — interface comum + mocks.

Um adaptador por canal (WhatsApp, Instagram, Facebook, Telegram,
webchat) com a MESMA interface: `enviar()` e `receber()`. O provedor
real de cada canal pluga aqui depois — no MVP todos nascem como mocks.

Regras duras (iguais às do envio do SDR):
1. Nenhum envio sem credencial configurada (variável de ambiente por
   canal, ex.: WHATSAPP_TOKEN) — sem credencial, erro claro.
2. Nenhum envio de mensagem sensível/comercial sem aprovação humana
   explícita (a aprovação vive em central_aprovacoes).
3. No MVP o envio é SEMPRE simulado: nada sai de verdade, nem com
   credencial. O registro fica em central_envios.
"""

import os

from app.central import compliance, store

# Variável de ambiente de credencial por canal (só o NOME aqui — o valor
# nunca entra no código).
CREDENCIAL_POR_CANAL = {
    "whatsapp": "WHATSAPP_TOKEN",
    "instagram": "INSTAGRAM_TOKEN",
    "facebook": "FACEBOOK_TOKEN",
    "telegram": "TELEGRAM_TOKEN",
    "webchat": None,  # webchat é o próprio site: não precisa de token
}


class AdaptadorCanal:
    """Interface comum de todos os adaptadores de canal."""

    tipo: str = "base"

    def credencial_configurada(self) -> tuple[bool, str]:
        variavel = CREDENCIAL_POR_CANAL.get(self.tipo)
        if variavel is None:
            return True, "webchat (sem token)"
        if os.environ.get(variavel):
            return True, variavel
        return False, variavel or "nenhuma"

    def enviar(self, conversa_id: int, texto: str,
               aprovacao_id: int | None = None) -> dict:
        """Envia (simulado no MVP). Aplica as travas antes de registrar."""
        conversa = store.buscar_conversa(conversa_id)
        if conversa is None:
            return {"ok": False, "erro": f"Conversa {conversa_id} não encontrada."}
        contato = store.buscar_contato(conversa["contato_id"])
        if contato is None:
            return {"ok": False, "erro": "Contato da conversa não encontrado."}
        pode, motivo = compliance.pode_contatar(contato)
        if not pode:
            detalhe = f"Envio recusado (compliance): {motivo}."
            compliance.registrar_decisao_envio(conversa_id, aprovacao_id, "recusado_compliance", detalhe)
            return {"ok": False, "erro": detalhe, "motivo": "compliance", "simulado": False}
        if compliance.eh_sensivel(texto):
            aprovacao = (store.buscar_aprovacao(aprovacao_id)
                         if aprovacao_id is not None else None)
            if aprovacao is None or aprovacao["estado"] != "aprovada":
                detalhe = ("Envio recusado: mensagem sensível/comercial precisa "
                           "de aprovação humana antes do envio.")
                compliance.registrar_decisao_envio(conversa_id, aprovacao_id, "recusado_sem_aprovacao", detalhe)
                return {"ok": False, "erro": detalhe, "motivo": "sem_aprovacao", "simulado": False}
        tem_credencial, via = self.credencial_configurada()
        if not tem_credencial:
            detalhe = (f"Envio real não configurado: defina {via} no .env. "
                       "Nada foi enviado.")
            compliance.registrar_decisao_envio(conversa_id, aprovacao_id, "recusado_sem_credencial", detalhe)
            return {"ok": False, "erro": detalhe, "motivo": "sem_credencial", "simulado": False}
        # MVP: simulação. O envio real (API do canal) ainda não existe.
        detalhe = f"Envio SIMULADO para {self.tipo} via {via} (MVP: nada saiu de verdade)."
        compliance.registrar_decisao_envio(conversa_id, aprovacao_id, "enviado", detalhe)
        store.criar_mensagem(conversa_id, "saida", "ia", texto,
                             origem="adaptador_mock", estado="simulada")
        store.registrar_evento(conversa_id, "envio_simulado", detalhe)
        return {"ok": True, "simulado": True, "via": via, "resumo": detalhe}

    def receber(self, canal_id: int, identificador: str, texto: str,
                nome: str = "") -> dict:
        """Registra uma mensagem de entrada (webhook simulado) e devolve
        o contato e a conversa criados/encontrados. O motor de resposta
        (motor.py) é quem decide o que responder."""
        canal = store.buscar_canal(canal_id)
        if canal is None:
            return {"ok": False, "erro": f"Canal {canal_id} não encontrado."}
        contato = store.buscar_contato_por_identificador(canal_id, identificador)
        if contato is None:
            contato = store.criar_contato(canal_id, identificador, nome=nome)
        conversa = store.buscar_conversa_aberta(canal_id, contato["id"])
        if conversa is None:
            conversa = store.criar_conversa(canal_id, contato["id"])
        mensagem = store.criar_mensagem(conversa["id"], "entrada", "contato", texto)
        return {"ok": True, "canal": canal, "contato": contato,
                "conversa": conversa, "mensagem": mensagem}


class AdaptadorMock(AdaptadorCanal):
    """Mock genérico — um por canal, sem diferença de comportamento no
    MVP (o provedor real pluga aqui depois, mantendo a interface)."""

    def __init__(self, tipo: str):
        self.tipo = tipo


# Um adaptador mock por canal, instanciado sob demanda.
_ADAPTADORES: dict[str, AdaptadorMock] = {}


def adaptador_para(canal_tipo: str) -> AdaptadorMock:
    """Devolve o adaptador do canal (sempre mock no MVP)."""
    if canal_tipo not in _ADAPTADORES:
        _ADAPTADORES[canal_tipo] = AdaptadorMock(canal_tipo)
    return _ADAPTADORES[canal_tipo]


def adaptador_para_conversa(conversa_id: int) -> AdaptadorMock | None:
    conversa = store.buscar_conversa(conversa_id)
    if conversa is None:
        return None
    canal = store.buscar_canal(conversa["canal_id"])
    if canal is None:
        return None
    return adaptador_para(canal["tipo"])
