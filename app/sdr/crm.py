"""CRM: funil de vendas, próxima ação, histórico e exportação CSV.

Funil: novo → contatado → qualificado → proposta → negociacao →
ganho/perdido. Transição inválida é rejeitada com erro claro (não dá
para pular etapa nem voltar, exceto reabrir um perdido como novo).
Cada mudança de estágio e cada ação ficam no histórico do lead.
"""

import csv
import io

from app.sdr import store
from app.sdr.models import ESTAGIOS, TRANSICOES_VALIDAS


def mudar_estagio(lead_id: int, novo_estagio: str) -> dict:
    """Move o lead no funil (valida a transição e registra no histórico)."""
    lead = store.buscar_lead(lead_id)
    if lead is None:
        raise ValueError(f"Lead {lead_id} não encontrado")
    novo_estagio = (novo_estagio or "").strip().lower()
    if novo_estagio not in ESTAGIOS:
        raise ValueError(
            f"Estágio inválido: '{novo_estagio}'. Use um de: {', '.join(ESTAGIOS)}.")
    atual = lead["estagio"]
    if novo_estagio != atual and novo_estagio not in TRANSICOES_VALIDAS[atual]:
        raise ValueError(
            f"Transição inválida: '{atual}' → '{novo_estagio}'. "
            f"De '{atual}' só dá para ir para: {', '.join(TRANSICOES_VALIDAS[atual]) or 'nenhum (estágio final)'}.")
    atualizado = store.atualizar_lead(lead_id, estagio=novo_estagio)
    store.registrar_evento(
        lead_id, "estagio", f"Estágio alterado: {atual} → {novo_estagio}.")
    return atualizado


def definir_proxima_acao(lead_id: int, acao: str, data: str = "") -> dict:
    """Define a próxima ação do lead (ex.: 'Ligar para apresentar proposta', '2026-12-10')."""
    lead = store.buscar_lead(lead_id)
    if lead is None:
        raise ValueError(f"Lead {lead_id} não encontrado")
    if not (acao or "").strip():
        raise ValueError("A próxima ação não pode ser vazia.")
    atualizado = store.atualizar_lead(
        lead_id, proxima_acao=acao.strip(), proxima_acao_data=data.strip())
    store.registrar_evento(
        lead_id, "proxima_acao", f"Próxima ação: {acao.strip()} ({data.strip() or 'sem data'}).")
    return atualizado


def historico(lead_id: int) -> list:
    lead = store.buscar_lead(lead_id)
    if lead is None:
        raise ValueError(f"Lead {lead_id} não encontrado")
    return store.listar_eventos(lead_id)


def resumo_funil() -> dict:
    """Contagem de leads por estágio + taxa de qualificação."""
    leads = store.listar_leads()
    por_estagio = {estagio: 0 for estagio in ESTAGIOS}
    for lead in leads:
        por_estagio[lead["estagio"]] = por_estagio.get(lead["estagio"], 0) + 1
    total = len(leads)
    qualificados = sum(
        por_estagio[e] for e in ("qualificado", "proposta", "negociacao", "ganho"))
    ganhos = por_estagio.get("ganho", 0)
    return {
        "total_leads": total,
        "por_estagio": por_estagio,
        "taxa_qualificacao": round(qualificados / total, 3) if total else 0.0,
        "taxa_conversao_ganho": round(ganhos / total, 3) if total else 0.0,
    }


def exportar_csv(leads: list | None = None) -> str:
    """Exporta leads em CSV (texto). Nunca inclui dado sensível além do
    que já está no CRM."""
    if leads is None:
        leads = store.listar_leads()
    saida = io.StringIO()
    escritor = csv.writer(saida)
    escritor.writerow([
        "id", "nome", "empresa", "setor", "regiao", "porte", "dor",
        "email", "telefone", "cargo", "estagio", "pontuacao",
        "proxima_acao", "proxima_acao_data", "origem_dados", "consentimento",
    ])
    for lead in leads:
        escritor.writerow([
            lead["id"], lead["nome"], lead["empresa"], lead["setor"],
            lead["regiao"], lead["porte"], lead["dor"], lead["email"],
            lead["telefone"], lead["cargo"], lead["estagio"],
            lead["pontuacao"] if lead["pontuacao"] is not None else "",
            lead["proxima_acao"], lead["proxima_acao_data"],
            lead["origem_dados"], "sim" if lead["consentimento"] else "não",
        ])
    return saida.getvalue()
