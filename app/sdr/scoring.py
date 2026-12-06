"""Scoring de leads (0–100).

Três dimensões, com pesos configuráveis (padrão: encaixe 50, urgência 30,
possibilidade de compra 20). Cada informação usada é marcada como
'certa', 'incerta' ou 'ausente' — dado ausente nunca é inventado: ele
só não pontua, e o motivo fica registrado no detalhe.

- Encaixe: o lead bate com o ICP? (setor, região, porte)
- Urgência: a dor indica pressa? (palavras de urgência, dor detalhada)
- Possibilidade de compra: dá para falar com quem decide?
  (e-mail válido, telefone, cargo de decisão)
"""

from app.sdr.models import (
    CARGOS_DECISAO,
    PALAVRAS_URGENCIA,
    campo_status,
    validar_email_formato,
)

PESOS_PADRAO = {"encaixe": 50, "urgencia": 30, "possibilidade": 20}


def _pontos_por_campo(total: int, n_campos: int) -> float:
    return total / max(n_campos, 1)


def _encaixe(lead: dict, icp: dict | None) -> dict:
    """0–100: quanto o lead se parece com o cliente ideal."""
    if not icp:
        return {
            "pontos": 0,
            "detalhes": [{
                "campo": "icp",
                "status": "ausente",
                "pontos": 0,
                "detalhe": "Nenhum ICP informado para comparar.",
            }],
        }
    campos_icp = [c for c in ("setor", "regiao", "porte") if icp.get(c)]
    if not campos_icp:
        return {
            "pontos": 0,
            "detalhes": [{
                "campo": "icp",
                "status": "ausente",
                "pontos": 0,
                "detalhe": "O ICP não tem setor, região nem porte definidos.",
            }],
        }
    peso_campo = _pontos_por_campo(100, len(campos_icp))
    pontos, detalhes = 0.0, []
    confianca = lead.get("confianca") or {}
    for campo in campos_icp:
        valor_lead = (lead.get(campo) or "").strip()
        status = campo_status(valor_lead, confianca.get(campo))
        if status == "ausente":
            detalhes.append({
                "campo": campo, "status": "ausente", "pontos": 0,
                "detalhe": f"{campo} do lead não informado.",
            })
        elif valor_lead.lower() == str(icp[campo]).strip().lower():
            pontos += peso_campo
            detalhes.append({
                "campo": campo, "status": status, "pontos": round(peso_campo, 1),
                "detalhe": f"{campo} do lead bate com o ICP ({icp[campo]}).",
            })
        else:
            detalhes.append({
                "campo": campo, "status": status, "pontos": 0,
                "detalhe": f"{campo} do lead ({valor_lead}) difere do ICP ({icp[campo]}).",
            })
    return {"pontos": round(pontos), "detalhes": detalhes}


def _urgencia(lead: dict) -> dict:
    """0–100: a dor do lead indica pressa?"""
    dor = (lead.get("dor") or "").strip()
    status = campo_status(dor, (lead.get("confianca") or {}).get("dor"))
    if status == "ausente":
        return {
            "pontos": 0,
            "detalhes": [{
                "campo": "dor", "status": "ausente", "pontos": 0,
                "detalhe": "Dor do lead não informada — urgência desconhecida.",
            }],
        }
    palavras = [p for p in PALAVRAS_URGENCIA if p in dor.lower()]
    pontos = 50
    detalhe = "Dor informada, sem sinal claro de pressa."
    if palavras:
        pontos = 100
        detalhe = f"Dor com sinal de urgência: {', '.join(palavras)}."
    elif len(dor) >= 40:
        pontos = 70
        detalhe = "Dor detalhada (40+ caracteres), possível urgência moderada."
    return {
        "pontos": pontos,
        "detalhes": [{"campo": "dor", "status": status, "pontos": pontos, "detalhe": detalhe}],
    }


def _possibilidade(lead: dict) -> dict:
    """0–100: dá para falar com quem decide?"""
    confianca = lead.get("confianca") or {}
    pontos, detalhes = 0, []
    email = (lead.get("email") or "").strip()
    status_email = campo_status(email, confianca.get("email"))
    if status_email == "ausente":
        detalhes.append({"campo": "email", "status": "ausente", "pontos": 0,
                         "detalhe": "E-mail não informado."})
    elif validar_email_formato(email):
        pontos += 40
        detalhes.append({"campo": "email", "status": status_email, "pontos": 40,
                         "detalhe": "E-mail com formato válido."})
    else:
        detalhes.append({"campo": "email", "status": status_email, "pontos": 0,
                         "detalhe": "E-mail com formato inválido — validar antes de enviar."})
    telefone = (lead.get("telefone") or "").strip()
    status_tel = campo_status(telefone, confianca.get("telefone"))
    if status_tel == "ausente":
        detalhes.append({"campo": "telefone", "status": "ausente", "pontos": 0,
                         "detalhe": "Telefone não informado."})
    else:
        pontos += 30
        detalhes.append({"campo": "telefone", "status": status_tel, "pontos": 30,
                         "detalhe": "Telefone informado — segundo canal de contato."})
    cargo = (lead.get("cargo") or "").strip()
    status_cargo = campo_status(cargo, confianca.get("cargo"))
    if status_cargo == "ausente":
        detalhes.append({"campo": "cargo", "status": "ausente", "pontos": 0,
                         "detalhe": "Cargo não informado — não dá para saber se decide."})
    elif any(c in cargo.lower() for c in CARGOS_DECISAO):
        pontos += 30
        detalhes.append({"campo": "cargo", "status": status_cargo, "pontos": 30,
                         "detalhe": f"Cargo com poder de decisão ({cargo})."})
    else:
        detalhes.append({"campo": "cargo", "status": status_cargo, "pontos": 0,
                         "detalhe": f"Cargo ({cargo}) sem sinal de poder de decisão."})
    return {"pontos": pontos, "detalhes": detalhes}


def pontuar_lead(lead: dict, icp: dict | None = None,
                 pesos: dict | None = None) -> dict:
    """Pontua um lead de 0 a 100 e explica cada ponto.

    Devolve {"pontuacao", "faixa", "dimensoes": {...}} onde cada dimensão
    traz "pontos" e "detalhes" com o status de cada campo.
    """
    pesos = {**PESOS_PADRAO, **(pesos or {})}
    dimensoes = {
        "encaixe": _encaixe(lead, icp),
        "urgencia": _urgencia(lead),
        "possibilidade": _possibilidade(lead),
    }
    total = sum(
        dimensoes[nome]["pontos"] * pesos[nome] / 100 for nome in dimensoes
    )
    pontuacao = round(total)
    if pontuacao >= 70:
        faixa = "quente"
    elif pontuacao >= 40:
        faixa = "morno"
    else:
        faixa = "frio"
    return {
        "pontuacao": pontuacao,
        "faixa": faixa,
        "pesos": pesos,
        "dimensoes": dimensoes,
    }
