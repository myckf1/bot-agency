"""Prospecção: provedores plugáveis de leads.

Um provedor é qualquer classe com `buscar(icp)` (devolve leads
candidatos) e `enriquecer(lead)` (completa campos com dados públicos).

Provedores embutidos (MVP):
- ProvedorCSV: importa linhas de uma planilha/CSV fornecida pelo usuário.
- ProvedorDemo: devolve empresas FICTÍCIAS marcadas como demonstração
  (domínios .invalid, que nunca existem) — serve para testar o funil
  sem nenhum dado real.

O QUE NÃO EXISTE AQUI (de propósito):
- scraping não autorizado, login com senha de terceiros, coleta de
  dados sensíveis, compra de base de dados. Empresa real só entra por
  API autorizada (o provedor recebe a credencial por variável de
  ambiente) ou por importação manual do usuário.
"""

import csv
import io
import re
import socket

from app.sdr.models import eh_dado_demo, validar_email_formato


def validar_email(email: str, verificar_dominio: bool = False) -> dict:
    """Valida um e-mail ANTES do envio (sem enviar nada).

    - formato_ok: regex de formato.
    - dominio_ok: True/False quando `verificar_dominio=True` (consulta DNS
      via socket); None quando não verificado.
    - status: valido | formato_invalido | dominio_inexistente | nao_verificado.
    """
    email = (email or "").strip()
    if not validar_email_formato(email):
        return {"email": email, "formato_ok": False, "dominio_ok": None,
                "status": "formato_invalido"}
    dominio_ok = None
    if verificar_dominio:
        dominio = email.split("@")[-1]
        try:
            socket.getaddrinfo(dominio, None)
            dominio_ok = True
        except (socket.gaierror, UnicodeError):
            dominio_ok = False
    status = "valido" if dominio_ok is not False else "dominio_inexistente"
    if dominio_ok is None:
        status = "nao_verificado"
    return {"email": email, "formato_ok": True, "dominio_ok": dominio_ok,
            "status": status}


class ProvedorBase:
    """Interface de um provedor de prospecção."""

    nome = "base"

    def buscar(self, icp: dict | None = None) -> list[dict]:
        raise NotImplementedError("Cada provedor implementa buscar()")

    def enriquecer(self, lead: dict) -> dict:
        """Completa campos ausentes com dados públicos. O que vier daqui
        é marcado como 'incerta' (nunca como certeza)."""
        return lead


class ProvedorCSV(ProvedorBase):
    """Importa leads de linhas de CSV (cabeçalho: nome,empresa,setor,
    regiao,porte,dor,email,telefone,cargo,origem_dados,consentimento).

    Linhas sem nome/empresa, sem origem_dados ou sem consentimento são
    rejeitadas com o motivo — nunca entram no CRM pela metade.
    """

    nome = "csv"

    @staticmethod
    def linhas_de_texto(texto_csv: str) -> list[dict]:
        leitor = csv.DictReader(io.StringIO(texto_csv))
        return [dict(linha) for linha in leitor if any(linha.values())]

    def importar(self, linhas: list[dict]) -> dict:
        importados, rejeitados = [], []
        for indice, linha in enumerate(linhas, start=1):
            linha = {str(k).strip().lower(): (v or "").strip()
                     for k, v in linha.items() if k is not None}
            motivos = []
            if not linha.get("nome"):
                motivos.append("nome ausente")
            if not linha.get("empresa"):
                motivos.append("empresa ausente")
            if not linha.get("origem_dados"):
                motivos.append("origem_dados ausente (LGPD)")
            if linha.get("consentimento", "").lower() not in ("sim", "true", "1", "yes"):
                motivos.append("consentimento ausente ou negado")
            if linha.get("email") and not validar_email_formato(linha["email"]):
                motivos.append("e-mail com formato inválido")
            if motivos:
                rejeitados.append({"linha": indice, "motivos": motivos})
                continue
            importados.append({
                "nome": linha["nome"],
                "empresa": linha["empresa"],
                "setor": linha.get("setor", ""),
                "regiao": linha.get("regiao", ""),
                "porte": linha.get("porte", ""),
                "dor": linha.get("dor", ""),
                "email": linha.get("email", ""),
                "telefone": linha.get("telefone", ""),
                "cargo": linha.get("cargo", ""),
                "origem_dados": linha["origem_dados"],
                "consentimento": True,
                "confianca": {},
            })
        return {"importados": importados, "rejeitados": rejeitados}

    def buscar(self, icp: dict | None = None) -> list[dict]:
        # O CSV não "busca": ele só importa o que o usuário forneceu.
        return []


class ProvedorDemo(ProvedorBase):
    """Empresas FICTÍCIAS para testar o funil sem dado real.

    Domínios .invalid (RFC 2606) e e-mails @empresa-exemplo-N.invalid:
    nunca são endereços reais, e o consentimento é False — esses leads
    não podem ser contatados (a compliance barra).
    """

    nome = "demo"

    EMPRESAS = [
        {"nome": "Ana Demo", "empresa": "Empresa Exemplo 1 (DEMONSTRAÇÃO)",
         "setor": "suplementos", "regiao": "Recife-PE", "porte": "pequena",
         "dor": "Precisamos vender mais e com urgência.",
         "email": "contato@empresa-exemplo-1.invalid", "telefone": "",
         "cargo": "Gerente de marketing"},
        {"nome": "Bruno Demo", "empresa": "Empresa Exemplo 2 (DEMONSTRAÇÃO)",
         "setor": "beleza", "regiao": "São Paulo-SP", "porte": "media",
         "dor": "Lançamento novo sem verba de mídia.",
         "email": "contato@empresa-exemplo-2.invalid", "telefone": "(11) 90000-0000",
         "cargo": "CEO"},
        {"nome": "Carla Demo", "empresa": "Empresa Exemplo 3 (DEMONSTRAÇÃO)",
         "setor": "casa", "regiao": "Caruaru-PE", "porte": "pequena",
         "dor": "Queremos aparecer no TikTok.",
         "email": "contato@empresa-exemplo-3.invalid", "telefone": "",
         "cargo": ""},
    ]

    def buscar(self, icp: dict | None = None) -> list[dict]:
        candidatos = []
        for empresa in self.EMPRESAS:
            if icp and icp.get("setor") and empresa["setor"] != icp["setor"]:
                continue
            candidatos.append({
                **empresa,
                "origem_dados": "demo_ficticio",
                "consentimento": False,
                "confianca": {campo: "incerta" for campo in empresa},
                "demo": True,
            })
        return candidatos

    def enriquecer(self, lead: dict) -> dict:
        # A demo só completa o que está ausente e marca como incerta.
        lead = dict(lead)
        confianca = dict(lead.get("confianca") or {})
        for campo in ("setor", "regiao", "porte"):
            if not (lead.get(campo) or "").strip():
                lead[campo] = "não informado (demo)"
                confianca[campo] = "incerta"
        lead["confianca"] = confianca
        lead["origem_enriquecimento"] = "demo_ficticio"
        return lead


def provedor_por_nome(nome: str) -> ProvedorBase:
    """Resolve o provedor pelo nome. Provedor de API real (credencial por
    variável de ambiente) entra aqui no futuro — hoje só csv e demo."""
    if nome == "csv":
        return ProvedorCSV()
    if nome == "demo":
        return ProvedorDemo()
    raise ValueError(f"Provedor desconhecido: '{nome}'. Use 'csv' ou 'demo'.")
