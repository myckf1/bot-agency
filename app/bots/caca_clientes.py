"""Bot de prospecção de clientes (Caça-Clientes do escritório).

Prospecta marcas para parcerias de UGC e freela: sugere segmentos,
prepara o rascunho da abordagem e monta a estrutura do mídia kit.

REGRAS DO ESCRITÓRIO (sem exceção):
- Este bot NUNCA envia e-mail ou mensagem sozinho. Todo rascunho traz
  `enviado: False` e `requer_aprovacao_humana: True`: o Myck aprova cada
  abordagem antes do envio.
- Nenhum dado real de marca ou pessoa: os segmentos são sugestões
  genéricas e a abordagem é montada a partir dos dados da própria tarefa.
  O bot não inventa contato, e-mail, telefone nem valor de proposta.

Skill principal: customer_outreach (e-mail/SMS de abordagem).

Ações (campo `acao` na entrada; padrão: preparar_abordagem):
- preparar_abordagem: rascunho de abordagem para uma marca (campos
  obrigatórios: `marca`, `nicho`; opcionais: `produto`, `canal`, `tom`).
- listar_segmentos: segmentos sugeridos para prospectar, com critérios.
- midia_kit: estrutura do mídia kit (o humano preenche os números reais).
- resumo: visão geral do bot e dos segmentos.
"""

from app.bots.base import BotBase, campo_obrigatorio

SEGMENTOS = [
    {
        "segmento": "Suplementos e academia",
        "por_que": "Marcas que já anunciam com UGC e pagam por vídeo.",
        "onde_procurar": "Marcas que rodam anúncios no TikTok/Instagram com criadores.",
        "nicho": "suplementos",
    },
    {
        "segmento": "Beleza e cuidados",
        "por_que": "Alto volume de lançamentos e parcerias com criadores.",
        "onde_procurar": "Marcas com linha nova e perfil ativo no Instagram.",
        "nicho": "beleza",
    },
    {
        "segmento": "Casa e utilidades",
        "por_que": "Produtos visuais, fáceis de demonstrar em vídeo curto.",
        "onde_procurar": "Lojas com catálogo grande e anúncios em vídeo.",
        "nicho": "casa",
    },
    {
        "segmento": "Eletrônicos e acessórios",
        "por_que": "Ticket médio maior e muita busca por demonstração.",
        "onde_procurar": "Marcas com produto novo e canal de vendas online.",
        "nicho": "eletronicos",
    },
    {
        "segmento": "Moda e vestuário",
        "por_que": "Coleções frequentes e demanda constante por conteúdo.",
        "onde_procurar": "Marcas com coleção nova e presença em redes sociais.",
        "nicho": "moda",
    },
]

TEMPLATE_ABORDAGEM = (
    "Olá, equipe {marca}! Sou criador de conteúdo de ofertas e produtos "
    "({nicho}) no TikTok e no Instagram. Vi o trabalho de vocês e acredito "
    "que {produto} combina com o meu público, que busca {nicho} com bom "
    "preço e prova real. Posso criar um vídeo de demonstração mostrando o "
    "produto em uso, com roteiro e edição inclusos. Se fizer sentido, mando "
    "meu mídia kit e combinamos os próximos passos. Posso enviar? "
    "— Mike Ofertas"
)


class CacaClientesBot(BotBase):
    nome = "caca_clientes"
    descricao = "Prospecta marcas para parcerias de UGC e freela (prepara a abordagem; nunca envia sozinho)."
    capacidades = ["prospeccao", "clientes", "outreach", "marcas", "parcerias"]
    palavras_chave = [
        "prospectar", "prospeccao", "prospecção", "cliente", "clientes",
        "marca", "marcas", "parceria", "parcerias", "abordagem", "abordagens",
        "email", "contato", "ugc", "freela", "freelancer", "midia", "mídia",
        "kit", "proposta", "propostas", "captar", "captacao", "captação",
    ]
    papel = "Prospecção de clientes"
    prioridade = 8
    skills = ["customer_outreach"]

    def executar(self, entrada: dict) -> dict:
        acao = str(entrada.get("acao", "preparar_abordagem")).lower()
        if acao == "listar_segmentos":
            return self._resultado(
                f"{len(SEGMENTOS)} segmento(s) sugerido(s) para prospecção.",
                {"acao": acao, "segmentos": SEGMENTOS, "fonte": "sugestões genéricas do escritório"},
            )
        if acao == "midia_kit":
            return self._resultado(
                "Estrutura do mídia kit pronta — preencha com os números reais antes de enviar.",
                {
                    "acao": acao,
                    "estrutura": {
                        "quem_sou": "Nome, nicho e canais (preencher)",
                        "publico": "Quem assiste e o que busca (preencher)",
                        "videos_de_exemplo": "Links dos melhores vídeos do TikTok (preencher)",
                        "formatos_oferecidos": ["vídeo UGC de demonstração", "roteiro + edição", "post no canal de ofertas"],
                        "proximos_passos": "Aguardar retorno da marca e combinar valores com o Myck",
                    },
                    "aviso": "Nenhum número aqui é real: preencha com os dados verdadeiros antes de enviar.",
                },
            )
        if acao == "resumo":
            return self._resultado(
                f"Caça-Clientes: {len(SEGMENTOS)} segmentos mapeados, skill customer_outreach.",
                {
                    "acao": acao,
                    "segmentos": len(SEGMENTOS),
                    "skills": self.skills,
                    "requer_aprovacao_humana": True,
                    "envia_sozinho": False,
                },
            )
        if acao == "preparar_abordagem":
            return self._preparar_abordagem(entrada)
        return self._erro(
            f"Ação desconhecida: '{acao}'. Use preparar_abordagem, listar_segmentos, midia_kit ou resumo.",
            {"acao": acao},
        )

    def _preparar_abordagem(self, entrada: dict) -> dict:
        marca = campo_obrigatorio(entrada, "marca")
        nicho = campo_obrigatorio(entrada, "nicho")
        produto = entrada.get("produto", "o produto de vocês")
        canal = str(entrada.get("canal", "e-mail")).lower()
        tom = str(entrada.get("tom", "direto")).lower()
        texto = TEMPLATE_ABORDAGEM.format(marca=marca, nicho=nicho, produto=produto)
        if tom in ("curto", "curta"):
            texto = (
                f"Olá, equipe {marca}! Crio vídeos de {nicho} no TikTok e no Instagram "
                f"e gostaria de apresentar {produto} ao meu público. Posso mandar meu "
                f"mídia kit? — Mike Ofertas"
            )
        return self._resultado(
            f"Rascunho de abordagem pronto para '{marca}' (aguardando aprovação do Myck).",
            {
                "acao": "preparar_abordagem",
                "marca": marca,
                "nicho": nicho,
                "produto": produto,
                "canal": canal,
                "tom": tom,
                "rascunho": texto,
                "checklist_antes_de_enviar": [
                    "Conferir se a marca já anuncia com criadores",
                    "Anexar o mídia kit com os números reais",
                    "Myck aprovou o texto",
                ],
                "enviado": False,
                "requer_aprovacao_humana": True,
                "aviso": "Este bot nunca envia sozinho. Revise o rascunho e envie você.",
            },
        )
