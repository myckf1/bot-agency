"""Envio do SDR — STUB no MVP (não envia de verdade).

O envio real fica FORA do MVP de propósito: ele exige credenciais
(SMTP ou provedor) e aprovação explícita do usuário. Este módulo só:
1. verifica se a mensagem foi APROVADA por um humano;
2. verifica se o lead pode ser contatado (compliance);
3. verifica o limite diário da campanha;
4. verifica se há credencial configurada (sem credencial, erro claro);
5. registra um ENVIO SIMULADO (nunca dispara e-mail/mensagem de verdade).

Quando o envio real for implementado, ele entra aqui — atrás destas
mesmas travas.
"""

import os

from app.sdr import compliance, store


def credenciais_configuradas() -> tuple[bool, str]:
    """True se há alguma credencial de envio no ambiente. Nenhuma chave
    é lida do código: só de variáveis de ambiente."""
    if os.environ.get("SMTP_HOST") and os.environ.get("SMTP_USER"):
        return True, "SMTP"
    if os.environ.get("SDR_PROVEDOR_TOKEN"):
        return True, "provedor"
    return False, "nenhuma"


def enviar_mensagem(mensagem_id: int) -> dict:
    """Tenta enviar uma mensagem aprovada. No MVP, registra apenas um
    envio SIMULADO — o e-mail/mensagem não sai de verdade."""
    mensagem = store.buscar_mensagem(mensagem_id)
    if mensagem is None:
        return {"ok": False, "erro": f"Mensagem {mensagem_id} não encontrada."}
    campanha_id = mensagem.get("campanha_id")
    aprovacao = store.buscar_aprovacao_por_mensagem(mensagem_id)
    if aprovacao is None or aprovacao["estado"] != "aprovado":
        detalhe = "Envio recusado: mensagem sem aprovação humana."
        compliance.registrar_decisao(mensagem_id, campanha_id, "recusado_sem_aprovacao", detalhe)
        return {"ok": False, "erro": detalhe,
                "motivo": "sem_aprovacao", "simulado": False}
    lead = store.buscar_lead(mensagem["lead_id"])
    if lead is None:
        return {"ok": False, "erro": f"Lead {mensagem['lead_id']} não encontrado."}
    pode, motivo = compliance.pode_contatar(lead)
    if not pode:
        detalhe = f"Envio recusado (compliance): {motivo}."
        compliance.registrar_decisao(mensagem_id, campanha_id, "recusado_compliance", detalhe)
        return {"ok": False, "erro": detalhe, "motivo": "compliance", "simulado": False}
    dentro, enviados, limite = compliance.verificar_limite(campanha_id)
    if not dentro:
        detalhe = f"Envio recusado: limite diário atingido ({enviados}/{limite})."
        compliance.registrar_decisao(mensagem_id, campanha_id, "recusado_limite", detalhe)
        return {"ok": False, "erro": detalhe, "motivo": "limite_diario", "simulado": False}
    tem_credencial, via = credenciais_configuradas()
    if not tem_credencial:
        detalhe = (
            "Envio real não configurado: defina SMTP_HOST e SMTP_USER "
            "(ou SDR_PROVEDOR_TOKEN) no .env. Nada foi enviado."
        )
        compliance.registrar_decisao(mensagem_id, campanha_id, "recusado_sem_credencial", detalhe)
        return {"ok": False, "erro": detalhe, "motivo": "sem_credencial", "simulado": False}
    # MVP: simulação. O envio real (SMTP/provedor) ainda não existe.
    detalhe = f"Envio SIMULADO via {via} (MVP: nada saiu de verdade)."
    compliance.registrar_decisao(mensagem_id, campanha_id, "enviado", detalhe)
    store.atualizar_mensagem(mensagem_id, estado="enviada")
    store.registrar_evento(lead["id"], "envio_simulado", detalhe)
    return {"ok": True, "simulado": True, "via": via, "resumo": detalhe}
