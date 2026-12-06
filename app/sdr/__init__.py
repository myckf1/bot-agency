"""Pacote SDR — prospecção digital e vendas com copywriting.

Pipeline completo de vendas (diferente do Caça-Clientes, que faz só a
prospecção inicial): ICP, scoring, copy, campanhas, CRM, aprovação
humana e compliance (LGPD). Nada é enviado sem aprovação explícita.
"""

from app.sdr import compliance, copygen, crm, envio, prospeccao, scoring, store

__all__ = ["compliance", "copygen", "crm", "envio", "prospeccao", "scoring", "store"]
