"""Interface comum de todos os bots da agência.

Todo bot especializado herda de BotBase e implementa `executar(entrada)`,
que sempre devolve um dicionário estruturado:

    {"ok": True/False, "resumo": "texto curto", "detalhes": {...}}

Nenhum bot guarda credenciais nem dados reais: a entrada da tarefa é o
único dado que ele recebe, e o resultado é o único dado que ele devolve.
"""

from typing import Any


class BotBase:
    """Base de todo bot especializado."""

    nome: str = "base"
    descricao: str = ""
    capacidades: list[str] = []
    # Palavras que o gerente usa para rotear tarefas por análise de texto.
    palavras_chave: list[str] = []
    # Skills (playbooks) que este bot sabe usar. São referências aos nomes
    # das skills do escritório — o bot segue o playbook da skill quando
    # executa uma tarefa da sua área.
    skills: list[str] = []
    # Papel do bot na agência e prioridade (1 baixa – 10 alta) para desempate.
    papel: str = ""
    prioridade: int = 5

    def executar(self, entrada: dict) -> dict:
        """Executa a tarefa. Deve ser implementado por cada bot."""
        raise NotImplementedError("Cada bot precisa implementar executar()")

    def _resultado(self, resumo: str, detalhes: dict | None = None, ok: bool = True) -> dict:
        return {"ok": ok, "resumo": resumo, "detalhes": detalhes or {}}

    def _erro(self, resumo: str, detalhes: dict | None = None) -> dict:
        return self._resultado(resumo, detalhes, ok=False)


def campo_obrigatorio(entrada: dict, campo: str) -> Any:
    """Lê um campo obrigatório da entrada ou levanta erro claro."""
    valor = entrada.get(campo)
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        raise ValueError(f"Campo obrigatório ausente na tarefa: '{campo}'")
    return valor
