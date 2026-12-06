# Arquitetura — bot-agency (Etapa 1)

> Estado: Gerente v2 + SDK de agentes + aprovação humana formal.
> Base: FastAPI + SQLite, tudo em pt-BR. Nada de credencial no código.

## Visão geral

```
Humano ──► Dashboard / API REST ──► Gerente (Orquestrador)
                                        │  planeja (planejador.py)
                                        │  roteia (analisar_rota)
                                        ▼
              ┌─────────────────────────────────────────┐
              │ Fila SQLite: tarefas, subtarefas,       │
              │ decisoes, aprovacoes, logs, pedidos     │
              └─────────────────────────────────────────┘
                                        │
        ┌───────────┬───────────┬───────┴───────┬───────────┐
   redes_sociais afiliados marketplace caca_clientes sdr ...
   (bots determinísticos — BotBase.executar)
                                        │
                              Camada SDK (opcional)
                        Agent Gerente + especialistas
                        (openai-agents, handoffs, guardrails)
                                        │
                              Provedor de modelo (app/llm/)
                    local | gemini | openai | litellm
```

## Componentes

| Peça | Arquivo | Papel |
| --- | --- | --- |
| Gerente | `app/orchestrator.py` | Recebe tarefas, planeja, roteia, executa em fila, pausa para aprovação, registra decisões. |
| Planejador | `app/planejador.py` | Divide a tarefa em subtarefas ordenadas com dependências e prioridades (regras determinísticas; sem LLM). |
| Banco | `app/store.py` | SQLite: `bots`, `tarefas`, `subtarefas`, `decisoes`, `aprovacoes`, `logs`, `pedidos` (+ tabelas `sdr_*` do SDR). |
| API | `app/main.py` (+ `app/sdr/router.py`) | REST + dashboard; endpoints de tarefas, bots, aprovações e SDR. |
| Bots | `app/bots/*.py` | 9 especialistas determinísticos (`BotBase`). |
| LLM | `app/llm/` | Adaptador de provedor: `local`, `gemini`, `openai`, `litellm`. |
| Agentes SDK | `app/agentes/` | Gerente e especialistas como `Agent`s, com handoffs, guardrails e `needs_approval`. |
| SDR | `app/sdr/` + `app/bots/sdr.py` | Pipeline de vendas (ICP, scoring, copy, CRM, campanhas, aprovação). |
| SOPs | `docs/sops/*.md` | Papéis Gerente, Produto, Pesquisa, Estratégia e Execução. |

## Fluxo de uma tarefa

1. `POST /tasks` cria a tarefa como `pendente`.
2. O Gerente planeja: 1 subtarefa (tarefa simples) ou várias ordenadas
   com dependências (ex.: campanha → pesquisar → roteiro → posts →
   relatório).
3. Cada subtarefa é roteada (capacidade +10, palavra-chave +2) e
   executada pelo bot. O resultado e a decisão ficam registrados.
4. Se o resultado de uma subtarefa pede aprovação humana
   (`requer_aprovacao_humana: True`) **e ainda há subtarefas depois
   dela**, a tarefa pausa em `aguardando_aprovacao` e uma aprovação
   `pendente` aparece no dashboard (aba Aprovações) e em
   `GET /aprovacoes`.
5. `POST /tasks/{id}/aprovar` marca a aprovação, registra a decisão e
   retoma a fila. `POST /tasks/{id}/rejeitar` cancela a tarefa.
   Aprovar **não** publica nada: significa "rascunho aprovado, o humano
   publica/envia quando quiser".
6. Sem mais subtarefas, a tarefa vira `concluída` com o resultado
   agregado. Falha numa subtarefa → tarefa `falhou` (repetir reexecuta
   só as subtarefas pendentes/falhadas).

Tarefa com 1 subtarefa nunca pausa: o trabalho do bot (o rascunho)
conclui e a aprovação fica registrada em `/aprovacoes` para o humano
decidir depois. Isso preserva o comportamento anterior (ex.: preparar
um post conclui com `publicado: False`).

## Decisões registradas

### 1. Provedor de modelo padrão: `gemini` (atualização da decisão do plano)

O plano previa `local` (sem LLM) como padrão. O Myck criou a chave
gratuita do Google Gemini, já conectada e verificada — por isso o
padrão passou a ser `gemini`, modelo `gemini-3.5-flash-lite`
(configurável por `LLM_MODELO`). `local` continua disponível
(`LLM_PROVEDOR=local`) e é o modo de segurança sem chave.

- `gemini-2.5-flash` e `gemini-2.5-flash-lite` retornam 404 para chaves
  novas — o Google diz que não estão mais disponíveis para novos
  usuários. Nunca usá-los como padrão.
- Plano gratuito: respeitar os rate limits e NÃO enviar dados sensíveis
  (o Google pode usar o conteúdo do plano gratuito para melhorar
  produtos). O guardrail remove segredos do prompt antes do envio.
- O caminho determinístico (orquestrador + bots) NÃO usa o provedor:
  a agência funciona inteira sem nenhuma chave. O LLM só entra quando
  o Gerente pede sugestão ou quando a camada SDK é usada.

### 2. Dependências: FastAPI 0.165.2 + pydantic 2.14.4 + starlette 1.10.0

O SDK `openai-agents==0.26.2` exige `pydantic>=2.12.2` e
`starlette>=1.3.1`; o projeto fixava `pydantic==2.10.4` e
`fastapi==0.115.6` (que exige `starlette<0.42`). A subida testada e
aprovada (suíte inteira verde no experimento isolado antes de aplicar):
`fastapi==0.165.2`, `pydantic==2.14.4`, `starlette==1.10.0`
(transitiva), `openai==3.65.0`, `openai-agents==0.26.2`,
`httpx==0.28.1` (inalterado; `httpx2==2.18.0` é transitiva do SDK e não
conflita). A alternativa do plano (fixar SDK antigo) não foi necessária.

### 3. Aprovação humana é mecanismo formal, não flag

`needs_approval=True` nas ferramentas do SDK + tabela `aprovacoes` +
endpoints + aba no dashboard. A trava que já existia em
`redes_sociais` e `caca_clientes` (flags no resultado) agora alimenta o
mesmo mecanismo para todas as tarefas. O SDR tem sua própria fila de
aprovação (`/sdr/aprovacoes`); a fila geral (`/aprovacoes`) cuida das
tarefas da agência.

### 4. SDK é camada opcional; retomada de RunState fica para depois

A camada `app/agentes/` constrói os `Agent`s e executa via `Runner`
quando há LLM. Se o modelo chama uma ferramenta com aprovação, a
execução devolve as interrupções SEM executar a ferramenta — a
persistência/retomada do `RunState` do SDK não entra no MVP; a
aprovação e a continuação passam pelo fluxo determinístico. A execução
de tarefas em produção continua sendo o orquestrador determinístico.

### 5. Reutilizar, não recriar

- Skills Affitor já localizadas em pt-BR
  (`~/workspace/custom-skills/affiliate-tiktok-script-writer/` e
  `affiliate-landing-page-creator/`) são a fonte de verdade das ações
  `roteiro` e `landing` do bot `afiliados` (regras da casa: preço antigo
  antes do novo, link no comentário fixado, sem promessa inventada).
- MetaGPT e Social Stats entram só como conceitos (papéis/SOPs,
  plano com subtarefas, fluxo de aprovação) — nenhum código deles.
- Mapeamento Affitor por estágio → bot: `research` → `pesquisa`/
  `afiliados`; `analytics` → `dados`; `distribution` →
  `redes_sociais` (só rascunho/agendamento interno, nunca publica);
  `automation` → `automacao`; `meta` (`compliance-checker`) → Gerente
  (guardrails antes de aprovar qualquer saída).

### 6. Central de Atendimento: Chatwoot + Typebot como conceitos, não como código

A Central (`app/central/`, API `/central`) é a caixa de entrada
unificada: WhatsApp, Instagram, Facebook, Telegram e webchat entram
pela mesma fila. Referências de arquitetura (nada copiado — Chatwoot e
Typebot são AGPL, o código aqui é original):
- Chatwoot: inbox por canal, conversa com status/prioridade/fila/
  responsável, contato (visitante/lead/cliente), horário de
  atendimento com mensagem fora de horário, transferência humana.
- Typebot: fluxo como grafo de blocos (mensagem, pergunta, condição,
  buscar_base, transferir, encerrar) com variáveis; o `viewer` executa
  e o `builder` desenha — aqui o `GET /central/fluxos/{id}/visualizar`
  devolve nós + arestas para o dashboard e o `POST /testar` simula a
  seco, sem tocar no banco.
- O SDR já existia com CRM/leads e compliance: a Central reutiliza —
  o contato vincula ao lead do SDR (`lead_id`, com auto-vínculo por
  e-mail) e a conversa mostra o estágio do lead; opt-out, bloqueio e
  limite diário seguem o mesmo padrão do `app/sdr/compliance.py`.
- Respostas automáticas são registradas como "simuladas" na conversa
  (existem na caixa de entrada); o envio real passa pelo adaptador do
  canal, que exige credencial no `.env` e aprovação humana quando a
  mensagem é sensível/comercial. Compras, vendas e dados pessoais caem
  em transferência humana por padrão.

## O que fica mockado (sem credencial)

- Publishers de redes sociais, adapters de marketplace (Shopee/ML/
  Amazon) e de afiliados: dados de exemplo locais. Publicação real só
  existe depois que o Myck conectar a conta via OAuth — fora do MVP.
- Envio do SDR: simulado no MVP (sem SMTP/API, o envio é recusado).
- Adaptadores da Central (WhatsApp/Instagram/Facebook/Telegram):
  mocks no MVP — sem token no `.env`, o envio é recusado; com token,
  o envio continua simulado até o provedor real plugar na interface.
- `ProvedorLocal`: sugestões por regras, marcadas `llm: False`.

## Segurança

- Nenhum token/chave/senha em código, log ou YAML (varredura por
  `grep -ri "api[_-]\?key\s*[:=]"` fora de `.env.example` deve voltar
  vazia, exceto a documentação de nomes de variáveis).
- Guardrails bloqueiam segredos, tentativa de furar a aprovação e spam
  em massa, na entrada e na saída.
- Rate limits e `robots.txt`: o cliente HTTP compartilhado
  (`app/bots/http.py`) é o único caminho de saída para a web pública.

## Como verificar

```bash
pytest -q                       # suíte inteira verde
uvicorn app.main:app --port 8000
curl localhost:8000/api/saude   # {"status": "ok"}
# Demonstração: POST /tasks {"titulo": "Preparar campanha de ofertas da semana", ...}
# -> subtarefas em GET /tasks/{id} -> aprovação pendente em GET /aprovacoes
# -> POST /tasks/{id}/aprovar -> tarefa concluída
# Central: POST /central/webhook/whatsapp {"identificador": "+5581999990000", "texto": "Qual o horário de atendimento?"}
# -> resposta da base em GET /central/conversas/1 -> métricas em GET /central/metricas
docker compose config           # válido (o daemon pode estar bloqueado na VM)
```
