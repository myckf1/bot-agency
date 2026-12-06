"""Gerente / Orquestrador da agência.

Responsabilidades:
- receber tarefas e colocá-las na fila (estado "pendente");
- ANALISAR cada tarefa (capacidade + palavras-chave do título/descrição)
  e escolher o bot certo entre os ativos (ver `analisar_rota`);
- acompanhar o estado: pendente -> em_execução -> concluída / falhou;
- registrar logs de cada passo;
- permitir repetir (retry) e cancelar tarefas.
"""

import re
import unicodedata

from app import registry, store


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

    def processar_tarefa(self, tarefa_id: int) -> dict:
        """Executa uma tarefa pendente e atualiza estado, resultado e logs."""
        tarefa = store.buscar_tarefa(tarefa_id)
        if tarefa is None:
            raise ValueError(f"Tarefa {tarefa_id} não existe")
        if tarefa["estado"] not in ("pendente", "falhou"):
            return tarefa  # já concluída, em execução ou cancelada: não reprocessa

        bot = self.escolher_bot(tarefa["capacidade"], tarefa["titulo"], tarefa["descricao"])
        analise = self.analisar_rota(tarefa["capacidade"], tarefa["titulo"], tarefa["descricao"])
        store.atualizar_tarefa(tarefa_id, roteamento=analise)
        if bot is None:
            mensagem = (
                f"Nenhum bot ativo combina com a capacidade '{tarefa['capacidade']}' "
                f"nem com as palavras da tarefa. Ative um bot adequado ou cadastre um novo."
            )
            store.atualizar_tarefa(
                tarefa_id, estado="falhou", erro=mensagem, tentativas=tarefa["tentativas"] + 1
            )
            store.registrar_log(tarefa_id, "erro", mensagem)
            return store.buscar_tarefa(tarefa_id)

        store.atualizar_tarefa(
            tarefa_id,
            estado="em_execução",
            bot_id=bot["nome"],
            tentativas=tarefa["tentativas"] + 1,
        )
        store.registrar_log(
            tarefa_id,
            "info",
            f"Análise de rota: capacidade '{tarefa['capacidade']}' + "
            f"{', '.join(analise['motivos_escolhido']) or 'sem palavra-chave'} "
            f"-> bot '{bot['nome']}' ({analise['pontuacao_escolhido']} pontos)",
        )

        try:
            instancia = registry.instanciar(bot["nome"])
            resultado = instancia.executar(tarefa["entrada"])
        except Exception as erro:  # o bot quebrou: registra e marca falha
            store.atualizar_tarefa(tarefa_id, estado="falhou", erro=str(erro))
            store.registrar_log(tarefa_id, "erro", f"Bot '{bot['nome']}' falhou: {erro}")
            return store.buscar_tarefa(tarefa_id)

        if resultado.get("ok"):
            store.atualizar_tarefa(tarefa_id, estado="concluída", resultado=resultado)
            store.registrar_log(
                tarefa_id, "info", f"Concluída pelo bot '{bot['nome']}': {resultado.get('resumo')}"
            )
        else:
            store.atualizar_tarefa(
                tarefa_id, estado="falhou", erro=resultado.get("resumo", "Falha sem detalhe")
            )
            store.registrar_log(
                tarefa_id, "erro", f"Bot '{bot['nome']}' devolveu erro: {resultado.get('resumo')}"
            )
        return store.buscar_tarefa(tarefa_id)

    def processar_pendentes(self) -> list[dict]:
        """Processa todas as tarefas pendentes, na ordem de chegada."""
        return [self.processar_tarefa(t["id"]) for t in store.listar_tarefas(estado="pendente")]

    # ------------------------------------------------------------ controles

    def repetir_tarefa(self, tarefa_id: int) -> dict:
        """Volta uma tarefa falhou/cancelada para a fila."""
        tarefa = store.buscar_tarefa(tarefa_id)
        if tarefa is None:
            raise ValueError(f"Tarefa {tarefa_id} não existe")
        if tarefa["estado"] not in ("falhou", "cancelada"):
            raise ValueError(f"Só dá para repetir tarefa falhou ou cancelada (estado atual: {tarefa['estado']})")
        store.atualizar_tarefa(tarefa_id, estado="pendente", erro=None, resultado=None)
        store.registrar_log(tarefa_id, "info", "Tarefa devolvida para a fila (retry)")
        return store.buscar_tarefa(tarefa_id)

    def cancelar_tarefa(self, tarefa_id: int) -> dict:
        """Cancela uma tarefa pendente ou em execução."""
        tarefa = store.buscar_tarefa(tarefa_id)
        if tarefa is None:
            raise ValueError(f"Tarefa {tarefa_id} não existe")
        if tarefa["estado"] not in ("pendente", "em_execução"):
            raise ValueError(f"Só dá para cancelar tarefa pendente ou em execução (estado atual: {tarefa['estado']})")
        store.atualizar_tarefa(tarefa_id, estado="cancelada")
        store.registrar_log(tarefa_id, "info", "Tarefa cancelada")
        return store.buscar_tarefa(tarefa_id)
