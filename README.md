# Bot Agency 🤖

Uma agência de bots completa em Python: um **gerente (orquestrador)** recebe
tarefas, distribui o trabalho entre **bots especializados**, mantém **fila,
estado e logs** em SQLite, e expõe tudo numa **API REST** e num **dashboard
web** simples. Dá para **adicionar e remover bots** pela API ou pelo
`bots.yaml`.

Tudo em pt-BR. Sem dados reais e sem credenciais no código — qualquer
segredo vai para variáveis de ambiente (`.env`).

## Bots iniciais

| Bot | Papel | Prioridade | Capacidades | O que faz |
| --- | --- | --- | --- | --- |
| `atendimento` | Suporte e triagem | 8 | atendimento, faq, triagem | Responde perguntas frequentes (base local `faq.json`) e encaminha para humano quando não sabe |
| `redes_sociais` | Conteúdo e redes sociais | 7 | redes_sociais, posts, legendas, calendario, metricas | Prepara legenda + hashtags + horário, monta calendário de posts e mede resultados do histórico local. **Nunca publica sozinho** — sempre aguarda aprovação humana |
| `marketplace` | Catálogo e pedidos | 7 | marketplace, produtos, precos, estoque, pedidos | Consulta produtos, preços e estoque; registra pedidos. Usa o adaptador de exemplo (dados locais fictícios) — integrações reais plugam em `app/adapters/` |
| `afiliados` | Afiliados e comissões | 7 | afiliados, links, campanhas, comissoes, relatorios | Gera links de exemplo, acompanha campanhas e relata comissões (dados locais fictícios) |
| `pesquisa` | Pesquisa e inteligência | 6 | pesquisa, web, resumo | Pesquisa na web pública (DuckDuckGo, reserva: Wikipédia) e resume com fontes |
| `dados` | Dados e relatórios | 6 | dados, csv, json, estatisticas | Resume CSV/JSON: contagens, médias, mín/máx/soma e valores mais frequentes |
| `automacao` | Monitoramento e automação | 5 | automacao, monitoramento, preco | Verifica se um site respondeu e se mudou (hash); procura preços em R$ na página |

Cada bot tem **papel, prioridade, status (ativo/inativo), resultados e
histórico de execuções** — visíveis em `GET /bots`, em
`GET /bots/{nome}` e no dashboard (clique no nome do bot).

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
volume `./data`. Para parar: `docker compose down`.

## Variáveis de ambiente

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `BOT_AGENCY_DB` | `data/bot-agency.db` | Caminho do banco SQLite |
| `BOT_AGENCY_HOST` | `127.0.0.1` | Host do servidor |
| `BOT_AGENCY_PORT` | `8000` | Porta do servidor |
| `LOG_LEVEL` | `INFO` | Nível de log |

Nenhuma chave de API externa é obrigatória. Os bots usam só dados locais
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
│   │   ├── http.py      # Cliente HTTP (proxy + TLS do ambiente)
│   │   └── data/faq.json + campanhas_exemplo.json
│   └── static/index.html  # Dashboard (HTML + JS, sem build)
├── bots.yaml            # Bots iniciais: papel, prioridade, capacidades
├── config.example.yaml  # Exemplo de configuração (sem credenciais)
├── LICENSE              # MIT
├── tests/               # pytest (API, orquestrador e cada bot)
├── Dockerfile
├── docker-compose.yml   # serviço único na porta 8000, volume ./data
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
