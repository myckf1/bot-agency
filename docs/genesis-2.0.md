# Gênesis 2.0 — Arquitetura: uma máquina, dez funcionários independentes

_Branch `genesis-2.0`. NÃO mergear sem autorização do dono (Myck). Documento de trabalho da Fase 2/3, 07/12/2026._

## 1. Decisão de arquitetura (ordem do dono)

Não precisamos de dez máquinas virtuais. Uma única máquina hospeda vários agentes independentes, cada um com seu próprio ambiente de execução. O que importa é autonomia operacional, memória própria, ferramentas específicas e trabalho simultâneo. Prioridade: colocar os dez produzindo RESULTADOS REAIS primeiro; infraestrutura individual mais poderosa só quando a empresa gerar receita.

## 2. O que é o "ambiente individual" de cada funcionário (neste runtime)

Cada bot tem uma casa própria:

```
files/genesis-2.0/bots/<bot>/
  IDENTITY.md      — missão, skills, regras duras
  MEMORY.md        — memória persistente do funcionário
  queue.jsonl      — fila própria de tarefas (pendente → em_execucao → concluida/falhou)
  checkpoint.json  — último checkpoint (retomada, não recomeço do zero)
  activity.log     — registro de atividade com timestamps
```

No código da agência, o equivalente é `data/bots/<bot>/` (convenção das skills; a criar na provisão). O gerente coordena, delega e fiscaliza — nunca executa sozinho o trabalho dos demais.

## 3. Filas e retomada

- A fila atual da agência é **global e LIFO** (`ORDER BY id DESC`), sem prioridade e sem fila por bot (comprovado no inventário, teste A).
- Tarefa interrompida (`em_execução`) **não se recupera sozinha** (testes B/C do inventário) — `repetir_tarefa` recusa.
- Protótipo validado no teste de carga (`load-test/automacao/per_bot_queue.py`, 12 testes pytest passando): fila **por bot** com prioridade + FIFO, `claim` atômico, `complete`, e `resume_orphans(timeout)` que devolve órfãs para `pendente`. Integração a `app/store.py`/`orchestrator.py` é trabalho futuro e exige aprovação do dono + QA antes de produção. `resume_orphans` precisa de um trigger periódico externo (ex.: cron).

## 4. Alternativas gratuitas testadas (mapa)

| Alternativa | Veredito | Evidência |
|---|---|---|
| Docker / containers isolados | TECNICAMENTE INDISPONÍVEL | `docker --version` / `docker ps` → `command not found`; container `systemd-nspawn`, sem KVM |
| Processos isolados por funcionário | FUNCIONAL | Bot do Telegram já roda isolado (PID 2063, venv próprio) |
| Sessões independentes de navegador (uma por funcionário) | PARCIALMENTE IMPLEMENTADO | Janelas de browser task separadas existem; a agência não usa navegador (grep vazio em `app/`) |
| Playwright p/ operações web autorizadas | PARCIALMENTE IMPLEMENTADO | `npx playwright` 1.65.2 presente; Python sem o módulo; Chromium não instalado (`pip install playwright` + `npx playwright install chromium` pendentes) |
| APIs oficiais das redes sociais | PARCIALMENTE IMPLEMENTADO | Instagram CLI OK, mas conta ligada é a pessoal (`myckvillella`), não a da loja; **não existe conector TikTok**; nunca contornar bloqueios |
| Workers independentes + filas por funcionário | PARCIALMENTE IMPLEMENTADO | Subagentes do Muse executam em paralelo (prova no teste de carga); fila por bot só no protótipo |
| Memória persistente com isolamento por funcionário | PARCIALMENTE IMPLEMENTADO | SQLite por bot testado e funcional (teste D); agência usa 1 banco global; `MEMORY.md` por bot criado nesta fase |
| Painel de acompanhamento individual em tempo real | PARCIALMENTE IMPLEMENTADO | Endpoints `/api/saude`, `/bots`, `/tasks`, `/logs`, `/aprovacoes` retornam 200 (TestClient) com refresh de 5 s — mas a API está **parada** em produção (sem serviço systemd/cron para a agência) |
| Recuperação automática de tarefas interrompidas | PARCIALMENTE IMPLEMENTADO | Mecanismo existe por subtarefa; auto-recuperação não existe; protótipo `resume_orphans` validado em teste |

## 5. Teste de carga — os dez simultaneamente (07/12/2026)

Tarefas reais e diferentes, uma por bot, todas iniciadas às 15:15:39–15:15:40Z (central às 15:16:11Z, enfileirada pelo runtime) e concluídas até 15:19:50Z. Nenhum gasto, contato, publicação ou envio real.

| Bot | Tarefa | Duração | Resultado |
|---|---|---|---|
| atendimento | 2 rascunhos (dúvida Poedagar + triagem geladeira) | ~22 s | Entregue, 0 bloqueios |
| redes_sociais | Shorts geladeira TF39 (rascunho, 1080x1920 30fps 9:16) | 3 min 19 s | Entregue; price-gate bloqueado p/ publicar (reconferir ao vivo) |
| marketplace | Auditoria de integridade de 10 produtos | ~39 s | 10/10 OK |
| afiliados | Validação de 5 links (sem clicar) | 4 min 10 s | 1 bate, 3 bloqueados (shopee.com.br bloqueado p/ leitura), 1 divergência indicada |
| pesquisa | 3 candidatos CASA com evidência | ~2 min | Entregue; sem link direto Shopee (domínio bloqueado p/ leitura) |
| dados | Comparação bot × loja web (10 produtos) | ~54 s | 8 iguais, 2 divergentes (BETTDOW, Cicaplast) |
| automacao | Módulo `per_bot_queue.py` + 12 testes | 1 min 17 s | 12 passed |
| caca_clientes | Dossiê de 3 marcas de suplementos (sem contato) | ~24 s | Entregue, 0 contato |
| sdr | 3 leads sintéticos, scores, rascunho, opt-out, dedup | 2 min 15 s | Entregue; achado: scoring por substring infla cargo |
| central | 3 webhooks simulados (incl. duplicata) | ~4 s exec. | Duplicata detectada e descartada; 0 envios |

**Recursos reais medidos (VM compartilhada, 4 CPUs, ~8 GB RAM, 144 GB livres):**

| Momento | Load average (1 min) | RAM livre | Processos |
|---|---|---|---|
| Baseline 15:14:48Z (antes) | 2,77 | 212 MB | 13 |
| Durante 15:16:21Z (9 rodando) | 4,67 | 215 MB | 19 |
| Final 15:20:55Z (após) | 2,77 | 362 MB | 11 |

**Gargalos encontrados:** RAM livre já era baixa antes do teste (~212–362 MB de ~8 GB; a VM estava com 7,5 GB usados antes de começar) — o limite prático não é CPU e sim memória; o runtime enfileira subagentes (central começou 32 s depois dos demais); leitura ao vivo de Shopee/ML/Amazon por IA segue bloqueada (só navegador do PC do dono ou app). Custo financeiro direto do teste: R$ 0.

**Sobreposição comprovada:** 9 dos 10 funcionários estavam executando ao mesmo tempo entre 15:15:40Z e 15:16:01Z (logs em `files/genesis-2.0/load-test/<bot>/activity.log`); a central entrou às 15:16:11Z e sobrepôs com 6 ainda em execução. Evidência completa em `files/genesis-2.0/load-test/`.

## 6. Ciclo de vida de funcionários (contratar / desligar / substituir / especializar)

- **Contratar:** adicionar entrada em `bots.yaml` (nome, papel, capacidades, skills, `ativo: true`) + criar `files/genesis-2.0/bots/<bot>/` + registrar em `reports/genesis_skills.md`. O orquestrador só roteia bots ativos.
- **Desligar:** `ativo: false` em `bots.yaml` — o histórico e as tarefas do bot são preservados; nada é apagado. Remoção física do registro orfana o histórico (lacuna registrada no inventário) — não remover, apenas desativar.
- **Substituir:** desativar o antigo (`ativo: false`) e ativar o novo com as mesmas capacidades; reatribuir a fila (`queue.jsonl`) e a memória (`MEMORY.md`) por decisão do dono.
- **Especializar:** trocar a lista `skills` do bot em `bots.yaml` (branch + PR + aprovação do dono) sem quebrar roteamento — os IDs dos bots nunca mudam.

## 7. O que NÃO é viável (tecnicamente indisponível, com motivo)

- VM dedicada por bot: VM única compartilhada, sem KVM, RAM livre ~200–350 MB.
- Celular virtual com WhatsApp próprio por bot: emulador BlueStacks no PC do dono está offline (ADB ausente nesta VM); registrar WhatsApp pessoal em emulador deslogaria o celular físico do dono.
- Docker: não instalado no container `systemd-nspawn`.
- Conector TikTok: não existe; publicação TikTok depende de navegador/aprovação.
- Leitura ao vivo de Shopee/ML/Amazon pela IA em nuvem: Shopee bloqueada por política de domínio no `browser.open`; ML/Amazon com bot wall.

## 8. Classificação final (critério 9)

Ver `files/genesis-2.0/inventario.md` (75 itens, dois eixos) e o relatório final da fase. Resumo: FUNCIONAL 34, SIMULADO 5, PARCIALMENTE IMPLEMENTADO 31, TECNICAMENTE INDISPONÍVEL 5 (eixo funcional do inventário).

## 9. O que falta para a próxima fase (precisa do dono)

1. **Autorizar o merge do PR `genesis-2.0`** (ou pedir ajustes) — nada vai para produção sem ele.
2. **Decidir as 2 divergências bot × web** (BETTDOW R$ 325,00 × R$ 308,75; Cicaplast R$ 77,49 × R$ 79,89) e as 3 do catalog-audit de 05/12 (SKMEI 1251, Casio W-218H, BETTDOW).
3. **Escolher o segmento de prospecção** (suplementos × marcas UGC) — prospecção real continua em ZERO.
4. **Aprovar a integração do `per_bot_queue.py`** à agência (fila por bot + `resume_orphans` com cron) após revisão do `dados`.
5. **Ligar a API da agência em produção** (systemd/cron) para o painel de acompanhamento existir de verdade.
6. **Instagram da loja**: a conta ligada ao CLI é a pessoal; vincular @mike.ofertasbrasil.
