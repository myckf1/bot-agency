"""Bot da Central de Atendimento: a caixa de entrada unificada como bot.

O gerente pode mandar tarefas para cá (capacidade `central`): resumir a
fila, simular a chegada de uma mensagem, transferir uma conversa ou
listar o que aguarda humano. O trabalho pesado vive no pacote
app/central/ — este bot é só a porta de entrada do orquestrador.

Nunca envia nada sozinho: a resposta automática passa pelo motor
(app/central/motor.py) e o envio real passa pelo adaptador, que no MVP
só registra envio simulado.
"""

from app.bots.base import BotBase, campo_obrigatorio
from app.central import adaptadores, metricas, models, motor, store


class CentralBot(BotBase):
    nome = "central"
    descricao = ("Caixa de entrada unificada (WhatsApp, Instagram, Facebook, "
                 "Telegram, webchat): recebe, responde dentro de limites e "
                 "transfere para humano o que é complexo ou sensível.")
    capacidades = ["central", "inbox", "fluxos", "canais"]
    palavras_chave = ["central", "inbox", "conversa", "whatsapp",
                      "instagram", "telegram", "facebook", "webchat", "fila",
                      "fluxo", "transferir"]
    papel = "Central de Atendimento"
    prioridade = 8
    # Sem skill própria (como o SDR): segue o playbook customer_outreach
    # como referência — o dono principal continua sendo o caca_clientes.
    skills = []

    def executar(self, entrada: dict) -> dict:
        acao = entrada.get("acao", "resumo")
        if acao == "resumo":
            return self._resultado(
                "Resumo da Central de Atendimento.",
                metricas.resumo())
        if acao == "responder":
            canal_tipo = campo_obrigatorio(entrada, "canal_tipo")
            identificador = campo_obrigatorio(entrada, "identificador")
            texto = campo_obrigatorio(entrada, "texto")
            canal = store.buscar_canal_por_tipo(canal_tipo)
            if canal is None:
                canal = store.criar_canal(
                    models.CANAL_NOMES.get(canal_tipo, canal_tipo),
                    canal_tipo, "mock")
            recebido = adaptadores.adaptador_para(canal_tipo).receber(
                canal["id"], identificador, texto, nome=entrada.get("nome", ""))
            if not recebido.get("ok"):
                return self._erro(recebido.get("erro", "Falha ao receber."))
            decisao = motor.processar_entrada(recebido["conversa"]["id"], texto)
            return self._resultado(
                "Mensagem recebida e processada pela Central.",
                {"conversa_id": recebido["conversa"]["id"],
                 "contato_id": recebido["contato"]["id"],
                 "decisao": decisao})
        if acao == "transferir":
            conversa_id = campo_obrigatorio(entrada, "conversa_id")
            motivo = campo_obrigatorio(entrada, "motivo")
            resultado = motor.transferir_para_humano(
                int(conversa_id), motivo, fila=entrada.get("fila"))
            if not resultado.get("ok"):
                return self._erro(resultado.get("erro", "Falha ao transferir."))
            return self._resultado("Conversa transferida para humano.", resultado)
        if acao == "listar_fila":
            fila = entrada.get("fila")
            conversas = store.listar_conversas(status="aguardando_humano", fila=fila)
            return self._resultado(
                f"{len(conversas)} conversa(s) aguardando humano.",
                {"total": len(conversas),
                 "conversas": [{**c, "contato": store.buscar_contato(c["contato_id"])}
                               for c in conversas]})
        return self._erro(
            f"Ação desconhecida: '{acao}'. Use: resumo, responder, transferir, listar_fila.")
