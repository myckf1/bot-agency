"""Bot SDR — prospecção digital e vendas com copywriting.

Pipeline COMPLETO de vendas (diferente do Caça-Clientes, que faz só a
prospecção inicial: segmentos + rascunho de abordagem):
- ICP e prospecção (provedores plugáveis; demo com dados fictícios);
- scoring de leads (encaixe, urgência, possibilidade de compra);
- copy comercial (e-mail, LinkedIn, proposta, follow-up);
- CRM (funil, próxima ação, histórico, CSV);
- campanhas com limite diário;
- aprovação humana antes de qualquer envio (o envio é simulado no MVP).

REGRAS (sem exceção):
- Este bot NUNCA envia sozinho: todo copy nasce como rascunho em
  revisão e o envio exige aprovação humana + credenciais.
- Nenhum dado é inventado: campo ausente fica ausente e é marcado.
- LGPD: lead sem origem dos dados e sem consentimento não entra.

Ações (campo `acao` na entrada; padrão: resumo):
- resumo: visão geral do funil e das métricas.
- pontuar_lead: lead_id (+ icp_id opcional) → pontuação 0–100.
- gerar_copy: lead_id, tipo (email/linkedin/proposta/follow_up), variacao.
- listar_leads: lista leads (filtro opcional `estagio`).
- metricas: funil, mensagens e aprovações.
- importar_demo: importa os leads fictícios do provedor demo.
"""

from app.bots.base import BotBase, campo_obrigatorio
from app.sdr import copygen, crm, prospeccao, scoring, store


class SDRBot(BotBase):
    nome = "sdr"
    descricao = (
        "Prospecção e vendas: ICP, scoring, copy, CRM, campanhas e aprovação "
        "humana (envio simulado no MVP; nunca envia sozinho)."
    )
    capacidades = ["prospeccao", "icp", "qualificacao", "copywriting", "crm", "campanhas"]
    palavras_chave = [
        "prospectar", "prospeccao", "prospecção", "lead", "leads", "icp",
        "cliente", "clientes", "ideal", "qualificar", "qualificacao",
        "qualificação", "copy", "copywriting", "funil", "crm", "campanha",
        "campanhas", "proposta", "propostas", "linkedin", "pipeline",
        "vendas", "sdr", "cadencia", "cadência", "pontuar", "pontuacao",
        "pontuação", "outreach", "email",
    ]
    papel = "Prospecção e vendas (SDR)"
    prioridade = 8
    # Sem skill própria: o copy segue o playbook customer_outreach
    # (dono principal: caca_clientes) e os playbooks de cold-email e
    # copywriting do marketingskills como referência.
    skills: list[str] = []

    def executar(self, entrada: dict) -> dict:
        acao = str(entrada.get("acao", "resumo")).lower()
        if acao == "resumo":
            return self._resumo()
        if acao == "pontuar_lead":
            return self._pontuar_lead(entrada)
        if acao == "gerar_copy":
            return self._gerar_copy(entrada)
        if acao == "listar_leads":
            return self._listar_leads(entrada)
        if acao == "metricas":
            return self._metricas()
        if acao == "importar_demo":
            return self._importar_demo(entrada)
        return self._erro(
            f"Ação desconhecida: '{acao}'. Use resumo, pontuar_lead, gerar_copy,"
            " listar_leads, metricas ou importar_demo.",
            {"acao": acao},
        )

    def _resumo(self) -> dict:
        funil = crm.resumo_funil()
        return self._resultado(
            f"SDR: {funil['total_leads']} lead(s) no funil, "
            f"{funil['por_estagio'].get('ganho', 0)} ganho(s).",
            {
                "acao": "resumo",
                "funil": funil,
                "envia_sozinho": False,
                "requer_aprovacao_humana": True,
                "envio_real": "não implementado no MVP (simulado)",
            },
        )

    def _pontuar_lead(self, entrada: dict) -> dict:
        lead_id = campo_obrigatorio(entrada, "lead_id")
        lead = store.buscar_lead(int(lead_id))
        if lead is None:
            return self._erro(f"Lead {lead_id} não encontrado.", {"lead_id": lead_id})
        icp = None
        if entrada.get("icp_id") is not None:
            icp = store.buscar_icp(int(entrada["icp_id"]))
        resultado = scoring.pontuar_lead(lead, icp)
        store.atualizar_lead(
            lead["id"], pontuacao=resultado["pontuacao"],
            detalhes_pontuacao=resultado)
        return self._resultado(
            f"Lead '{lead['nome']}' pontuado: {resultado['pontuacao']}/100 "
            f"({resultado['faixa']}).",
            {"acao": "pontuar_lead", "lead_id": lead["id"], **resultado},
        )

    def _gerar_copy(self, entrada: dict) -> dict:
        from app.sdr import compliance

        lead_id = campo_obrigatorio(entrada, "lead_id")
        lead = store.buscar_lead(int(lead_id))
        if lead is None:
            return self._erro(f"Lead {lead_id} não encontrado.", {"lead_id": lead_id})
        pode, motivo = compliance.pode_contatar(lead)
        if not pode:
            return self._erro(
                f"Copy recusado (compliance): {motivo}.", {"lead_id": lead_id})
        tipo = str(entrada.get("tipo", "email")).lower()
        variacao = int(entrada.get("variacao", 0))
        icp = None
        if entrada.get("icp_id") is not None:
            icp = store.buscar_icp(int(entrada["icp_id"]))
        try:
            rascunho = copygen.gerar_copy(lead, tipo, variacao, icp)
        except ValueError as erro:
            return self._erro(str(erro), {"lead_id": lead_id})
        mensagem = store.criar_mensagem(
            lead["id"], tipo, rascunho["assunto"], rascunho["corpo"], variacao=variacao)
        return self._resultado(
            f"Rascunho {tipo} pronto para '{lead['nome']}' (aguardando aprovação).",
            {"acao": "gerar_copy", "mensagem_id": mensagem["id"],
             "rascunho": rascunho, "enviado": False,
             "requer_aprovacao_humana": True},
        )

    def _listar_leads(self, entrada: dict) -> dict:
        leads = store.listar_leads(estagio=entrada.get("estagio"))
        return self._resultado(
            f"{len(leads)} lead(s) no CRM.",
            {"acao": "listar_leads", "total": len(leads), "leads": leads},
        )

    def _metricas(self) -> dict:
        funil = crm.resumo_funil()
        mensagens = store.listar_mensagens()
        return self._resultado(
            f"SDR: {funil['total_leads']} lead(s), {len(mensagens)} mensagem(ns) gerada(s).",
            {"acao": "metricas", "funil": funil, "total_mensagens": len(mensagens)},
        )

    def _importar_demo(self, entrada: dict) -> dict:
        candidatos = prospeccao.ProvedorDemo().buscar()
        criados, rejeitados = [], []
        for dados in candidatos:
            try:
                # Demo não tem consentimento: entra como lead não-contatável,
                # para testar o funil sem nenhum dado real.
                dados_demo = {**dados, "consentimento": False}
                store.criar_lead({**dados_demo, "origem_dados": "demo_ficticio"})
                criados.append(dados["empresa"])
            except Exception as erro:  # noqa: BLE001 - demo nunca deve quebrar
                rejeitados.append({"empresa": dados.get("empresa"), "motivo": str(erro)})
        return self._resultado(
            f"Demo: {len(criados)} lead(s) fictício(s) importado(s) (não-contatáveis).",
            {"acao": "importar_demo", "criados": criados, "rejeitados": rejeitados,
             "aviso": "Leads fictícios (domínios .invalid) — não podem ser contatados."},
        )
