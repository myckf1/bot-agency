# Bot Agency 🤖

Uma agência de bots completa em Python: um **gerente (orquestrador)**
recebe tarefas, **divide cada uma em subtarefas** com dependências e
prioridades, distribui o trabalho entre **bots especializados**, mantém
**fila, estado e logs** em SQLite, e expõe tudo numa **API REST** e num
**dashboard web** simples. Dá para **adicionar e remover bots** pela API
ou pelo `bots.yaml`.

**Aprovação humana formal:** nada é publicado, vendido ou enviado sem
um humano aprovar primeiro — os resultados que precisam de aprovação
pausam a tarefa (`aguardando_aprovacao`) e entram na aba **Aprovações**
do dashboard (ou em `GET /aprovacoes`), com botões de Aprovar e
Rejeitar. Aprovar retoma a tarefa; aprovar **não** publica nada.

**LLM opcional:** a agência funciona sem LLM (o caminho determinístico
não precisa de modelo). Com a chave gratuita do Google Gemini
(`LLM_PROVEDOR=gemini`, modelo padrão `gemini-3.5-flash-lite`), o
Gerente ganha sugestões e a camada SDK (`app/agentes/`) fica
disponível — sempre com guardrails e aprovação humana.

Tudo em pt-BR. Sem dados reais e sem credenciais no código — qualquer
segredo vai para variáveis de ambiente (`.env`).

## Bots iniciais

| Bot | Papel | Prioridade | Capacidades | Skills | O que faz |
| --- | --- | --- | --- | --- | --- |
| `atendimento` | Suporte e triagem | 8 | atendimento, faq, triagem, followup | customer_outreach | Responde perguntas frequentes (base local `faq.json`) e encaminha para humano quando não sabe |
| `redes_sociais` | Conteúdo e redes sociais | 7 | redes_sociais, posts, legendas, calendario, metricas, pinterest, stories | social_publishing, social_content_performance, pinterest-afiliado | Prepara legenda + hashtags + horário, monta calendário de posts e mede resultados do histórico local. **Nunca publica sozinho** — sempre aguarda aprovação humana |
| `marketplace` | Catálogo e pedidos | 7 | marketplace, produtos, precos, estoque, pedidos, fotos | caca-ofertas-geral, smb_product_shots, remember_products | Consulta produtos, preços e estoque; registra pedidos. Usa o adaptador de exemplo (dados locais fictícios) — integrações reais plugam em `app/adapters/` |
| `afiliados` | Afiliados e comissões | 7 | afiliados, links, campanhas, comissoes, relatorios, roteiros, landing_pages, ofertas, cupons | tiktok-shop-afiliado, affiliate-tiktok-script-writer, affiliate-landing-page-creator, caca-ofertas-geral | Gera links de exemplo, acompanha campanhas e relata comissões (dados locais fictícios); prepara roteiros de vídeo curto e páginas de venda |
| `pesquisa` | Pesquisa e inteligência | 6 | pesquisa, web, resumo, imagens | image_search, caca-ofertas-geral | Pesquisa na web pública (DuckDuckGo, reserva: Wikipédia) e resume com fontes |
| `dados` | Dados e relatórios | 6 | dados, csv, json, estatisticas, listas | remember_products, social_content_performance | Resume CSV/JSON: contagens, médias, mín/máx/soma e valores mais frequentes |
| `automacao` | Monitoramento e automação | 5 | automacao, monitoramento, preco | — (nenhuma) | Verifica se um site respondeu e se mudou (hash); procura preços em R$ na página |
| `caca_clientes` | Prospecção de clientes | 8 | prospeccao, clientes, outreach, marcas, parcerias | customer_outreach | Prospecta marcas para parcerias de UGC e freela: sugere segmentos, prepara o rascunho da abordagem e monta a estrutura do mídia kit. **Nunca envia sozinho** — o Myck aprova cada abordagem antes do envio |
| `sdr` | Prospecção e vendas (SDR) | 8 | prospeccao, icp, qualificacao, copywriting, crm, campanhas | — (usa o playbook customer_outreach como referência) | Pipeline completo de vendas: ICP, scoring, copy, CRM, campanhas e aprovação humana. **Nunca envia sozinho** — o envio é simulado no MVP |
| `central` | Central de Atendimento | 8 | central, inbox, fluxos, canais | — (usa o playbook customer_outreach como referência) | Caixa de entrada unificada (WhatsApp, Instagram, Facebook, Telegram, webchat): recebe, responde dentro de limites e transfere para humano o que é complexo ou sensível. **Envio simulado no MVP** |

Cada bot tem **papel, prioridade, status (ativo/inativo), skills, resultados e
histórico de execuções** — visíveis em `GET /bots`, em
`GET /bots/{nome}` e no dashboard (clique no nome do bot).

### Skills: quem usa o quê

As skills são os playbooks do escritório. Cada skill tem **um dono
principal** e, no máximo, um secundário. A distribuição está no
`bots.yaml` (campo `skills:`) e nas classes dos bots:

| Skill | Dono principal | Secundário |
| --- | --- | --- |
| `tiktok-shop-afiliado` | `afiliados` | — |
| `affiliate-tiktok-script-writer` | `afiliados` | — |
| `affiliate-landing-page-creator` | `afiliados` | — |
| `caca-ofertas-geral` | `afiliados` | `marketplace`, `pesquisa` (*) |
| `social_publishing` | `redes_sociais` | — |
| `social_content_performance` | `redes_sociais` | `dados` |
| `pinterest-afiliado` | `redes_sociais` | — |
| `customer_outreach` | `caca_clientes` | `atendimento` |
| `smb_product_shots` | `marketplace` | — |
| `remember_products` | `marketplace` | `dados` |
| `image_search` | `pesquisa` | — |

(*) Exceção: `caca-ofertas-geral` é compartilhada por três bots porque
caçar ofertas alimenta os três — links de afiliado (`afiliados`),
catálogo e pedidos (`marketplace`) e pesquisa de achados (`pesquisa`).

O `automacao` não tem skill direta: ele é infraestrutura (verificar e
monitorar sites e preços), não um playbook de conteúdo, venda ou
prospecção. Os outros bots usam o `automacao` quando precisam checar um
site ou um preço.

### O bot novo: `caca_clientes` (Caça-Clientes)

É o bot de prospecção do escritório: acha marcas que já anunciam com
criadores e prepara a abordagem para parcerias de UGC e freela.

Ações (campo `acao` na entrada):
- `preparar_abordagem` (padrão): rascunho de abordagem para uma marca
  (`marca` e `nicho` obrigatórios; `produto`, `canal` e `tom` opcionais).
  O resultado traz `enviado: False` e `requer_aprovacao_humana: True`.
- `listar_segmentos`: 5 segmentos sugeridos (suplementos, beleza, casa,
  eletrônicos, moda) com o porquê e onde procurar.
- `midia_kit`: estrutura do mídia kit — o humano preenche os números
  reais antes de enviar.
- `resumo`: visão geral do bot.

Limite honesto: fechar cliente exige o Myck (gravar, negociar, receber).
Nenhum bot assina contrato ou negocia preço sozinho.

### O bot novo: `sdr` (SDR — prospecção e vendas)

É o pipeline completo de vendas. Papéis distintos, sem sobreposição:
- **Caça-Clientes** = prospecção inicial (achar a marca, preparar a abordagem).
- **SDR** = o resto do funil (ICP, scoring, copy, CRM, campanhas, aprovação).

O SDR vive no pacote `app/sdr/` e na API com prefixo `/sdr`:

| Área | O que faz |
| --- | --- |
| ICP | Perfil do cliente ideal: setor, região, porte, dor e critérios |
| Prospecção | Provedores plugáveis: CSV (importação manual) e demo (empresas fictícias com domínios `.invalid`, nunca contatáveis). Sem scraping, sem login de terceiros, sem dado sensível |
| Qualificação | Score 0–100 (encaixe 50, urgência 30, possibilidade 20 — pesos configuráveis). Cada informação é marcada como certa, incerta ou ausente — dado ausente nunca é inventado |
| Copywriting | E-mail, LinkedIn, proposta e follow-up em pt-BR, com variação anti-repetição. Dado ausente vira `[DADO AUSENTE]` no texto — nunca inventa fato, resultado ou contato |
| CRM | Funil novo → contatado → qualificado → proposta → negociacao → ganho/perdido, próxima ação com data, histórico por lead e exportação CSV |
| Campanhas | Passos de cadência (tipo + dia) e limite diário de envio |
| Aprovação humana | Todo rascunho nasce `em_revisao`. O humano aprova, edita, descarta ou reagenda — com prévia da mensagem no dashboard |
| Compliance | LGPD: cadastro exige `origem_dados` + consentimento; opt-out e lista de bloqueio barram qualquer mensagem; limite diário aplicado em código; cada decisão de envio/não-envio fica registrada |

**Envio (simulado no MVP):** `POST /sdr/mensagens/{id}/enviar` só registra
um envio simulado — e só depois de aprovado, com lead contatável, dentro
do limite e com credencial configurada (`SMTP_HOST`/`SMTP_USER` ou
`SDR_PROVEDOR_TOKEN` no `.env`). Sem credencial, o envio é recusado com
erro claro. O envio real (SMTP/provedor) fica para depois do MVP.

Fluxo de exemplo:

```bash
# 1. Cadastrar o ICP
curl -X POST localhost:8000/sdr/icps -H 'Content-Type: application/json' -d \
  '{"nome": "Suplementos PE", "setor": "suplementos", "regiao": "Recife-PE", "porte": "pequena", "dor": "Vender mais"}'

# 2. Cadastrar um lead (origem + consentimento são obrigatórios — LGPD)
curl -X POST localhost:8000/sdr/leads -H 'Content-Type: application/json' -d \
  '{"nome": "Maria Silva", "empresa": "Suplementos Boa Forma", "setor": "suplementos", "regiao": "Recife-PE", "porte": "pequena", "dor": "Precisamos vender mais e com urgência.", "email": "maria@boaforma.com.br", "cargo": "Gerente de marketing", "origem_dados": "indicacao", "consentimento": true}'

# 3. Pontuar (id do lead = 1, id do ICP = 1)
curl -X POST localhost:8000/sdr/leads/1/pontuar -H 'Content-Type: application/json' -d '{"icp_id": 1}'

# 4. Gerar o copy (vira rascunho em revisão)
curl -X POST localhost:8000/sdr/copy/gerar -H 'Content-Type: application/json' -d \
  '{"lead_id": 1, "tipo": "email", "variacao": 0}'

# 5. Aprovar (id da aprovação = 1) e enviar (simulado no MVP)
curl -X POST localhost:8000/sdr/aprovacoes/1/aprovar -H 'Content-Type: application/json' -d '{"revisado_por": "Myck"}'
curl -X POST localhost:8000/sdr/mensagens/1/enviar

# 6. Métricas e CSV
curl localhost:8000/sdr/metricas
curl localhost:8000/sdr/leads/export.csv
```

Referências de conceito (nada copiado por inteiro): `open-ai-sales-agent`
(sub-agentes por ICP, verificação de e-mail, outreach só com aprovação),
`marketingskills` (playbooks de cold-email e copywriting) e `SalesShortcut`
(serviços separados de lead finder, lead manager e SDR).

### A Central de Atendimento (redes sociais)

É a caixa de entrada unificada da agência. Vive no pacote `app/central/`
e na API com prefixo `/central`:

| Área | O que faz |
| --- | --- |
| Caixa de entrada | Conversas de WhatsApp, Instagram, Facebook, Telegram e webchat numa só fila, com status (aberta → em atendimento → aguardando humano → resolvida), prioridade, fila e responsável |
| Adaptadores | Um por canal, com interface comum; no MVP todos são mocks — sem credencial no `.env`, o envio é recusado; com credencial, continua simulado até o provedor real plugar |
| Fluxos | Grafo de blocos (mensagem, pergunta, condição, buscar_base, transferir, encerrar) com variáveis; validação, visualização (nós + arestas) e simulação seca no dashboard; o fluxo de exemplo "Boas-vindas e triagem" já vem carregado |
| Memória | Só as N mensagens mais recentes entram no contexto (`CENTRAL_MEMORIA_MAX`, padrão 20) |
| Base de conhecimento | Documentos locais + busca por similaridade simples, sem API paga; a resposta cita a fonte e, sem base, a IA não inventa — transfere para humano |
| Transferência humana | Fila humana (geral, vendas, suporte, financeiro) com motivo e prioridade; compras, vendas e dados pessoais caem aqui por padrão |
| Aprovação | Mensagem sensível/comercial nasce como rascunho pendente; só sai depois de aprovada (e o envio é simulado no MVP) |
| LGPD | Opt-out e bloqueio barram qualquer contato; exclusão apaga os dados pessoais do contato e anonimiza as mensagens de entrada dele |
| CRM | O contato vincula ao lead do SDR (`lead_id`, com auto-vínculo por e-mail); a conversa mostra o estágio do lead |
| Horário e limites | Atendimento em dias úteis 09:00–18:00 (configurável); fora do horário, mensagem automática e a conversa fica aguardando; no máximo 5 respostas automáticas por conversa antes de transferir |

**Envio (simulado no MVP):** responder pela API (`POST /central/conversas/{id}/responder`)
ou aprovar e enviar um rascunho (`POST /central/aprovacoes/{id}/enviar`) só registra
um envio simulado — e só com credencial do canal configurada (`WHATSAPP_TOKEN`,
`INSTAGRAM_TOKEN`, `FACEBOOK_TOKEN` ou `TELEGRAM_TOKEN` no `.env`). Sem credencial,
o envio é recusado com erro claro. O envio real (API do canal) fica para depois do MVP.

Fluxo de exemplo:

```bash
# 1. Simular a chegada de uma mensagem (webhook de teste)
curl -X POST localhost:8000/central/webhook/whatsapp \
  -H 'Content-Type: application/json' \
  -d '{"identificador": "+5581999990000", "texto": "Qual o horário de atendimento?"}'

# 2. Ver a conversa (histórico completo) e a decisão da Central
curl localhost:8000/central/conversas/1

# 3. Métricas: tempo de 1ª resposta, resolvidas por IA vs humano, fila, por canal
curl localhost:8000/central/metricas

# 4. Mensagem sensível vai para aprovação (rascunho), não sai direto
curl -X POST localhost:8000/central/conversas/1/rascunhos \
  -H 'Content-Type: application/json' -d '{"texto": "Oferta relâmpago: 50% de desconto hoje!"}'
curl localhost:8000/central/aprovacoes
curl -X POST localhost:8000/central/aprovacoes/1/aprovar -H 'Content-Type: application/json' -d '{}'
curl -X POST localhost:8000/central/aprovacoes/1/enviar
```

Referências de arquitetura (conceitos, nada copiado — Chatwoot e Typebot
são AGPL): Chatwoot (inbox por canal, conversa com status/prioridade/
fila/responsável, contato, horário de atendimento) e Typebot (fluxo como
grafo de blocos com variáveis; builder visual + viewer que executa).

## Como o gerente escolhe o bot (roteamento)

Toda tarefa passa por uma **análise de rota** antes de ser distribuída
(`Orquestrador.analisar_rota`, em `app/orchestrator.py`). A análise
pontua cada bot **ativo**:

1. **+10 pontos** se a capacidade pedida (`capacidade`) está nas
   capacidades do bot;
2. **+2 pontos por palavra-chave** do bot encontrada no título ou na
   descrição da tarefa (cada bot declara suas `palavras_chave`, ex.:
   `atendimento` entende "cliente", "dúvida", "suporte"; `marketplace`
   entende "produto", "preço", "estoque", "pedido");
3. **Desempate:** maior `prioridade` (1–10, definida no `bots.yaml`);
   persistindo o empate, vence o nome em ordem alfabética.

Só bots ativos participam. Se nenhum bot pontuar, a tarefa falha com a
explicação ("nenhum bot ativo combina com a capacidade nem com as
palavras da tarefa") — o gerente **nunca inventa um executor**. A
análise fica registrada na tarefa (campo `roteamento`, visível em
`GET /tasks/{id}`) e nos logs.

Exemplo: uma tarefa com `capacidade: "qualquer"` e título "Consultar
preço do produto" vai para o `marketplace` (palavras "preço" e "produto",
4 pontos). Uma tarefa com `capacidade: "atendimento"` vai para o
`atendimento` (10 pontos pela capacidade, mais as palavras-chave).

Exemplos de roteamento (todos com `capacidade: "qualquer"`):

| Tarefa | Vai para | Por quê |
| --- | --- | --- |
| "Prospectar marcas de suplemento para parceria UGC" | `caca_clientes` | prospectar + marcas + parceria + ugc (8 pontos) |
| "Escrever roteiro TikTok do Poedagar" | `afiliados` | roteiro + tiktok (4 pontos; `redes_sociais` só tem tiktok) |
| "Criar post Pinterest de oferta" | `redes_sociais` | post + pinterest (4 pontos; `afiliados` só tem oferta) |
| "Caçar cupons de creatina" | `afiliados` | caçar + cupons (4 pontos) — decisão: caça de ofertas e cupons é do `afiliados`, dono principal da skill `caca-ofertas-geral`; o `marketplace` só usa a skill como apoio ao catálogo |
| "Buscar imagem do relógio" | `pesquisa` | buscar + imagem (4 pontos) |
| "Salvar produto na lista de desejos" | `dados` | salvar + lista (4 pontos; `marketplace` só tem produto) |
| "Fazer follow-up com cliente" | `atendimento` | follow-up + cliente (4 pontos; `caca_clientes` só tem cliente) |
| "Verificar se o site da loja mudou" | `automacao` | verificar + site (4 pontos) |

## Gerente v2 — plano, subtarefas e aprovação

Antes de executar, o Gerente **planeja** a tarefa (`app/planejador.py`,
regras determinísticas, sem LLM): divide em subtarefas numeradas, com
bot responsável, capacidade, dependências e prioridade. Exemplos:

| Tarefa | Subtarefas |
| --- | --- |
| "Preparar campanha de ofertas da semana" | 1. pesquisa → 2. afiliados → 3. redes_sociais → 4. dados |
| "Preparar post do Poedagar" | 1. redes_sociais (preparar_post) |
| "Qualificar leads da semana" | 1. sdr (funil) |
| "Prospectar marcas para parceria UGC" | 1. caca_clientes (prospecção) |

As subtarefas executam em ordem de dependência; o passo de `dados`
recebe o resumo das subtarefas anteriores como entrada. O detalhe da
tarefa (`GET /tasks/{id}`) mostra as subtarefas e as **decisões** do
Gerente (quem escolheu o quê e por quê).

**Fluxo de aprovação:** quando um resultado traz
`requer_aprovacao_humana: True` (post, pedido, abordagem, copy), o
Gerente cria um registro em `aprovacoes` e:

- se ainda há subtarefas depois do passo, a tarefa **pausa** em
  `aguardando_aprovacao` até o humano decidir;
- se era o último passo, a tarefa conclui e a aprovação fica pendente
  para o humano decidir depois (o rascunho não é publicado).

Aprovar (`POST /tasks/{id}/aprovar`) retoma a tarefa; rejeitar
(`POST /tasks/{id}/rejeitar`) cancela. A aba **Aprovações** do
dashboard lista tudo com os dois botões. O SDR tem sua própria fila
(`GET /sdr/aprovacoes`) — separada da fila geral (`GET /aprovacoes`).

**LLM opcional (app/llm/):** o provedor é desacoplado por adaptador
(`local`, `gemini`, `openai`, `litellm`). O padrão é `gemini`
(`LLM_MODELO=gemini-3.5-flash-lite`); sem chave, use `local` — nada do
MVP depende de LLM. A camada SDK (`app/agentes/`, OpenAI Agents SDK)
é opcional e fica atrás de guardrails; retomar uma interrupção do SDK
(`RunState`) está fora do MVP — aprovação e retomada passam pelo
fluxo determinístico. Ver `docs/arquitetura.md`.

## Instalação local

```bash
# 1. Clonar e entrar na pasta
git clone https://github.com/myckf1/bot-agency.git
cd bot-agency

# 2. Criar o ambiente virtual e instalar as dependências
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Configurar o ambiente (opcional — os padrões já funcionam)
cp .env.example .env

# 4. Rodar os testes
pytest -v

# 5. Subir o servidor
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Abra **http://127.0.0.1:8000** para ver o dashboard.

## Instalação com Docker

```bash
cp .env.example .env
docker compose up --build
```

A API fica em **http://localhost:8000** e o banco SQLite persiste no
volume `./data`. A Central de Atendimento sobe junto num segundo
serviço (`central`, porta **8001** — mesma imagem e mesmo banco).
Para parar: `docker compose down`.

## Variáveis de ambiente

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `BOT_AGENCY_DB` | `data/bot-agency.db` | Caminho do banco SQLite |
| `BOT_AGENCY_HOST` | `127.0.0.1` | Host do servidor |
| `BOT_AGENCY_PORT` | `8000` | Porta do servidor |
| `LOG_LEVEL` | `INFO` | Nível de log |
| `LLM_PROVEDOR` | `gemini` | Provedor de modelo: `local`, `gemini`, `openai` ou `litellm` |
| `LLM_MODELO` | `gemini-3.5-flash-lite` | Modelo usado (nunca use modelos 2.5 — 404 p/ chaves novas) |
| `GEMINI_API_KEY` | — | Chave gratuita do Google Gemini (plano gratuito: não envie dados sensíveis) |
| `OPENAI_API_KEY` | — | Chave da OpenAI (só se `LLM_PROVEDOR=openai`) |
| `LITELLM_API_KEY` | — | Chave do LiteLLM (só se `LLM_PROVEDOR=litellm`) |
| `WHATSAPP_TOKEN` | — | Credencial do canal WhatsApp da Central (sem ela, o envio é recusado) |
| `INSTAGRAM_TOKEN` | — | Credencial do canal Instagram da Central |
| `FACEBOOK_TOKEN` | — | Credencial do canal Facebook da Central |
| `TELEGRAM_TOKEN` | — | Credencial do canal Telegram da Central |
| `CENTRAL_MEMORIA_MAX` | `20` | Mensagens recentes que entram no contexto da conversa |
| `CENTRAL_AUTO_MAX_POR_CONVERSA` | `5` | Respostas automáticas por conversa antes de transferir p/ humano |
| `CENTRAL_HORARIO_INICIO` | `09:00` | Início do atendimento |
| `CENTRAL_HORARIO_FIM` | `18:00` | Fim do atendimento |
| `CENTRAL_FILA_PADRAO` | `geral` | Fila padrão da transferência humana |

Nenhuma chave de API externa é obrigatória: com `LLM_PROVEDOR=local`
a agência roda sem LLM e sem chave. Os bots usam só dados locais
e páginas públicas.

## Arquivo de configuração (opcional)

O `config.example.yaml` mostra um exemplo de configuração (servidor,
banco, orquestrador, logs, bots e integrações) **sem nenhuma credencial
real**. Copie para `config.yaml` e ajuste. O servidor lê as variáveis de
ambiente (`.env`) por padrão; o YAML é documentação viva da configuração.

## Endpoints da API

Saúde:

```bash
curl http://127.0.0.1:8000/api/saude
```

Listar bots:

```bash
curl http://127.0.0.1:8000/bots
```

Detalhe de um bot — papel, prioridade, status, resultados e histórico:

```bash
curl http://127.0.0.1:8000/bots/atendimento
```

Pedidos registrados pelo bot marketplace:

```bash
curl http://127.0.0.1:8000/pedidos
```

Fila de aprovação humana (nada é publicado, vendido ou enviado sem
aprovação):

```bash
curl http://127.0.0.1:8000/aprovacoes
curl http://127.0.0.1:8000/aprovacoes?estado=pendente
```

Aprovar ou rejeitar a aprovação pendente de uma tarefa (retoma ou
cancela a tarefa):

```bash
curl -X POST http://127.0.0.1:8000/tasks/1/aprovar \
  -H 'Content-Type: application/json' -d '{"decidido_por": "Myck"}'
curl -X POST http://127.0.0.1:8000/tasks/1/rejeitar \
  -H 'Content-Type: application/json' -d '{"motivo": "copy fora do tom"}'
```

Criar uma tarefa (vai para a fila e o gerente distribui):

```bash
# Atendimento
curl -X POST http://127.0.0.1:8000/tasks \
  -H 'Content-Type: application/json' \
  -d '{"titulo": "Responder cliente", "capacidade": "atendimento",
       "entrada": {"mensagem": "Qual o prazo de entrega?"}}'

# Redes sociais (só prepara — não publica)
curl -X POST http://127.0.0.1:8000/tasks \
  -H 'Content-Type: application/json' \
  -d '{"titulo": "Preparar post", "capacidade": "redes_sociais",
       "entrada": {"tema": "Air Fryer em oferta", "plataforma": "instagram"}}'

# Redes sociais — calendário de 7 dias
curl -X POST http://127.0.0.1:8000/tasks \
  -H 'Content-Type: application/json' \
  -d '{"titulo": "Calendário da semana", "capacidade": "redes_sociais",
       "entrada": {"acao": "calendario", "tema": "Ofertas do dia", "dias": 7}}'

# Marketplace — listar produtos de exemplo
curl -X POST http://127.0.0.1:8000/tasks \
  -H 'Content-Type: application/json' \
  -d '{"titulo": "Ver catálogo", "capacidade": "marketplace",
       "entrada": {"acao": "listar_produtos"}}'

# Marketplace — criar pedido de exemplo
curl -X POST http://127.0.0.1:8000/tasks \
  -H 'Content-Type: application/json' \
  -d '{"titulo": "Criar pedido", "capacidade": "marketplace",
       "entrada": {"acao": "criar_pedido", "produto_id": "EX-001", "quantidade": 2}}'

# Afiliados — relatório de comissões de exemplo
curl -X POST http://127.0.0.1:8000/tasks \
  -H 'Content-Type: application/json' \
  -d '{"titulo": "Relatório de comissões", "capacidade": "afiliados",
       "entrada": {"acao": "relatorio_comissoes"}}'

# Pesquisa
curl -X POST http://127.0.0.1:8000/tasks \
  -H 'Content-Type: application/json' \
  -d '{"titulo": "Pesquisar", "capacidade": "pesquisa",
       "entrada": {"termo": "relógios automáticos"}}'

# Dados (CSV dentro da tarefa)
curl -X POST http://127.0.0.1:8000/tasks \
  -H 'Content-Type: application/json' \
  -d '{"titulo": "Resumir vendas", "capacidade": "dados",
       "entrada": {"formato": "csv", "conteudo": "produto,preco\nA,10\nB,20\n"}}'

# Automação (verificar site)
curl -X POST http://127.0.0.1:8000/tasks \
  -H 'Content-Type: application/json' \
  -d '{"titulo": "Checar site", "capacidade": "automacao",
       "entrada": {"url": "https://example.com", "tipo": "verificar_site"}}'
```

Acompanhar tarefas e logs:

```bash
curl http://127.0.0.1:8000/tasks
curl http://127.0.0.1:8000/tasks/1
curl "http://127.0.0.1:8000/logs?tarefa_id=1"
```

Repetir uma tarefa que falhou e cancelar uma pendente:

```bash
curl -X POST http://127.0.0.1:8000/tasks/1/repetir
curl -X POST http://127.0.0.1:8000/tasks/2/cancelar
```

Adicionar, ativar/desativar e remover bots:

```bash
# Cadastrar um bot de classe conhecida (ver "Como criar um bot novo")
curl -X POST http://127.0.0.1:8000/bots \
  -H 'Content-Type: application/json' \
  -d '{"nome": "dados", "descricao": "Resume CSV e JSON.",
       "capacidades": ["dados", "csv", "json"]}'

curl -X POST http://127.0.0.1:8000/bots/pesquisa/desativar
curl -X POST http://127.0.0.1:8000/bots/pesquisa/ativar
curl -X DELETE http://127.0.0.1:8000/bots/pesquisa
```

Estados de uma tarefa: `pendente` → `em_execução` → `concluída` ou
`falhou` (também pode ser `cancelada`).

## Como criar um bot novo

1. Crie o arquivo `app/bots/meu_bot.py` herdando de `BotBase`:

```python
from app.bots.base import BotBase, campo_obrigatorio

class MeuBot(BotBase):
    nome = "meu_bot"
    descricao = "O que o meu bot faz."
    capacidades = ["minha_capacidade"]

    def executar(self, entrada: dict) -> dict:
        texto = campo_obrigatorio(entrada, "texto")
        # ... seu código aqui (sem credenciais e sem dados reais) ...
        return self._resultado("Feito!", {"texto": texto})
```

2. Registre a classe em `app/registry.py`, no dicionário
   `CLASSES_DISPONIVEIS`:

```python
from app.bots.meu_bot import MeuBot

CLASSES_DISPONIVEIS = {
    # ... os demais ...
    "meu_bot": MeuBot,
}
```

3. Declare o bot no `bots.yaml`:

```yaml
- nome: meu_bot
  descricao: O que o meu bot faz.
  capacidades: [minha_capacidade]
  ativo: true
```

4. Escreva um teste em `tests/test_bots.py` e rode `pytest`.

O gerente passa a distribuir tarefas com `capacidade: minha_capacidade`
para o seu bot automaticamente.

## Arquitetura

```
bot-agency/
├── app/
│   ├── main.py          # API REST (FastAPI) + dashboard
│   ├── orchestrator.py  # Gerente: análise de rota, fila, estados, retry/cancelar
│   ├── registry.py      # Registro de bots (bots.yaml + API)
│   ├── store.py         # SQLite: tarefas, bots, logs, pedidos
│   ├── adapters/        # Adaptadores de marketplace (interface + exemplo)
│   │   ├── marketplace.py
│   │   └── produtos_exemplo.json
│   ├── bots/            # Bots especializados (mesma interface BotBase)
│   │   ├── atendimento.py / redes_sociais.py / marketplace.py
│   │   ├── afiliados.py / pesquisa.py / dados.py / automacao.py
│   │   ├── caca_clientes.py / sdr.py / central.py
│   │   ├── http.py      # Cliente HTTP (proxy + TLS do ambiente)
│   │   └── data/faq.json + campanhas_exemplo.json
│   ├── sdr/             # Pacote SDR: models, store, scoring, copygen,
│   │   │                # prospeccao, crm, compliance, envio (stub), router
│   │   └── __init__.py
│   ├── central/         # Central de Atendimento: models, store,
│   │   │                # adaptadores (mock), fluxos, base_conhecimento,
│   │   │                # motor, compliance, metricas, router
│   │   ├── __init__.py
│   │   └── data/fluxo_boas_vindas.json + base_exemplo.json
│   └── static/index.html  # Dashboard (HTML + JS, sem build)
├── bots.yaml            # Bots iniciais: papel, prioridade, capacidades
├── config.example.yaml  # Exemplo de configuração (sem credenciais)
├── LICENSE              # MIT
├── tests/               # pytest (API, orquestrador, SDR, Central e cada bot)
├── Dockerfile
├── docker-compose.yml   # bot-agency (8000) + central (8001), volume ./data
├── requirements.txt
├── .env.example
└── README.md
```

Fluxo de uma tarefa: `POST /tasks` → o gerente cria a tarefa como
`pendente` → processa em background → **analisa a rota** (capacidade
+10, palavra-chave +2, desempate por prioridade) → escolhe o primeiro
bot **ativo** com a melhor pontuação → executa → grava `concluída` (com
resultado) ou `falhou` (com erro) e registra cada passo em `logs`. A
análise de rota fica salva na tarefa (campo `roteamento`).

## Licença

MIT — ver `LICENSE`. Uso livre, inclusive comercial, mantendo o aviso
de copyright.

## Regras da casa

- Nada de chaves, tokens ou senhas no código — tudo via `.env`.
- Nenhum dado real de nenhuma pessoa — os exemplos usam dados fictícios.
- Logs sem conteúdo sensível.
- O bot de redes sociais **nunca publica sem aprovação humana explícita**.
- O SDR **nunca envia sem aprovação humana explícita** e sem credencial
  configurada; lead sem consentimento, em opt-out ou na lista de bloqueio
  nunca recebe mensagem (LGPD).
- A Central **nunca envia de verdade no MVP** (adaptadores mock, envio
  simulado); mensagem sensível/comercial só sai depois de aprovada por
  um humano; compras, vendas e dados pessoais caem em transferência
  humana por padrão; contato em opt-out ou bloqueado nunca recebe
  mensagem; a exclusão (LGPD) apaga os dados pessoais do contato.
