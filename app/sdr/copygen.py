"""Gerador de copy comercial em pt-BR (e-mail, LinkedIn, proposta, follow-up).

Regras (sem exceção):
- Só usa dados do lead/ICP fornecidos. Dado ausente vira o placeholder
  explícito `[DADO AUSENTE]` — nunca inventa nome, número, resultado
  ou contato.
- Variação anti-repetição: o parâmetro `variacao` gira as aberturas,
  assuntos e fechamentos (rodízio determinístico), para campanhas não
  mandarem sempre o mesmo texto.
- O copy gerado é um RASCUNHO: ele nasce aguardando aprovação humana
  (ver app/sdr/compliance.py). Nada é enviado por aqui.
"""

from app.sdr.models import PLACEHOLDER_AUSENTE

ABERTURAS_EMAIL = [
    "Olá, {nome}! Vi que a {empresa} atua com {setor} e resolvi escrever.",
    "Oi, {nome} — acompanho a {empresa} e notei um ponto que pode ajudar vocês.",
    "Olá, {nome}. Trabalho com empresas de {setor} e tenho uma ideia para a {empresa}.",
]

ASSUNTOS_EMAIL = [
    "Uma ideia para a {empresa} ({setor})",
    "{nome}, dá para resolver {dor_curta}?",
    "Parceria rápida — {empresa}",
]

FECHAMENTOS_EMAIL = [
    "Posso te mandar um resumo de 2 minutos? Se fizer sentido, a gente marca uma conversa.",
    "Se quiser, respondo com mais detalhes — sem compromisso.",
    "Topa uma conversa curta nesta semana? Me diz o melhor horário.",
]

ABERTURAS_LINKEDIN = [
    "Oi, {nome}! Vi seu perfil e o trabalho da {empresa} com {setor}.",
    "Olá, {nome} — cheguei até você pelo trabalho da {empresa}.",
]

ABERTURAS_FOLLOW_UP = [
    "Oi, {nome} — passando para retomar minha mensagem sobre a {empresa}.",
    "Olá, {nome}! Sei que a caixa de entrada anda cheia — retomo aqui rapidinho.",
    "{nome}, só um lembrete curto sobre minha mensagem anterior.",
]

CORPO_PROPOSTA_SECOES = [
    ("O desafio", "A {empresa} enfrenta {dor}."),
    ("A proposta", "Ajudamos empresas de {setor} em {regiao} a resolver {dor} com {solucao}."),
    ("Próximo passo", "Conversa de 20 minutos para alinhar escopo e valores. {fechamento}"),
]


def _valor(lead: dict, campo: str, padrao: str = "") -> str:
    """Lê um campo do lead; ausente vira placeholder explícito."""
    valor = (lead.get(campo) or "").strip()
    return valor if valor else (padrao or PLACEHOLDER_AUSENTE)


def _dor_curta(lead: dict) -> str:
    dor = (lead.get("dor") or "").strip()
    if not dor:
        return PLACEHOLDER_AUSENTE
    return dor if len(dor) <= 60 else dor[:57].rstrip() + "..."


def _rodizio(lista: list, variacao: int) -> str:
    return lista[variacao % len(lista)]


def _contexto(lead: dict, icp: dict | None = None) -> dict:
    return {
        "nome": _valor(lead, "nome"),
        "empresa": _valor(lead, "empresa"),
        "setor": _valor(lead, "setor") if lead.get("setor") else (
            (icp or {}).get("setor", "") or PLACEHOLDER_AUSENTE),
        "regiao": _valor(lead, "regiao") if lead.get("regiao") else (
            (icp or {}).get("regiao", "") or PLACEHOLDER_AUSENTE),
        "dor": _valor(lead, "dor"),
        "dor_curta": _dor_curta(lead),
        "cargo": _valor(lead, "cargo"),
        "solucao": (icp or {}).get("solucao", "") or PLACEHOLDER_AUSENTE,
    }


def _placeholders_ausentes(ctx: dict, tipo: str) -> list:
    """Campos ausentes que o copy REALMENTE usou (cada tipo usa só alguns)."""
    usados = {
        "email": ("nome", "empresa", "setor", "regiao", "dor", "dor_curta"),
        "linkedin": ("nome", "empresa", "setor", "dor"),
        "proposta": ("empresa", "setor", "regiao", "dor", "solucao"),
        "follow_up": ("nome", "empresa", "dor_curta"),
    }
    campos = usados.get(tipo, ())
    ausentes = set()
    for campo in campos:
        if ctx.get(campo) == PLACEHOLDER_AUSENTE:
            ausentes.add("dor" if campo == "dor_curta" else campo)
    return sorted(ausentes)


def gerar_copy(lead: dict, tipo: str = "email", variacao: int = 0,
               icp: dict | None = None) -> dict:
    """Gera um rascunho de copy. Tipos: email, linkedin, proposta, follow_up."""
    tipo = (tipo or "email").lower()
    if tipo not in ("email", "linkedin", "proposta", "follow_up"):
        raise ValueError(
            f"Tipo de copy desconhecido: '{tipo}'. Use email, linkedin, proposta ou follow_up.")
    ctx = _contexto(lead, icp)
    abertura = _rodizio(
        ABERTURAS_EMAIL if tipo == "email"
        else ABERTURAS_LINKEDIN if tipo == "linkedin"
        else ABERTURAS_FOLLOW_UP if tipo == "follow_up"
        else ABERTURAS_EMAIL,
        variacao,
    ).format(**ctx)
    fechamento = _rodizio(FECHAMENTOS_EMAIL, variacao)

    if tipo == "email":
        assunto = _rodizio(ASSUNTOS_EMAIL, variacao).format(**ctx)
        dor_texto = ctx["dor"]
        if dor_texto != PLACEHOLDER_AUSENTE and dor_texto[:1].isupper():
            dor_texto = dor_texto[:1].lower() + dor_texto[1:]
        corpo = (
            f"{abertura}\n\n"
            f"Percebi que {dor_texto} pode estar custando tempo e dinheiro para "
            f"empresas como a {ctx['empresa']}. Trabalhamos com {ctx['setor']} em "
            f"{ctx['regiao']} justamente nisso.\n\n"
            f"{fechamento}\n\n"
            f"Atenciosamente,\nMike Ofertas — {PLACEHOLDER_AUSENTE if ctx['nome'] == PLACEHOLDER_AUSENTE else 'equipe comercial'}"
        )
    elif tipo == "linkedin":
        assunto = ""
        corpo = (
            f"{abertura}\n\n"
            f"Vi que {ctx['dor']} é um tema aí — ajudamos empresas de {ctx['setor']} "
            f"com isso. Se fizer sentido, te mando um resumo curto. Pode ser?"
        )
    elif tipo == "proposta":
        assunto = f"Proposta comercial — {ctx['empresa']}"
        secoes = "\n\n".join(
            f"{titulo}\n{texto.format(**ctx, fechamento=fechamento)}"
            for titulo, texto in CORPO_PROPOSTA_SECOES
        )
        corpo = f"Proposta para {ctx['empresa']} ({ctx['setor']} — {ctx['regiao']})\n\n{secoes}"
    else:  # follow_up
        assunto = f"Retomando — {ctx['empresa']}"
        corpo = (
            f"{abertura}\n\n"
            f"Na minha mensagem anterior falei sobre {ctx['dor_curta']}. Continuo à "
            f"disposição para uma conversa curta quando for o melhor momento para você.\n\n"
            f"{fechamento}"
        )
    return {
        "tipo": tipo,
        "assunto": assunto,
        "corpo": corpo,
        "variacao": variacao,
        "placeholders_ausentes": _placeholders_ausentes(ctx, tipo),
        "aviso": (
            "Rascunho — revise antes de aprovar. Campos marcados com "
            f"{PLACEHOLDER_AUSENTE} precisam ser preenchidos com dados reais."
            if _placeholders_ausentes(ctx, tipo) else
            "Rascunho — revise antes de aprovar."
        ),
    }
