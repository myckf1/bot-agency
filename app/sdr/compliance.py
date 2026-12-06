"""Compliance do SDR (LGPD, opt-out, limites).

Regras aplicadas em código — não são só texto no README:
- Cadastro de lead exige `origem_dados` e `consentimento` explícito.
- `pode_contatar` barra: sem consentimento, opt-out, bloqueado, ou
  e-mail com formato inválido.
- Lista de bloqueio (opt-out) impede qualquer mensagem para o e-mail
  ou o domínio inteiro.
- Limite diário de envio por campanha: o envio é recusado quando o
  limite é atingido.
- Cada decisão de envio ou não-envio fica registrada (tabela sdr_envios).
"""

import os

from app.sdr import store
from app.sdr.models import validar_email_formato


def validar_cadastro_lead(dados: dict) -> None:
    """LGPD: sem origem dos dados e sem consentimento, o lead não entra."""
    if not (dados.get("origem_dados") or "").strip():
        raise ValueError(
            "Cadastro recusado (LGPD): informe 'origem_dados' — de onde veio este lead.")
    if not dados.get("consentimento"):
        raise ValueError(
            "Cadastro recusado (LGPD): o lead precisa ter dado consentimento "
            "explícito ('consentimento': true).")
    if dados.get("email") and not validar_email_formato(dados["email"]):
        raise ValueError(
            f"Cadastro recusado: e-mail com formato inválido: '{dados['email']}'.")


def pode_contatar(lead: dict) -> tuple[bool, str]:
    """(pode, motivo). False bloqueia copy e envio."""
    if not lead.get("consentimento"):
        return False, "sem consentimento registrado"
    if lead.get("opt_out"):
        return False, "lead pediu opt-out"
    if lead.get("bloqueado"):
        return False, "lead marcado como bloqueado"
    if store.esta_bloqueado(lead.get("email", "")):
        return False, "e-mail ou domínio na lista de bloqueio"
    email = (lead.get("email") or "").strip()
    if not email:
        return False, "sem e-mail para contato"
    if not validar_email_formato(email):
        return False, "e-mail com formato inválido"
    return True, "ok"


def limite_diario_campanha(campanha_id: int | None = None) -> int:
    """Limite de envios/dia: da campanha, ou do ambiente SDR_LIMITE_DIARIO."""
    if campanha_id is not None:
        campanha = store.buscar_campanha(campanha_id)
        if campanha is not None:
            return int(campanha["limite_diario"])
    try:
        return int(os.environ.get("SDR_LIMITE_DIARIO", "20"))
    except ValueError:
        return 20


def verificar_limite(campanha_id: int | None = None) -> tuple[bool, int, int]:
    """(dentro_do_limite, enviados_hoje, limite)."""
    limite = limite_diario_campanha(campanha_id)
    enviados = store.contar_envios_hoje(campanha_id)
    return enviados < limite, enviados, limite


def registrar_decisao(mensagem_id: int | None, campanha_id: int | None,
                      resultado: str, detalhe: str = "") -> dict:
    """Registra cada decisão de envio/não-envio (auditoria)."""
    return store.registrar_envio(mensagem_id, campanha_id, resultado, detalhe)
