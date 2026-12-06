"""Bot de redes sociais: PREPARA posts, nunca publica.

Ações (campo `acao` na entrada; padrão: preparar_post):
- preparar_post: legenda, hashtags e melhor horário para um tema/produto.
- calendario: calendário de posts para os próximos N dias (campo `dias`).
- metricas: resultados do próprio bot a partir do histórico local de
  tarefas (posts preparados por plataforma, sem inventar números).

A publicação é sempre humana: todo resultado traz
`requer_aprovacao_humana: True` e `publicado: False`.

Ações (campo `acao` na entrada; padrão: preparar_post):
- preparar_post: legenda, hashtags e melhor horário para um tema/produto.
- calendario: calendário de posts para os próximos N dias (campo `dias`).
- metricas: resultados do próprio bot a partir do histórico local de
  tarefas (posts preparados por plataforma, sem inventar números).
- relatorio_performance: relatório de performance (posts preparados,
  aprovações pendentes/aprovadas, por plataforma) — só números reais
  do histórico local (skill social_content_performance).
"""

import re
from datetime import date, timedelta

from app import store
from app.bots.base import BotBase, campo_obrigatorio

MELHORES_HORARIOS = {
    "instagram": ["11:00", "19:00"],
    "tiktok": ["11:00", "18:00"],
    "pinterest": ["20:00"],
    "facebook": ["12:00", "19:00"],
}

HASHTAGS_BASE = ["ofertas", "achadinhos", "promocao", "desconto"]


def _slug(palavra: str) -> str:
    palavra = palavra.lower()
    palavra = re.sub(r"[^a-z0-9 ]+", "", palavra)
    return palavra.replace(" ", "")


class RedesSociaisBot(BotBase):
    nome = "redes_sociais"
    descricao = "Prepara posts, monta calendário e mede resultados (nunca publica sozinho)."
    capacidades = ["redes_sociais", "posts", "legendas", "calendario", "metricas", "pinterest", "stories"]
    palavras_chave = ["post", "posts", "legenda", "legendas", "reels", "instagram", "tiktok", "calendario", "calendário", "conteudo", "conteúdo", "hashtag", "metricas", "métricas", "pinterest", "pin", "pins", "story", "stories", "publicar", "publicacao", "publicação"]
    papel = "Conteúdo e redes sociais"
    prioridade = 7
    skills = ["social_publishing", "social_content_performance", "pinterest-afiliado"]

    def executar(self, entrada: dict) -> dict:
        acao = str(entrada.get("acao", "preparar_post")).lower()
        if acao == "calendario":
            return self._calendario(entrada)
        if acao == "metricas":
            return self._metricas()
        if acao == "relatorio_performance":
            return self._relatorio_performance()
        return self._preparar_post(entrada)

    def _preparar_post(self, entrada: dict) -> dict:
        tema = campo_obrigatorio(entrada, "tema")
        produto = entrada.get("produto")
        plataforma = str(entrada.get("plataforma", "instagram")).lower()
        horarios = MELHORES_HORARIOS.get(plataforma, MELHORES_HORARIOS["instagram"])

        titulo = produto or tema
        legenda = (
            f"🔥 {titulo}!\n\n"
            f"{tema} — confira antes que acabe! Link na bio 👆\n\n"
            "Comenta EU QUERO! 💛"
        )
        palavras = [p for p in re.split(r"\s+", str(tema)) if len(p) > 2][:4]
        hashtags = ["#" + _slug(p) for p in palavras if _slug(p)]
        for base in HASHTAGS_BASE:
            if f"#{base}" not in hashtags:
                hashtags.append(f"#{base}")

        return self._resultado(
            f"Post preparado para {plataforma} (aguardando aprovação humana).",
            {
                "acao": "preparar_post",
                "plataforma": plataforma,
                "legenda": legenda,
                "hashtags": hashtags[:8],
                "melhores_horarios": horarios,
                "publicado": False,
                "requer_aprovacao_humana": True,
                "aviso": "Este bot nunca publica sozinho. Revise o texto e publique você.",
            },
        )

    def _calendario(self, entrada: dict) -> dict:
        """Calendário de posts sugerido para os próximos dias."""
        tema = campo_obrigatorio(entrada, "tema")
        dias = int(entrada.get("dias", 7))
        dias = max(1, min(dias, 30))
        plataforma = str(entrada.get("plataforma", "instagram")).lower()
        horarios = MELHORES_HORARIOS.get(plataforma, MELHORES_HORARIOS["instagram"])
        hoje = date.today()
        agenda = []
        for i in range(dias):
            dia = hoje + timedelta(days=i)
            agenda.append(
                {
                    "data": dia.isoformat(),
                    "dia_semana": ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"][dia.weekday()],
                    "plataforma": plataforma,
                    "tema": tema,
                    "horarios_sugeridos": horarios,
                    "status": "a preparar",
                }
            )
        return self._resultado(
            f"Calendário de {dias} dia(s) montado para {plataforma} (nada publicado).",
            {"acao": "calendario", "plataforma": plataforma, "tema": tema, "agenda": agenda,
             "publicado": False, "requer_aprovacao_humana": True},
        )

    def _relatorio_performance(self) -> dict:
        """Relatório de performance: só números reais do histórico local."""
        tarefas = [t for t in store.listar_tarefas(limite=1000) if t.get("bot_id") == self.nome]
        concluidas = [t for t in tarefas if t["estado"] == "concluída"]
        por_plataforma: dict[str, int] = {}
        for tarefa in concluidas:
            plataforma = str((tarefa.get("entrada") or {}).get("plataforma", "instagram")).lower()
            por_plataforma[plataforma] = por_plataforma.get(plataforma, 0) + 1
        aprovacoes = store.listar_aprovacoes(limite=1000)
        minhas = [a for a in aprovacoes if (a.get("payload") or {}).get("acao") == "preparar_post"]
        return self._resultado(
            f"Performance: {len(concluidas)} post(s) preparado(s), "
            f"{len([a for a in minhas if a['estado'] == 'pendente'])} aguardando aprovação.",
            {
                "acao": "relatorio_performance",
                "posts_preparados": len(concluidas),
                "por_plataforma": por_plataforma,
                "aprovacoes_pendentes": len([a for a in minhas if a["estado"] == "pendente"]),
                "aprovacoes_aprovadas": len([a for a in minhas if a["estado"] == "aprovada"]),
                "aprovacoes_rejeitadas": len([a for a in minhas if a["estado"] == "rejeitada"]),
                "falhas": len([t for t in tarefas if t["estado"] == "falhou"]),
                "fonte": "histórico local de tarefas e aprovações (sem dados inventados)",
            },
        )

    def _metricas(self) -> dict:
        """Resultados reais do histórico local: posts preparados por este bot."""
        tarefas = [t for t in store.listar_tarefas(limite=1000) if t.get("bot_id") == self.nome]
        concluidas = [t for t in tarefas if t["estado"] == "concluída"]
        por_plataforma: dict[str, int] = {}
        for tarefa in concluidas:
            plataforma = str((tarefa.get("entrada") or {}).get("plataforma", "instagram")).lower()
            por_plataforma[plataforma] = por_plataforma.get(plataforma, 0) + 1
        return self._resultado(
            f"{len(concluidas)} post(s) preparado(s) por este bot (histórico local).",
            {
                "acao": "metricas",
                "posts_preparados": len(concluidas),
                "por_plataforma": por_plataforma,
                "falhas": len([t for t in tarefas if t["estado"] == "falhou"]),
                "fonte": "histórico local de tarefas (sem dados inventados)",
            },
        )
