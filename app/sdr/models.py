"""Modelos e constantes do SDR (prospecção digital e vendas).

O SDR é o pipeline completo de vendas da agência — diferente do
Caça-Clientes, que faz só a prospecção inicial (segmentos + rascunho de
abordagem). O SDR cuida do resto: ICP, scoring, copy, campanhas, CRM,
aprovação humana e compliance (LGPD).

Regra de ouro: o SDR NUNCA inventa fatos. Dado ausente fica ausente
(placeholder explícito `[DADO AUSENTE]` no copy) e é marcado como tal
no scoring. Nada é enviado sem aprovação humana explícita.
"""

import re

# ---------------------------------------------------------------- estágios

# Funil de vendas do CRM, em ordem. "ganho" e "perdido" são terminais
# (perdido pode reabrir voltando para "novo").
ESTAGIOS = ["novo", "contatado", "qualificado", "proposta", "negociacao", "ganho", "perdido"]

TRANSICOES_VALIDAS = {
    "novo": ["contatado", "perdido"],
    "contatado": ["qualificado", "perdido"],
    "qualificado": ["proposta", "perdido"],
    "proposta": ["negociacao", "perdido"],
    "negociacao": ["ganho", "perdido"],
    "ganho": [],
    "perdido": ["novo"],
}

# ---------------------------------------------------------------- mensagens

TIPOS_MENSAGEM = ["email", "linkedin", "proposta", "follow_up"]

# Estados da aprovação humana. Todo rascunho nasce "em_revisao": nada
# sai sem passar por aqui.
ESTADOS_APROVACAO = ["em_revisao", "aprovado", "editado", "descartado", "reagendado"]

# ---------------------------------------------------------------- campos

CAMPOS_LEAD = [
    "nome", "empresa", "setor", "regiao", "porte", "dor",
    "email", "telefone", "cargo",
]

CAMPOS_ICP = ["setor", "regiao", "porte", "dor"]

PLACEHOLDER_AUSENTE = "[DADO AUSENTE]"

# Palavras que indicam urgência na dor do lead (para o scoring).
PALAVRAS_URGENCIA = [
    "urgente", "urgencia", "agora", "preciso", "precisamos", "perdendo",
    "prazo", "imediato", "imediata", "rapido", "rápido", "ontem", "ainda hoje",
]

# Cargos que indicam poder de decisão.
CARGOS_DECISAO = [
    "ceo", "diretor", "diretora", "gerente", "dono", "dona", "socio",
    "sócio", "socia", "sócia", "fundador", "fundadora", "presidente",
    "head", "coordenador", "coordenadora",
]

# Domínios reservados para dados de demonstração (RFC 2606): nunca são
# endereços reais.
DOMINIOS_DEMO = ("invalid", "exemplo.invalid", "example.invalid")


def validar_email_formato(email: str) -> bool:
    """Só verifica o formato (nunca diz que o e-mail existe de verdade)."""
    if not email or not isinstance(email, str):
        return False
    padrao = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    return re.match(padrao, email.strip()) is not None


def eh_dado_demo(valor: str | None) -> bool:
    """True se o valor é dado fictício de demonstração."""
    if not valor or not isinstance(valor, str):
        return False
    texto = valor.lower()
    return any(dom in texto for dom in DOMINIOS_DEMO) or "demonstra" in texto


def campo_status(valor, confianca: str | None = None) -> str:
    """Classifica um campo: 'certa', 'incerta' ou 'ausente'.

    - ausente: valor vazio ou None.
    - incerta: veio de enriquecimento (o cadastro marca a confiança).
    - certa: informado diretamente pelo usuário no cadastro.
    """
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return "ausente"
    return confianca if confianca in ("certa", "incerta") else "certa"
