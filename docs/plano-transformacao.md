# Plano de transformação — bot-agency

> **Status:** planejamento. Nenhum código foi alterado para escrever este
> documento. Base lida em 2026-12-06 (o repositório estava sendo alterado em
> paralelo por outro agente — distribuição de skills + bot `caca_clientes` —
> por isso a Etapa 0 existe: congelar e reconciliar antes de qualquer mudança).
>
> Repositório: <https://github.com/myckf1/bot-agency> (`main`).
> Licença do projeto: MIT.

## 1. Resumo da base atual (o que já existe e será preservado)

Verificado por leitura do código e por execução de testes em 2026-12-06:
**73 testes passando** (`pytest`, 4 arquivos de teste). Python 3.12,
FastAPI + SQLite, tudo em pt-BR.

| Peça | Estado atual |
| --- | --- |
| **Gerente / Orquestrador** (`app/orchestrator.py`) | Recebe tarefas em pt-BR, analisa a rota e distribui. Pontuação: +10 se a capacidade pedida está nas capacidades do bot, +2 por palavra-chave encontrada no título/descrição; desempate por prioridade (1–10) e nome A–Z. **Nunca inventa um executor**: sem pontuação, a tarefa falha com explicação. A análise fica salva na tarefa (campo `roteamento`). |
| **Fila e estados** (`app/store.py`, SQLite) | Tabelas `bots`, `tarefas`, `logs`, `pedidos`. Estados: `pendente` → `em_execução` → `concluída` / `falhou` / `cancelada`. Retry (`repetir_tarefa`) e cancelamento já existem. `store.py` tem migração automática de colunas novas. |
| **Bots** (`app/bots/`, 8 classes) | `atendimento`, `redes_sociais`, `marketplace`, `afiliados`, `pesquisa`, `dados`, `automacao` + `caca_clientes` (prospecção, criado pelo trabalho em paralelo). Todos herdam de `BotBase` (`executar(entrada) -> {"ok", "resumo", "detalhes"}`) e declaram `capacidades`, `palavras_chave`, `papel`, `prioridade` e `skills`. |
| **Skills** | 11 skills distribuídas (campo `skills:` nas classes e no `bots.yaml` — ver ressalva abaixo): `tiktok-shop-afiliado`, `affiliate-tiktok-script-writer`, `affiliate-landing-page-creator`, `caca-ofertas-geral`, `pinterest-afiliado`, `social_publishing`, `social_content_performance`, `customer_outreach`, `smb_product_shots`, `remember_products`, `image_search`. |
| **API REST** (`app/main.py`) | `GET /api/saude`, `GET /bots`, `GET /bots/{nome}`, `POST /bots`, `DELETE /bots/{nome}`, ativar/desativar, `GET /pedidos`, `POST /tasks` (processa em background), `GET /tasks`, `GET /tasks/{id}`, `POST /tasks/{id}/repetir`, `POST /tasks/{id}/cancelar`, `GET /logs`. |
| **Dashboard** (`app/static/index.html`, 157 linhas, sem build) | Lista bots e tarefas. **Não tem tela de aprovação humana** (confirmado por busca no arquivo). |
| **Adapters** (`app/adapters/`) | Só `marketplace.py`: interface `AdaptadorMarketplace` + `AdaptadorExemplo` (dados locais fictícios). `obter_adaptador("exemplo")` é o único disponível. |
| **Infra** | `Dockerfile` (python:3.12-slim, uvicorn na porta 8000), `docker-compose.yml` (serviço único, volume `./data` para o SQLite), `.env.example` (sem nenhuma chave obrigatória), `config.example.yaml` (servidor, banco, orquestrador, logs, bots, integrações — sem credenciais). |
| **Regras da casa já no código** | Nada de chaves/tokens/senhas no código (tudo via `.env`); nenhum dado real (exemplos fictícios); `redes_sociais` **nunca publica sozinho** — só prepara e marca `requer_aprovacao_humana: True`, `publicado: False`; `caca_clientes` **nunca envia abordagem sozinho** — rascunho com `enviado: False`. |
| **Limites atuais** | Bots 100% determinísticos (regras locais, sem nenhum LLM); o Gerente não divide tarefas em subtarefas nem registra decisões (só logs de texto); sem aprovação humana formal (só flags nos resultados); sem calendário, inbox ou analytics; sem adapters reais. |

### Ressalva: `bots.yaml` desatualizado no momento do planejamento

O `bots.yaml` lido lista só os 7 bots originais, sem o campo `skills:` e
sem o `caca_clientes`. O `registry.py` (`sincronizar_bots`) contorna isso
porque usa os atributos da classe como fallback quando o YAML não traz o
campo — por isso os testes passam. Mas o YAML é a fonte declarada de
verdade ("o gerente só distribui para bots ativos" + "declare o bot no
`bots.yaml`"). A Etapa 0 reconcilia o arquivo antes de qualquer outra
mudança; nenhuma etapa posterior pode assumir o YAML como correto sem
essa reconciliação.

## 2. O que será aproveitado de cada referência

Pesquisa feita por clone raso em `/tmp` (só leitura, fora do projeto).

### 2.1 MetaGPT — <https://github.com/FoundationAgents/MetaGPT> (MIT)

- **O que é:** framework multi-agente que simula uma empresa de software
  (61 MB de código; Python 3.9 a <3.12). Filosofia central:
  `Code = SOP(Team)` — o procedimento operacional padrão (SOP) é o código.
- **Conceitos aproveitados (só estes):**
  - **Papéis com perfil, objetivo e restrições** (`metagpt/roles/role.py`:
    `profile`, `goal`, `constraints`, estados de pensar/agir): viram os
    papéis **Gerente, Produto, Pesquisa, Estratégia e Execução** da nossa
    agência — cada um com um SOP escrito (documento curto em pt-BR),
    não com uma classe gigante.
  - **Plano com subtarefas e dependências** (`metagpt/strategy/planner.py`:
    `Plan`, `Task`, `TaskResult`; `metagpt/schema.py`): o Gerente v2
    divide a tarefa em subtarefas ordenadas, cada uma com executor,
    estado e resultado — é o coração da Etapa 1.
  - **Time que orquestra papéis** (`metagpt/team.py`, classe `Team`):
    inspiração para o Gerente coordenar vários agentes numa mesma tarefa,
    em vez de despachar para um único bot.
  - **Configuração multi-provedor** (`config/config2.example.yaml`:
    `llm.api_type` aceita `openai`, `azure`, `ollama`, `groq` etc.):
    reforça a decisão de desacoplar o provedor de modelo por adaptador.
- **O que NÃO será copiado:** o framework inteiro (RoleZero, ActionGraph,
  ActionNode, dezenas de actions de engenharia de software), a dependência
  de LLM em tudo, nem o `pip install metagpt`. O projeto continua pequeno
  e em FastAPI + SQLite.

### 2.2 openai-agents-python — <https://github.com/openai/openai-agents-python> (MIT, conforme `LICENSE` do repositório; Copyright 2025 OpenAI)

- **O que é:** SDK leve para agentes. Versão verificada: **0.26.2**
  (o wheel `openai_agents-0.26.2-py3-none-any.whl` baixa do PyPI;
  exige Python ≥ 3.10 — o projeto usa 3.12, compatível).
- **Conceitos aproveitados:**
  - **`Agent` + `Runner`** (`Agent(name, instructions, tools, handoffs)`,
    `Runner.run_sync`): o Gerente vira um agente SDK e cada bot
    especialista vira um agente com `handoffs` para os outros — o
    roteamento por pontuação (que já existe e funciona) continua como
    primeira camada; o SDK entra como camada de execução/LLM, não como
    substituto do roteador.
  - **Handoffs**: delegação Gerente → especialista com rastreamento
    (quem recebeu o quê, por quê).
  - **Ferramentas com aprovação** (`@tool(needs_approval=True)` e
    `Agent.as_tool(..., needs_approval=...)`): é o mecanismo formal de
    **aprovação humana** que falta hoje — a execução pausa, vira
    `RunState`, e só continua depois de `state.approve()` ou
    `state.reject()`. Mapeia direto para a trava "nunca publicar/comprar/
    vender sem aprovação explícita".
  - **Guardrails** (validação de entrada/saída): trava contra spam,
    conteúdo fora das regras da casa e dados inventados.
  - **Tracing e Sessions**: histórico de decisões e execuções com
    rastreamento (substitui parte dos logs de texto atuais).
  - **Provedor desacoplado**: `MultiProviderMap` (prefixo → provedor) e
    as extensões `litellm_model` / `any_llm_model` (`src/agents/
    extensions/models/`) permitem 100+ LLMs sem amarrar o código à
    OpenAI. O projeto terá seu próprio adaptador fino por cima
    (`app/llm/`), para trocar de provedor só por variável de ambiente.
- **Atenção (conflito de dependências, verificado no `pyproject.toml`
  do SDK):** o SDK exige `pydantic>=2.12.2,<3`, `openai>=3.0.0,<4` e
  `httpx2>=2.12.0`. O projeto hoje fixa `pydantic==2.10.4` e usa
  `httpx==0.28.1`. A Etapa 1 precisa subir o `pydantic` para ≥ 2.12.2
  (o `httpx2` é pacote separado e não conflita com o `httpx` atual) e
  rodar a suíte inteira depois da troca. Se a subida quebrar algo, a
  alternativa é fixar uma versão anterior do SDK compatível com
  `pydantic 2.10` — decidir na Etapa 1, antes de escrever código de
  agente, e registrar a decisão em `docs/arquitetura.md`.

### 2.3 Affitor affiliate-skills — <https://github.com/Affitor/affiliate-skills> (MIT, ~830 estrelas)

- **O que é:** registro de skills de afiliados em 8 estágios
  (`registry.json`): `research`, `content`, `blog`, `landing`,
  `distribution`, `analytics`, `automation`, `meta` — cerca de 40 skills
  (ex.: `tiktok-script-writer`, `landing-page-creator`,
  `commission-calculator`, `competitor-spy`, `compliance-checker`,
  `social-media-scheduler`, `performance-report`, `content-repurposer`).
- **O que será aproveitado:**
  - **Reutilizar, não recriar:** o projeto JÁ tem as versões localizadas
    em pt-BR de `tiktok-script-writer` e `landing-page-creator` em
    `~/workspace/custom-skills/affiliate-tiktok-script-writer/` e
    `~/workspace/custom-skills/affiliate-landing-page-creator/` (com as
    regras da casa: preço antigo antes do novo, link no comentário
    fixado, narração dentro do vídeo, animação real). O plano mantém
    essas duas como fonte de verdade e só aponta para elas.
  - **Mapear as demais skills por estágio → bot** (Etapa 1): `research`
    (`find-and-verify-affiliate-program`, `commission-calculator`,
    `competitor-spy`) → `pesquisa`/`afiliados`; `analytics`
    (`performance-report`, `conversion-tracker`) → `dados`;
    `distribution` (`social-media-scheduler`) → `redes_sociais` **só
    como rascunho/agendamento interno, nunca publicando**;
    `automation` (`content-repurposer`) → `automacao`;
    `meta` (`compliance-checker`) → Gerente (checagem de conformidade
    antes de aprovar qualquer saída).
  - **Licença:** MIT — manter o aviso de copyright. As skills locais já
    trazem `LICENSE.txt`; qualquer skill nova copiada do repositório
    precisa trazer o `LICENSE.txt` junto.
- **O que NÃO será feito:** importar o repositório inteiro nem o
  `registry.json` deles; o projeto usa só os playbooks (texto) que fazem
  sentido para a agência, um por vez, com dono e teste.

### 2.4 Social Stats — <https://github.com/cbsshekhawat18-lab/social-stats-social-media-manager> (MIT)

- **O que é:** plataforma open-source de gestão de redes sociais
  (Django + React, 390+ testes de backend). Publica em Facebook,
  Instagram, YouTube, LinkedIn e Google Business; tem composer,
  calendário, inbox (incl. WhatsApp), analytics e workspaces multi-cliente.
- **Conceitos aproveitados (modelo e fluxo, não o código):**
  - **Publishers por plataforma atrás de um orquestrador**
    (`backend/social_stats/publishers/`: `base.py`, `facebook.py`,
    `instagram.py`, `youtube.py`, `linkedin.py`, `gmb.py`): é o modelo
    para os adapters de redes sociais da Etapa 2 — uma interface comum
    (`Publisher`) e um adaptador por plataforma, todos em modo
    rascunho/mock até haver credencial OAuth.
  - **Fluxo de aprovação** (`orchestrator.py`: `post.status =
    'pending_approval'`; `ApprovalAwareMixin`; `approval_views.py` e
    `approval_executors.py`; testes de round-trip de aprovação): o
    pipeline `rascunho → aguardando aprovação → aprovado → agendado →
    publicado` é o modelo para a aprovação humana da Etapa 1, adaptado
    para as nossas tabelas SQLite.
  - **Calendário, composer, inbox e analytics** (`calendar_views.py`,
    `composer_views.py`, `inbox_views.py`, `dashboard_views.py`): viram
    as tabelas `posts_agendados`, `mensagens_inbox` e `metricas` e as
    abas do dashboard na Etapa 2 — com dados locais de exemplo até
    haver integração real.
  - **Postgres + Redis no compose** (serviços `postgres:16-alpine` e
    `redis:7-alpine`): é o modelo para a Etapa 3 (opções futuras via
    `profile` do Compose, sem virar obrigatório).
- **O que NÃO será feito:** copiar o Django/React nem importar o
  repositório; **não implementar publicação real sem credenciais** —
  nenhum publisher real é ativado sem OAuth do usuário; sem isso, tudo
  fica em rascunho.

## 3. Etapas (em ordem — MVP primeiro)

### Etapa 0 — Congelar e reconciliar (pré-requisito, antes de qualquer código novo)

**Objetivo:** deixar a base num estado conhecido e verde, já que outro
agente está alterando o repo em paralelo.

| Ação | Arquivos |
| --- | --- |
| Esperar o trabalho paralelo terminar (skills + `caca_clientes`) e rodar a suíte completa | — (verificação) |
| Reconciliar `bots.yaml` com as classes: incluir `caca_clientes` e o campo `skills:` de cada bot (o YAML é a fonte declarada; hoje ele está atrás das classes) | `bots.yaml` (modificar) |
| Commit de base com a mensagem `chore: reconciliar bots.yaml com skills e caca_clientes` | — (git) |

**Verificação:** `pytest -q` verde (73 testes no momento do
planejamento; o número final é o que a suíte reportar após a
reconciliação) + `GET /bots` listando os 8 bots com `skills`.

### Etapa 1 — MVP: Gerente v2 + SDK de agentes + aprovação humana

**Objetivo:** uma tarefa em português entra, o Gerente divide em
subtarefas, escolhe os agentes, define prioridades, executa em fila com
aprovação humana, e tudo fica registrado (decisões, logs, resultados).

**Arquivos:**

| Ação | Arquivos |
| --- | --- |
| Criar: modelo de subtarefas e decisões no banco | `app/store.py` (modificar: tabelas `subtarefas`, `decisoes`, `aprovacoes`) |
| Criar: papéis como SOPs documentados (Gerente, Produto, Pesquisa, Estratégia, Execução) | `docs/sops/gerente.md`, `docs/sops/produto.md`, `docs/sops/pesquisa.md`, `docs/sops/estrategia.md`, `docs/sops/execucao.md` (criar) |
| Criar: decomposição de tarefas no Gerente (tarefa → subtarefas ordenadas com dependências, executor e prioridade; sem LLM: decomposição por regras a partir da capacidade e das palavras-chave; com LLM: o SDK sugere e o Gerente valida) | `app/orchestrator.py` (modificar), `app/planejador.py` (criar) |
| Criar: adaptador de provedor de modelo (interface + implementações) | `app/llm/__init__.py`, `app/llm/provedor.py`, `app/llm/openai.py`, `app/llm/litellm.py`, `app/llm/local.py` (criar; `local` = modo determinístico atual, sem LLM, e é o **padrão**) |
| Criar: camada de agentes do SDK (Gerente como `Agent`, bots como `Agent.as_tool` com handoffs, guardrails, tracing; `needs_approval=True` em toda ferramenta que publica, compra, vende ou envia) | `app/agentes/__init__.py`, `app/agentes/gerente.py`, `app/agentes/especialistas.py`, `app/agentes/guardrails.py` (criar) |
| Criar: aprovação humana (tabela + endpoints + tela no dashboard) | `app/main.py` (modificar: `POST /tasks/{id}/aprovar`, `POST /tasks/{id}/rejeitar`, `GET /aprovacoes`), `app/static/index.html` (modificar: aba Aprovações) |
| Modificar: bots especialistas (social media, afiliados, marketplace) — ganhar as ações novas mapeadas das skills Affitor (roteiro, landing, relatório de performance, caça de ofertas) mantendo as travas atuais | `app/bots/redes_sociais.py`, `app/bots/afiliados.py`, `app/bots/marketplace.py` (modificar) |
| Modificar: dependências e config | `requirements.txt` (modificar: `openai-agents==0.26.2`, subir `pydantic` para `>=2.12.2,<3` — ver §2.2), `.env.example` (modificar: `LLM_PROVEDOR=local`, `LLM_MODELO=`, `OPENAI_API_KEY=`, `LITELLM_API_KEY=` — só nomes, sem valores), `config.example.yaml` (modificar: seção `llm:`) |
| Criar: documentação de arquitetura | `docs/arquitetura.md` (criar) |
| Criar: testes novos | `tests/test_planejador.py`, `tests/test_aprovacao.py`, `tests/test_llm.py`, `tests/test_agentes.py` (criar) |
| Modificar: README | `README.md` (modificar: Gerente v2, aprovação, LLM opcional, novos endpoints) |

**Dependências novas:** `openai-agents==0.26.2` (+ transitivas
`openai>=3`, `pydantic>=2.12.2`, `httpx2`). Opcional, só se o usuário
escolher LiteLLM: `litellm` (instalar depois, não no MVP).

**Verificação:** `pytest -q` verde (inclui os 4 arquivos novos);
`POST /tasks` com uma tarefa composta ("Preparar campanha de ofertas da
semana") gera subtarefas visíveis em `GET /tasks/{id}`; uma ferramenta
marcada com `needs_approval` pausa e só continua após
`POST /tasks/{id}/aprovar`; `LLM_PROVEDOR=local` (padrão) executa tudo
sem nenhuma chave de API; `docker compose config` válido.

### Etapa 2 — Adapters separados + social (calendário, inbox, analytics)

**Objetivo:** cada integração externa vive num adaptador próprio, e o
bot de redes sociais ganha calendário, inbox e analytics — tudo em modo
rascunho/mock até haver credencial.

**Arquivos:**

| Ação | Arquivos |
| --- | --- |
| Criar: interface comum de publisher + adaptadores mock por plataforma | `app/adapters/redes_sociais.py` (criar: `Publisher`, `PublisherMock`, `InstagramMock`, `TiktokMock`, `PinterestMock`), `app/adapters/afiliados.py` (criar: `AdaptadorAfiliados`, `AfiliadosMock`), `app/adapters/marketplace.py` (modificar: registrar `ShopeeMock`, `MercadoLivreMock`, `AmazonMock` ao lado do `exemplo`; todos mock, sem chamada real) |
| Criar: tabelas e endpoints de social | `app/store.py` (modificar: `posts_agendados`, `mensagens_inbox`, `metricas`), `app/main.py` (modificar: `GET/POST /social/calendario`, `GET /social/inbox`, `GET /social/analytics`, `POST /social/posts/{id}/aprovar`) |
| Criar: ações novas no bot de redes sociais (agendar rascunho, listar inbox local, resumir métricas locais) | `app/bots/redes_sociais.py` (modificar) |
| Criar: rate limit e respeito a `robots.txt` no cliente HTTP compartilhado | `app/bots/http.py` (modificar: `respeitar_robots()`, pausa mínima entre requisições por domínio, `User-Agent` identificável) |
| Modificar: dashboard (abas Calendário, Inbox, Analytics) | `app/static/index.html` (modificar) |
| Criar: testes novos | `tests/test_adapters.py`, `tests/test_social.py` (criar) |
| Modificar: README + arquitetura | `README.md`, `docs/arquitetura.md` (modificar) |

**Dependências novas:** nenhuma (mocks não precisam de SDK de
plataforma). Adapters reais (ex.: `instagrapi`, SDKs oficiais) só entram
quando o usuário conectar a conta — fora desta etapa.

**Verificação:** `pytest -q` verde; `GET /social/calendario` e
`GET /social/analytics` respondem com dados de exemplo; nenhum adapter
real é instanciado sem credencial (teste que prova isso);
`docker compose up` sobe e o dashboard mostra as 3 abas novas.

### Etapa 3 — Hardening e opções futuras (Postgres/Redis, docs finais)

**Objetivo:** deixar a agência pronta para crescer sem reescrever o
núcleo, e fechar a documentação.

**Arquivos:**

| Ação | Arquivos |
| --- | --- |
| Criar: backend de banco plugável (SQLite continua o padrão; Postgres via `DATABASE_URL`) | `app/store.py` (modificar: fábrica de backend), `app/store_sqlite.py` (criar: move o código atual), `app/store_postgres.py` (criar: mesma interface, `psycopg`) |
| Modificar: Compose com serviços opcionais | `docker-compose.yml` (modificar: serviços `postgres` e `redis` em `profiles: ["escala"]`, sem subir por padrão), `Dockerfile` (modificar só se precisar de driver novo) |
| Criar: fila com Redis como opção (o `BackgroundTasks` atual continua o padrão; Redis só se `REDIS_URL` estiver definido) | `app/fila.py` (criar) |
| Modificar: segurança e conformidade (guardrail de saída, varredura de segredos nos logs, `robots.txt` obrigatório em todo adapter de leitura web) | `app/agentes/guardrails.py`, `app/bots/http.py` (modificar) |
| Modificar: docs finais | `docs/arquitetura.md` (modificar: diagrama final + decisões), `README.md` (modificar), `.env.example` (modificar: `DATABASE_URL=`, `REDIS_URL=`), `config.example.yaml` (modificar: seção `banco:` com `tipo: sqlite|postgres`) |
| Criar: testes novos | `tests/test_store_postgres.py` (criar; pula se não houver Postgres — `pytest.mark.skipif`), `tests/test_fila.py` (criar) |

**Dependências novas:** `psycopg[binary]` e `redis` (só no grupo
opcional; o padrão continua sem elas).

**Verificação:** `pytest -q` verde com SQLite; `docker compose --profile
escala config` válido; teste de fumaça com Postgres local (se
disponível) criando uma tarefa de ponta a ponta; README e arquitetura
descrevendo o estado final sem divergir do código.

## 4. Requisitos obrigatórios — onde cada um é garantido

| Requisito | Garantia no plano |
| --- | --- |
| Gerente recebe tarefas em português | Já existe (`POST /tasks`, `titulo`/`descricao` em pt-BR); Etapa 1 mantém e documenta no SOP do Gerente |
| Gerente divide em subtarefas, seleciona agentes, define prioridades | Etapa 1 (`app/planejador.py` + tabelas `subtarefas`/`decisoes`) |
| Agentes especialistas em social media, afiliados e marketplace | Já existem; Etapa 1 amplia as ações com as skills Affitor |
| Histórico de decisões, logs e resultados | Logs já existem; Etapa 1 soma `decisoes` (quem/o quê/por quê/quando) + tracing do SDK |
| Fila com rerun, cancelamento e aprovação humana | Rerun/cancelar já existem; aprovação humana chega na Etapa 1 (tabela `aprovacoes` + endpoints + UI) |
| Dashboard web, API REST e Docker Compose | Já existem; Etapas 1–2 ampliam; Etapa 3 valida |
| SQLite agora; Postgres e Redis como opções futuras | Etapa 3 (`DATABASE_URL`/`REDIS_URL`, `profiles: ["escala"]`) |
| Adapters separados (redes sociais, marketplaces, afiliados) | Etapa 2 (`app/adapters/redes_sociais.py`, `afiliados.py`, `marketplace.py`) |
| Nunca publicar/comprar/vender sem aprovação explícita | Trava já existe em `redes_sociais` e `caca_clientes`; Etapa 1 estende a todos via `needs_approval=True` + tabela `aprovacoes`; Etapa 2 mantém publishers em mock |
| Tokens só em variáveis de ambiente ou vault | Já é regra da casa; Etapa 1 soma as vars `LLM_*` no `.env.example` (sem valores); nenhum token em código, log ou YAML |
| Respeitar termos de uso, `robots.txt` e rate limits | Etapa 2 (`app/bots/http.py`: `respeitar_robots()`, pausa por domínio); Etapa 3 (guardrail) |
| Sem spam, sem login com senha de terceiros, sem evasão de CAPTCHA | Guardrail da Etapa 1 + regra explícita nos SOPs; nenhum adapter faz login com senha — só OAuth do usuário, fora deste plano |
| Testes, README, `.env.example` e doc de arquitetura | Cada etapa lista seus testes e docs; `docs/arquitetura.md` nasce na Etapa 1 |
| MVP funcional primeiro, melhorias depois | Etapas 0 → 1 → 2 → 3, cada uma verificável sozinha |
| Plano antes de alterar o código | Este documento; nenhuma etapa começa sem o `pytest` verde da anterior |

## 5. Riscos e decisões em aberto

1. **Provedor de modelo padrão (a decisão mais importante).**
   Padrão decidido neste plano: **`local` (sem LLM)** — os bots atuais
   são determinísticos e funcionam sem nenhuma chave. O LLM é uma camada
   opcional que só liga quando o Myck escolher um provedor e fornecer a
   chave. Alternativas: OpenAI direto (`OPENAI_API_KEY`) ou LiteLLM
   (100+ provedores, uma chave só). Custo e qualidade dependem da
   escolha; nada no MVP depende dela.
2. **Conflito de versão do `pydantic`.** O SDK exige
   `pydantic>=2.12.2`, o projeto fixa `2.10.4`. A Etapa 1 deve subir o
   `pydantic` e rodar a suíte inteira; se quebrar, a saída é fixar uma
   versão anterior do SDK compatível com `2.10` (a registrar em
   `docs/arquitetura.md`).
3. **MetaGPT é grande demais para copiar.** Só os conceitos da §2.1
   entram. Se alguém propuser importar o pacote, recusar: ele exige
   Python < 3.12 (o projeto usa 3.12) e puxa dezenas de dependências.
4. **Social Stats é Django + React — não reutilizar código.** Só o
   modelo de dados e o fluxo de aprovação. Reescrever em FastAPI +
   SQLite é mais barato que adaptar o Django deles.
5. **O que fica mockado sem credenciais.** Publishers de redes sociais,
   adapters de marketplace (Shopee/ML/Amazon) e de afiliados nascem como
   mocks com dados de exemplo. Publicação real só existe depois que o
   Myck conectar a conta via OAuth — fora do escopo deste plano.
6. **Trabalho em paralelo no mesmo repo.** A Etapa 0 existe por isso:
   enquanto outro agente altera skills e bots, nenhuma etapa pode
   assumir o estado do `main` sem rodar `pytest` e reconciliar o
   `bots.yaml` primeiro.
7. **Aprovação humana pode travar a fila.** Tarefa aguardando aprovação
   fica em `aguardando_aprovacao` e não bloqueia as demais; o dashboard
   mostra a fila de aprovações. Se o Myck não aprovar em 7 dias, a
   tarefa expira para `cancelada` (regra a confirmar com ele na Etapa 1).

## 6. Verificação final (ao concluir cada etapa)

- `pytest -q` verde (a suíte inteira, não só os testes novos).
- `uvicorn app.main:app` sobe e `GET /api/saude` responde `{"status": "ok"}`.
- `docker compose config` válido; `docker compose up` sobe (na VM de
  desenvolvimento o daemon pode estar bloqueado — nesse caso, validar
  só o `config` e registrar a limitação, como foi feito no build inicial).
- Demonstração ao vivo por etapa: criar uma tarefa real pela API e
  mostrar o roteamento, as subtarefas, a decisão registrada e (Etapa 1
  em diante) a aprovação humana.
- Nenhum segredo em código, log ou YAML (varredura por `grep` de
  `token|secret|password|api_key` fora de `.env.example`).
