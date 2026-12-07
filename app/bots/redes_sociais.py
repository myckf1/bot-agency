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

Ações de YouTube / Shorts (especialista YouTube, a partir de 07/12/2026):
- preparar_short: título (gancho no início), descrição com link de
  afiliado, hashtags e especificação de formato 1080x1920 30fps 9:16
  para um Short. Nunca publica; o link de afiliado NÃO vira tag do
  YouTube Shopping (tag só depois do YPP: 500 inscritos).
- calendario_shorts: calendário de Shorts (campo `dias`, padrão 7;
  campo `shorts_por_dia`, padrão 1, máximo 3 — o YouTube só notifica
  3 Shorts por canal a cada 24h).
- analise_retencao: relatório de retenção a partir do histórico local
  (Shorts preparados) + métricas do YouTube Studio informadas na
  entrada (APV, swipe-away, loops) — nunca inventa números.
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
    "youtube": ["12:00", "19:00"],
}

# Horários possíveis para Shorts no mesmo dia (máx. 3 — o YouTube só
# notifica 3 Shorts por canal a cada 24h).
HORARIOS_SHORTS = ["12:00", "15:00", "19:00"]

HASHTAGS_BASE = ["ofertas", "achadinhos", "promocao", "desconto"]


def _slug(palavra: str) -> str:
    palavra = palavra.lower()
    palavra = re.sub(r"[^a-z0-9 ]+", "", palavra)
    return palavra.replace(" ", "")


class RedesSociaisBot(BotBase):
    nome = "redes_sociais"
    descricao = "Prepara posts, monta calendário e mede resultados (nunca publica sozinho)."
    capacidades = ["redes_sociais", "posts", "legendas", "calendario", "metricas", "pinterest", "stories", "youtube", "shorts"]
    palavras_chave = ["post", "posts", "legenda", "legendas", "reels", "instagram", "tiktok", "calendario", "calendário", "conteudo", "conteúdo", "hashtag", "metricas", "métricas", "pinterest", "pin", "pins", "story", "stories", "publicar", "publicacao", "publicação", "youtube", "short", "shorts", "retencao", "retenção"]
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
        if acao == "preparar_short":
            return self._preparar_short(entrada)
        if acao == "calendario_shorts":
            return self._calendario_shorts(entrada)
        if acao == "analise_retencao":
            return self._analise_retencao(entrada)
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

    def _preparar_short(self, entrada: dict) -> dict:
        """Prepara um Short (rascunho): título com gancho, descrição com
        link de afiliado, hashtags e formato 1080x1920 30fps 9:16.

        Nunca publica: publicado=False e requer_aprovacao_humana=True.
        O link de afiliado vai na descrição (não é clicável no Short);
        ele NÃO vira tag do YouTube Shopping — a tag só existe depois
        do YPP (500 inscritos). Preço informado na entrada é o último
        preço registrado: reconferir ao vivo antes de postar.
        """
        tema = campo_obrigatorio(entrada, "tema")
        produto = entrada.get("produto") or tema
        preco = entrada.get("preco")
        preco_antigo = entrada.get("preco_antigo")
        link = entrada.get("link")
        duracao = int(entrada.get("duracao_segundos", 30))
        duracao = max(10, min(duracao, 60))

        if preco_antigo and preco:
            titulo = f"{produto}: de R$ {preco_antigo} por R$ {preco} 😱"
        elif preco:
            titulo = f"{produto} por R$ {preco} 😱"
        else:
            titulo = str(tema)

        linhas = [f"🔥 {produto}!", "", str(tema), "", "Comenta EU QUERO!"]
        if link:
            linhas += ["", f"Link da oferta: {link}",
                       "(Link de afiliado — a compra por ele paga comissão.)"]
        if preco:
            linhas += ["", "⚠️ Preço conferido pela última vez no registro — reconferir ao vivo antes de postar."]
        descricao = "\n".join(linhas)

        palavras = [p for p in re.split(r"\s+", str(tema)) if len(p) > 2][:4]
        hashtags = ["#shorts"]
        for p in palavras:
            tag = "#" + _slug(p)
            if tag not in hashtags:
                hashtags.append(tag)
        for base in HASHTAGS_BASE:
            if f"#{base}" not in hashtags:
                hashtags.append(f"#{base}")

        return self._resultado(
            "Short preparado para o YouTube (aguardando aprovação humana).",
            {
                "acao": "preparar_short",
                "plataforma": "youtube",
                "formato": "short",
                "titulo": titulo,
                "descricao": descricao,
                "hashtags": hashtags[:8],
                "melhores_horarios": MELHORES_HORARIOS["youtube"],
                "especificacao_video": {
                    "resolucao": "1080x1920",
                    "fps": 30,
                    "proporcao": "9:16",
                    "duracao_sugerida_segundos": duracao,
                    "legenda_queimada": True,
                    "loop": True,
                },
                "link_afiliado": link,
                "publicado": False,
                "requer_aprovacao_humana": True,
                "aviso": "Este bot nunca publica sozinho. Revise título, descrição e preço (reconferir ao vivo) e publique você.",
            },
        )

    def _calendario_shorts(self, entrada: dict) -> dict:
        """Calendário de Shorts para os próximos dias (1 a 3 por dia).

        O YouTube só notifica 3 Shorts por canal a cada 24h — por isso
        shorts_por_dia é no máximo 3. Nada é publicado.
        """
        tema = campo_obrigatorio(entrada, "tema")
        dias = int(entrada.get("dias", 7))
        dias = max(1, min(dias, 30))
        por_dia = int(entrada.get("shorts_por_dia", 1))
        por_dia = max(1, min(por_dia, 3))
        horarios = HORARIOS_SHORTS[:por_dia]
        hoje = date.today()
        agenda = []
        for i in range(dias):
            dia = hoje + timedelta(days=i)
            for j in range(por_dia):
                agenda.append(
                    {
                        "data": dia.isoformat(),
                        "dia_semana": ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"][dia.weekday()],
                        "plataforma": "youtube",
                        "formato": "short",
                        "tema": tema,
                        "horario_sugerido": horarios[j],
                        "status": "a preparar",
                    }
                )
        return self._resultado(
            f"Calendário de Shorts montado: {dias} dia(s) x {por_dia}/dia para o YouTube (nada publicado).",
            {"acao": "calendario_shorts", "plataforma": "youtube", "formato": "short",
             "tema": tema, "dias": dias, "shorts_por_dia": por_dia, "agenda": agenda,
             "limite_notificacoes_24h": 3,
             "publicado": False, "requer_aprovacao_humana": True},
        )

    def _analise_retencao(self, entrada: dict) -> dict:
        """Relatório de retenção: só números reais do histórico local
        (Shorts preparados por este bot) + métricas do YouTube Studio
        informadas na entrada (apv, swipe_away, loops). Sem dados do
        Studio, o relatório diz que não há dados — nunca inventa.
        """
        tarefas = [t for t in store.listar_tarefas(limite=1000) if t.get("bot_id") == self.nome]
        shorts = [
            t for t in tarefas
            if (t.get("entrada") or {}).get("acao") in ("preparar_short", "calendario_shorts")
            or str((t.get("entrada") or {}).get("plataforma", "")).lower() == "youtube"
        ]
        concluidos = [t for t in shorts if t["estado"] == "concluída"]
        studio = {}
        for campo in ("apv", "swipe_away", "loops", "views"):
            if entrada.get(campo) is not None:
                studio[campo] = entrada[campo]
        return self._resultado(
            f"Retenção: {len(concluidos)} Short(s) preparado(s) (histórico local). "
            + ("Métricas do Studio informadas." if studio else "Sem métricas do YouTube Studio — informe APV/swipe-away/loops."),
            {
                "acao": "analise_retencao",
                "plataforma": "youtube",
                "formato": "short",
                "shorts_preparados": len(concluidos),
                "falhas": len([t for t in shorts if t["estado"] == "falhou"]),
                "metricas_studio": studio,
                "fonte": "histórico local de tarefas + YouTube Studio informado (sem dados inventados)",
                "publicado": False,
                "requer_aprovacao_humana": True,
                "aviso": "Ações a partir desta análise (publicar, trocar link, responder comentário) exigem aprovação humana.",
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
