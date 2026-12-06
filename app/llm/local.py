"""Provedor `local`: modo determinístico, sem LLM e sem chave.

É o modo de segurança da agência: não chama nenhum modelo, não precisa
de credencial e não envia nada para fora. A "resposta" é uma sugestão
montada por regras a partir do prompt (ex.: decompor uma tarefa em
passos conhecidos) — sempre marcada com `llm: False`, para ninguém
confundir sugestão de regra com texto gerado por modelo.
"""

import re


class ProvedorLocal:
    """Provedor determinístico: regras locais, nenhum modelo."""

    nome = "local"
    modelo = "regras-locais"
    llm = False

    def gerar(self, prompt: str, contexto: dict | None = None) -> dict:
        """Devolve uma sugestão por regras (nunca texto de modelo)."""
        texto = (prompt or "").strip()
        sugestao = self._sugerir(texto)
        return {
            "ok": True,
            "texto": sugestao,
            "modelo": self.modelo,
            "provedor": self.nome,
            "llm": False,
            "aviso": "Sugestão por regras locais (sem LLM). Para texto gerado por modelo, configure LLM_PROVEDOR=gemini e GEMINI_API_KEY.",
        }

    def _sugerir(self, prompt: str) -> str:
        """Sugestão simples a partir de palavras do prompt."""
        baixo = prompt.lower()
        if "campanha" in baixo:
            return (
                "Sugestão (regras locais): divida a campanha em 4 passos — "
                "1) pesquisar ofertas, 2) gerar links e roteiro, "
                "3) preparar os posts (aguardando aprovação humana), "
                "4) relatório da campanha."
            )
        if "roteiro" in baixo or "vídeo" in baixo or "video" in baixo:
            return (
                "Sugestão (regras locais): roteiro curto em 5 partes — gancho "
                "(0–3s), problema, demonstração, resultado e CTA com o link "
                "no comentário fixado. Preço antigo antes do preço novo."
            )
        if "post" in baixo or "legenda" in baixo:
            return (
                "Sugestão (regras locais): legenda curta com o benefício, "
                "hashtags do tema e CTA para comentar. Nada é publicado sem "
                "aprovação humana."
            )
        passos = [p for p in re.split(r"[.;\n]", prompt) if len(p.strip()) > 3][:5]
        if passos:
            return "Sugestão (regras locais): passos identificados — " + "; ".join(
                f"{i + 1}) {p.strip()}" for i, p in enumerate(passos)
            )
        return "Sugestão (regras locais): descreva a tarefa com o objetivo e o produto para eu dividir em passos."
