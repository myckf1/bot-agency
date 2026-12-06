"""Métricas da Central (logs e números, sem dados pessoais).

- Tempo de primeira resposta (média, em segundos).
- Resolvidas pela IA vs por humano (pelo evento de resolução).
- Fila: quantas aguardando humano, por fila.
- Por canal: conversas e mensagens por canal.
- Envios: decisões registradas em central_envios, por resultado.
"""

from datetime import datetime

from app.central import store


def _segundos(iso_inicio: str | None, iso_fim: str | None) -> float | None:
    if not iso_inicio or not iso_fim:
        return None
    try:
        inicio = datetime.fromisoformat(iso_inicio)
        fim = datetime.fromisoformat(iso_fim)
        return max(0.0, (fim - inicio).total_seconds())
    except ValueError:
        return None


def resumo() -> dict:
    conversas = store.listar_conversas(limite=10000)
    por_status: dict = {}
    por_canal: dict = {}
    por_fila: dict = {}
    tempos_primeira: list = []
    resolvidas_ia = 0
    resolvidas_humano = 0
    canais = {c["id"]: c["tipo"] for c in store.listar_canais()}
    for conversa in conversas:
        por_status[conversa["status"]] = por_status.get(conversa["status"], 0) + 1
        tipo_canal = canais.get(conversa["canal_id"], "?")
        por_canal[tipo_canal] = por_canal.get(tipo_canal, 0) + 1
        if conversa["status"] == "aguardando_humano":
            por_fila[conversa["fila"]] = por_fila.get(conversa["fila"], 0) + 1
        tempo = _segundos(conversa["criado_em"], conversa["primeira_resposta_em"])
        if tempo is not None:
            tempos_primeira.append(tempo)
        if conversa["status"] == "resolvida":
            eventos = store.listar_eventos(conversa["id"], limite=100)
            tipos = {e["tipo"] for e in eventos}
            if "resolvida_humano" in tipos:
                resolvidas_humano += 1
            elif "resolvida_ia" in tipos:
                resolvidas_ia += 1
            elif "transferencia" in tipos:
                resolvidas_humano += 1
            else:
                resolvidas_ia += 1
    envios = store.listar_envios(limite=10000)
    envios_por_resultado: dict = {}
    for envio in envios:
        envios_por_resultado[envio["resultado"]] = (
            envios_por_resultado.get(envio["resultado"], 0) + 1)
    return {
        "total_conversas": len(conversas),
        "por_status": por_status,
        "por_canal": por_canal,
        "fila_aguardando_humano": por_fila,
        "tempo_primeira_resposta_segundos_medio": (
            round(sum(tempos_primeira) / len(tempos_primeira), 1)
            if tempos_primeira else None),
        "resolvidas_por_ia": resolvidas_ia,
        "resolvidas_por_humano": resolvidas_humano,
        "envios_por_resultado": envios_por_resultado,
        "total_envios_registrados": len(envios),
    }
