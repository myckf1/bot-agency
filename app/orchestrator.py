"""Gerente / Orquestrador da agência (v2).

Responsabilidades:
- receber tarefas e colocá-las na fila (estado "pendente");
- PLANEJAR cada tarefa: dividir em subtarefas ordenadas com dependências
  e prioridades (`app/planejador.py`) e registrar a decisão;
- ANALISAR cada subtarefa (capacidade + palavras-chave do título/
  descrição) e escolher o bot certo entre os ativos (ver `analisar_rota`);
- acompanhar o estado: pendente -> em_execução -> concluída / falhou /
  cancelada, mais `aguardando_aprovacao` quando um passo precisa do humano;
- pausar para aprovação humana e retomar depois da decisão;
- registrar logs e decisões de cada passo;
- permitir repetir (retry) e cancelar tarefas.
"""

import json
import re
import unicodedata

from app import registry, store
from app.planejador import planejar


def _normalizar_texto(texto: str) -> str:
    """Minúsculas, sem acento e só letras/números/espaços."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", texto)


def _palavras(texto: str) -> set:
    """Conjunto de palavras normalizadas de um texto."""
    return set(re.findall(r"[a-z0-9]+", _normalizar_texto(texto)))


class Orquestrador:
    """Gerente que distribui tarefas entre os bots da agência."""

    def __init__(self) -> None:
        store.init_db()
        registry.sincronizar_bots()

    # ------------------------------------------------------------ criação

    def criar_tarefa(
        self, titulo: str, capacidade: str, descricao: str = "", entrada: dict | None = None
    ) -> dict:
        """Cria a tarefa na fila como pendente e registra o recebimento."""
        tarefa = store.criar_tarefa(
            titulo=titulo,
            descricao=descricao,
            capacidade=capacidade,
            entrada=entrada or {},
        )
        store.registrar_log(
            tarefa["id"], "info", f"Tarefa recebida: '{titulo}' (capacidade: {capacidade})"
        )
        return tarefa

    # ------------------------------------------------------------ roteamento

    def analisar_rota(self, capacidade: str, titulo: str = "", descricao: str = "") -> dict:
        """Analisa a tarefa e pontua cada bot ativo.

        Pontuação por bot:
        - +10 se a capacidade pedida está nas capacidades do bot;
        - +2 por palavra-chave do bot encontrada no título/descrição;
        - desempate: maior prioridade, depois nome (ordem alfabética).

        Sem capacidade e sem palavra-chave, nenhum bot pontua e a tarefa
        falha com explicação (o gerente nunca inventa um executor).
        """
        palavras = _palavras(f"{titulo} {descricao}")
        candidatos = []
        for bot in store.listar_bots(somente_ativos=True):
            pontos = 0
            motivos = []
            if capacidade in bot["capacidades"]:
                pontos += 10
                motivos.append(f"capacidade '{capacidade}'")
            classe = registry.CLASSES_DISPONIVEIS.get(bot["nome"])
            chaves = getattr(classe, "palavras_chave", []) if classe else []
            # Normaliza e deduplica: "relatório" e "relatorio" contam uma vez só.
            chaves_norm = {_normalizar_texto(p).strip() for p in chaves}
            achadas = sorted(chaves_norm & palavras)
            if achadas:
                pontos += 2 * len(achadas)
                motivos.append(f"palavras-chave: {', '.join(achadas)}")
            candidatos.append(
                {
                    "bot": bot["nome"],
                    "pontos": pontos,
                    "prioridade": bot["prioridade"],
                    "motivos": motivos,
                }
            )
        # Maior pontuação vence; em empate, maior prioridade; depois nome A-Z.
        candidatos.sort(key=lambda c: (-c["pontos"], -c["prioridade"], c["bot"]))
        escolhido = candidatos[0] if candidatos and candidatos[0]["pontos"] > 0 else None
        return {
            "capacidade": capacidade,
            "palavras_encontradas": sorted(palavras),
            "candidatos": candidatos,
            "escolhido": escolhido["bot"] if escolhido else None,
            "pontuacao_escolhido": escolhido["pontos"] if escolhido else 0,
            "motivos_escolhido": escolhido["motivos"] if escolhido else [],
        }

    def escolher_bot(self, capacidade: str, titulo: str = "", descricao: str = "") -> dict | None:
        """Bot escolhido pela análise de rota (None se nenhum pontuar)."""
        analise = self.analisar_rota(capacidade, titulo, descricao)
        if analise["escolhido"] is None:
            return None
        return store.buscar_bot(analise["escolhido"])

    # ------------------------------------------------------------ planejamento

    def _garantir_plano(self, tarefa: dict) -> list:
        """Cria as subtarefas da tarefa (uma vez) e registra a decisão."""
        existentes = store.listar_subtarefas(tarefa["id"])
        if existentes:
            return existentes
        passos = planejar(tarefa["titulo"], tarefa["descricao"], tarefa["capacidade"], tarefa["entrada"])
        criadas = []
        for passo in passos:
            criadas.append(store.criar_subtarefa(
                tarefa_id=tarefa["id"],
                ordem=passo["ordem"],
                titulo=passo["titulo"],
                bot_id=passo["bot"],
                capacidade=passo["capacidade"],
                entrada=passo["entrada"],
                depende_de=passo["depende_de"],
                prioridade=passo["prioridade"],
            ))
        store.registrar_decisao(
            tarefa["id"], "gerente",
            f"Dividiu a tarefa em {len(criadas)} subtarefa(s)",
            "plano: " + "; ".join(f"{p['ordem']}. {p['titulo']} -> {p['bot'] or 'a rotear'}" for p in passos),
        )
        store.registrar_log(
            tarefa["id"], "info", f"Plano do Gerente: {len(criadas)} subtarefa(s)"
        )
        return criadas

    def _proxima_subtarefa(self, subtarefas: list) -> dict | None:
        """Próxima subtarefa executável (pendente, dependências concluídas)."""
        concluidas = {s["ordem"] for s in subtarefas if s["estado"] == "concluída"}
        for subtarefa in sorted(subtarefas, key=lambda s: s["ordem"]):
            if subtarefa["estado"] != "pendente":
                continue
            if all(ordem in concluidas for ordem in subtarefa["depende_de"]):
                return subtarefa
        return None

    def _escolher_executor(self, subtarefa: dict) -> tuple[dict | None, dict]:
        """Bot executor da subtarefa + a análise de rota (sempre registrada).

        O bot do plano tem prioridade (capacidade explícita ou regra do
        Gerente); se ele estiver inativo ou ausente, vale a análise de
        rota. O gerente nunca inventa executor: sem bot, devolve
        (None, analise) para a subtarefa falhar explicando.
        """
        analise = self.analisar_rota(subtarefa["capacidade"], subtarefa["titulo"], "")
        nome = subtarefa.get("bot_id")
        if nome:
            bot = store.buscar_bot(nome)
            if bot and bot["ativo"]:
                if analise["escolhido"] != nome:
                    analise["escolhido"] = nome
                    analise["pontuacao_escolhido"] = 10
                    analise["motivos_escolhido"] = ["plano do Gerente"]
                return bot, analise
        if analise["escolhido"] is None:
            return None, analise
        return store.buscar_bot(analise["escolhido"]), analise

    def _entrada_da_subtarefa(self, subtarefa: dict, concluidas: list) -> dict:
        """Entrada pronta para executar (injeta o resumo anterior se pedido)."""
        entrada = dict(subtarefa["entrada"] or {})
        if entrada.pop("usar_resumo_anterior", None):
            resumo = [
                {
                    "subtarefa": s["titulo"],
                    "bot": s["bot_id"],
                    "resumo": (s.get("resultado") or {}).get("resumo", ""),
                }
                for s in concluidas
            ]
            entrada["conteudo"] = json.dumps(resumo, ensure_ascii=False)
        return entrada

    # ------------------------------------------------------------ execução

    def processar_tarefa(self, tarefa_id: int) -> dict:
        """Executa uma tarefa (suas subtarefas, em ordem) e atualiza estados."""
        tarefa = store.buscar_tarefa(tarefa_id)
        if tarefa is None:
            raise ValueError(f"Tarefa {tarefa_id} não existe")
        if tarefa["estado"] not in ("pendente", "falhou", "aguardando_aprovacao"):
            return tarefa  # já concluída, em execução ou cancelada: não reprocessa

        subtarefas = self._garantir_plano(tarefa)
        while True:
            subtarefas = store.listar_subtarefas(tarefa_id)
            proxima = self._proxima_subtarefa(subtarefas)
            if proxima is None:
                return self._fechar_tarefa(tarefa_id)
            resultado = self._executar_subtarefa(tarefa_id, proxima)
            if resultado == "pausou":
                return store.buscar_tarefa(tarefa_id)
            if resultado == "falhou":
                return store.buscar_tarefa(tarefa_id)

    def _executar_subtarefa(self, tarefa_id: int, subtarefa: dict) -> str:
        """Executa uma subtarefa. Devolve 'ok', 'pausou' ou 'falhou'."""
        bot, analise = self._escolher_executor(subtarefa)
        if bot is None:
            mensagem = (
                f"Nenhum bot ativo combina com a capacidade '{subtarefa['capacidade']}' "
                "nem com as palavras da subtarefa. Ative um bot adequado ou cadastre um novo."
            )
            store.atualizar_subtarefa(subtarefa["id"], estado="falhou", erro=mensagem)
            store.atualizar_tarefa(tarefa_id, estado="falhou", erro=mensagem)
            store.registrar_log(tarefa_id, "erro", mensagem)
            return "falhou"

        motivos = ", ".join(analise["motivos_escolhido"]) or "sem palavra-chave"
        store.atualizar_tarefa(tarefa_id, roteamento=analise)
        if analise["motivos_escolhido"] == ["plano do Gerente"]:
            store.registrar_decisao(
                tarefa_id, "gerente",
                f"Subtarefa {subtarefa['ordem']} -> bot '{bot['nome']}'",
                "plano do Gerente (capacidade explícita ou regra de decomposição)",
                subtarefa_id=subtarefa["id"],
            )
        else:
            store.registrar_decisao(
                tarefa_id, "gerente",
                f"Subtarefa {subtarefa['ordem']} -> bot '{bot['nome']}'",
                f"capacidade '{subtarefa['capacidade']}' + {motivos}",
                subtarefa_id=subtarefa["id"],
            )
        concluidas = [s for s in store.listar_subtarefas(tarefa_id) if s["estado"] == "concluída"]
        entrada = self._entrada_da_subtarefa(subtarefa, concluidas)

        store.atualizar_subtarefa(subtarefa["id"], estado="em_execução", bot_id=bot["nome"])
        store.atualizar_tarefa(tarefa_id, estado="em_execução", bot_id=bot["nome"])
        store.registrar_log(
            tarefa_id, "info",
            f"Subtarefa {subtarefa['ordem']} '{subtarefa['titulo']}' -> bot '{bot['nome']}'",
        )
        try:
            instancia = registry.instanciar(bot["nome"])
            resultado = instancia.executar(entrada)
        except Exception as erro:  # o bot quebrou: registra e marca falha
            store.atualizar_subtarefa(subtarefa["id"], estado="falhou", erro=str(erro))
            store.atualizar_tarefa(tarefa_id, estado="falhou", erro=str(erro))
            store.registrar_log(tarefa_id, "erro", f"Bot '{bot['nome']}' falhou: {erro}")
            return "falhou"

        if not resultado.get("ok"):
            erro = resultado.get("resumo", "Falha sem detalhe")
            store.atualizar_subtarefa(subtarefa["id"], estado="falhou", erro=erro, resultado=resultado)
            store.atualizar_tarefa(tarefa_id, estado="falhou", erro=erro)
            store.registrar_log(tarefa_id, "erro", f"Bot '{bot['nome']}' devolveu erro: {erro}")
            return "falhou"

        # O resultado pede aprovação humana?
        detalhes = resultado.get("detalhes") or {}
        if detalhes.get("requer_aprovacao_humana"):
            aprovacao = store.criar_aprovacao(
                tarefa_id=tarefa_id,
                subtarefa_id=subtarefa["id"],
                ferramenta=f"{bot['nome']}:{entrada.get('acao', 'executar')}",
                descricao=resultado.get("resumo", ""),
                payload=detalhes,
            )
            store.registrar_log(
                tarefa_id, "info",
                f"Aprovação {aprovacao['id']} criada: '{resultado.get('resumo', '')}' "
                "(aguardando humano)",
            )
            restantes = [
                s for s in store.listar_subtarefas(tarefa_id)
                if s["estado"] in ("pendente", "em_execução") and s["id"] != subtarefa["id"]
            ]
            if restantes:
                # Ainda há trabalho depois: pausa a tarefa.
                store.atualizar_subtarefa(
                    subtarefa["id"], estado="aguardando_aprovacao", resultado=resultado
                )
                store.atualizar_tarefa(tarefa_id, estado="aguardando_aprovacao")
                return "pausou"
            # Era o último passo: conclui a subtarefa e a aprovação fica
            # pendente para o humano decidir depois (não trava a tarefa).
            store.atualizar_subtarefa(subtarefa["id"], estado="concluída", resultado=resultado)
            store.registrar_log(
                tarefa_id, "info", f"Subtarefa {subtarefa['ordem']} concluída: {resultado.get('resumo')}"
            )
            return "ok"

        store.atualizar_subtarefa(subtarefa["id"], estado="concluída", resultado=resultado)
        store.registrar_log(
            tarefa_id, "info", f"Subtarefa {subtarefa['ordem']} concluída: {resultado.get('resumo')}"
        )
        return "ok"

    def _fechar_tarefa(self, tarefa_id: int) -> dict:
        """Fecha a tarefa conforme o estado das subtarefas."""
        subtarefas = store.listar_subtarefas(tarefa_id)
        if subtarefas and all(s["estado"] == "concluída" for s in subtarefas):
            if len(subtarefas) == 1:
                # Tarefa simples: o resultado da tarefa É o resultado do bot
                # (compatível com a API antiga: resultado["ok"], ["detalhes"]).
                resultado_final = subtarefas[0].get("resultado") or {}
            else:
                resultado_final = {
                    "resumo": f"Tarefa concluída: {len(subtarefas)} subtarefa(s) executada(s).",
                    "subtarefas": [
                        {"ordem": s["ordem"], "titulo": s["titulo"], "bot": s["bot_id"],
                         "resumo": (s.get("resultado") or {}).get("resumo", "")}
                        for s in subtarefas
                    ],
                }
            store.atualizar_tarefa(tarefa_id, estado="concluída", resultado=resultado_final)
            store.registrar_log(tarefa_id, "info", f"Concluída: {resultado_final.get('resumo', '')}")
            return store.buscar_tarefa(tarefa_id)
        if any(s["estado"] == "aguardando_aprovacao" for s in subtarefas):
            return store.buscar_tarefa(tarefa_id)
        if any(s["estado"] == "falhou" for s in subtarefas):
            falha = next(s for s in subtarefas if s["estado"] == "falhou")
            store.atualizar_tarefa(tarefa_id, estado="falhou", erro=falha.get("erro") or "Subtarefa falhou")
            return store.buscar_tarefa(tarefa_id)
        if any(s["estado"] == "cancelada" for s in subtarefas):
            store.atualizar_tarefa(tarefa_id, estado="cancelada")
            return store.buscar_tarefa(tarefa_id)
        return store.buscar_tarefa(tarefa_id)

    def processar_pendentes(self) -> list[dict]:
        """Processa todas as tarefas pendentes, na ordem de chegada."""
        return [self.processar_tarefa(t["id"]) for t in store.listar_tarefas(estado="pendente")]

    # ------------------------------------------------------------ aprovação

    def aprovar_tarefa(self, tarefa_id: int, decidido_por: str = "") -> dict:
        """Aprova a aprovação pendente mais antiga e retoma a tarefa."""
        tarefa = store.buscar_tarefa(tarefa_id)
        if tarefa is None:
            raise ValueError(f"Tarefa {tarefa_id} não existe")
        pendentes = store.listar_aprovacoes(estado="pendente", tarefa_id=tarefa_id)
        if not pendentes:
            raise ValueError(f"Tarefa {tarefa_id} não tem aprovação pendente")
        aprovacao = pendentes[-1]  # a mais antiga (lista vem em ordem decrescente)
        store.decidir_aprovacao(aprovacao["id"], "aprovada", decidido_por)
        store.registrar_decisao(
            tarefa_id, decidido_por or "humano",
            f"Aprovou a aprovação {aprovacao['id']} ({aprovacao['ferramenta']})",
            "decisão humana no dashboard",
            subtarefa_id=aprovacao["subtarefa_id"],
        )
        store.registrar_log(tarefa_id, "info", f"Aprovação {aprovacao['id']} aprovada por {decidido_por or 'humano'}")
        if tarefa["estado"] == "aguardando_aprovacao" and aprovacao["subtarefa_id"]:
            store.atualizar_subtarefa(aprovacao["subtarefa_id"], estado="concluída")
            store.atualizar_tarefa(tarefa_id, estado="pendente")
            return self.processar_tarefa(tarefa_id)
        return store.buscar_tarefa(tarefa_id)

    def rejeitar_tarefa(self, tarefa_id: int, motivo: str = "", decidido_por: str = "") -> dict:
        """Rejeita a aprovação pendente mais antiga e cancela a tarefa."""
        tarefa = store.buscar_tarefa(tarefa_id)
        if tarefa is None:
            raise ValueError(f"Tarefa {tarefa_id} não existe")
        pendentes = store.listar_aprovacoes(estado="pendente", tarefa_id=tarefa_id)
        if not pendentes:
            raise ValueError(f"Tarefa {tarefa_id} não tem aprovação pendente")
        aprovacao = pendentes[-1]
        store.decidir_aprovacao(aprovacao["id"], "rejeitada", decidido_por)
        store.registrar_decisao(
            tarefa_id, decidido_por or "humano",
            f"Rejeitou a aprovação {aprovacao['id']} ({aprovacao['ferramenta']})",
            motivo or "decisão humana no dashboard",
            subtarefa_id=aprovacao["subtarefa_id"],
        )
        for subtarefa in store.listar_subtarefas(tarefa_id):
            if subtarefa["estado"] in ("pendente", "em_execução", "aguardando_aprovacao"):
                store.atualizar_subtarefa(subtarefa["id"], estado="cancelada")
        store.atualizar_tarefa(tarefa_id, estado="cancelada", erro=motivo or None)
        store.registrar_log(tarefa_id, "info", f"Aprovação {aprovacao['id']} rejeitada; tarefa cancelada")
        return store.buscar_tarefa(tarefa_id)

    # ------------------------------------------------------------ controles

    def repetir_tarefa(self, tarefa_id: int) -> dict:
        """Volta uma tarefa falhou/cancelada para a fila."""
        tarefa = store.buscar_tarefa(tarefa_id)
        if tarefa is None:
            raise ValueError(f"Tarefa {tarefa_id} não existe")
        if tarefa["estado"] not in ("falhou", "cancelada"):
            raise ValueError(f"Só dá para repetir tarefa falhou ou cancelada (estado atual: {tarefa['estado']})")
        for subtarefa in store.listar_subtarefas(tarefa_id):
            if subtarefa["estado"] in ("falhou", "cancelada", "aguardando_aprovacao"):
                store.atualizar_subtarefa(subtarefa["id"], estado="pendente")
        store.atualizar_tarefa(tarefa_id, estado="pendente", erro=None, resultado=None)
        store.registrar_log(tarefa_id, "info", "Tarefa devolvida para a fila (retry)")
        return store.buscar_tarefa(tarefa_id)

    def cancelar_tarefa(self, tarefa_id: int) -> dict:
        """Cancela uma tarefa pendente, em execução ou aguardando aprovação."""
        tarefa = store.buscar_tarefa(tarefa_id)
        if tarefa is None:
            raise ValueError(f"Tarefa {tarefa_id} não existe")
        if tarefa["estado"] not in ("pendente", "em_execução", "aguardando_aprovacao"):
            raise ValueError(f"Só dá para cancelar tarefa pendente, em execução ou aguardando aprovação (estado atual: {tarefa['estado']})")
        for subtarefa in store.listar_subtarefas(tarefa_id):
            if subtarefa["estado"] in ("pendente", "em_execução", "aguardando_aprovacao"):
                store.atualizar_subtarefa(subtarefa["id"], estado="cancelada")
        store.atualizar_tarefa(tarefa_id, estado="cancelada")
        store.registrar_log(tarefa_id, "info", "Tarefa cancelada")
        return store.buscar_tarefa(tarefa_id)
