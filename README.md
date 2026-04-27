# PoC — Empresa Componível Inteligente

Implementação prática do framework de 4 pilares descrito no artigo  
**"Como Construir uma Empresa Componível Inteligente"** — Rafael Sá Anselmo.

---

## O que esta PoC demonstra

| Pilar | O que é demonstrado | Onde ver |
|---|---|---|
| **1 — Arquitetura Componível** | 3 PBCs isolados, SAGA coreografado via eventos | `cell-pedidos/`, `cell-estoque/`, `cell-notificacoes/` |
| **2 — Engenharia de Plataforma** | API Gateway, observabilidade, CI/CD, templates de célula | `docker-compose.yml`, `infra/` |
| **3 — Arquitetura Evolutiva** | 4 fitness functions automatizadas | `fitness-functions/` |
| **4 — IA Agêntica + MCP** | Agente que monitora e age autonomamente | `agent-mcp/` |

### Domínio escolhido: e-commerce simplificado

```
Cliente → POST /pedidos → [SAGA via eventos] → Confirmado ou Cancelado → Notificação
```

Três PBCs formam a célula piloto:
- **cell-pedidos** — orquestra o ciclo de vida de pedidos
- **cell-estoque** — controla inventário e reservas
- **cell-notificacoes** — envia notificações ao cliente

---

## Pré-requisitos

| Ferramenta | Versão mínima | Verificar |
|---|---|---|
| Docker Desktop | 24+ | `docker --version` |
| Docker Compose | v2 | `docker compose version` |
| Python | 3.12+ | `python3 --version` |
| curl | qualquer | `curl --version` |

---

## Instalação e execução em 5 minutos

### Passo 1 — Clone o repositório

```bash
git clone https://github.com/SEU_USUARIO/poc-empresa-componivel.git
cd poc-empresa-componivel
```

### Passo 2 — Configure as variáveis de ambiente

```bash
cp .env.example .env
```

Edite `.env` e adicione sua chave da API Anthropic (necessária apenas para o Pilar 4):

```bash
ANTHROPIC_API_KEY=sk-ant-...
```

> Sem a chave, os Pilares 1, 2 e 3 funcionam normalmente. O agente fica em modo passivo.

### Passo 3 — Suba o stack completo

```bash
docker compose up -d
```

Aguarde todos os serviços ficarem saudáveis (cerca de 30–60 segundos):

```bash
docker compose ps
```

Você deve ver todos os containers com status `running` ou `healthy`.

### Passo 4 — Verifique a saúde

```bash
curl http://localhost/pedidos/health
curl http://localhost/estoque/health
curl http://localhost/notificacoes/health
```

Todos devem retornar `{"status": "ok"}`.

### Passo 5 — Execute a demo completa

```bash
chmod +x demo.sh
./demo.sh
```

O script guia você pelos 4 pilares com pausas explicativas.

---

## Arquitetura do sistema

```
                        ┌─────────────────┐
                        │   API Gateway   │  :80
                        │    (Traefik)    │
                        └────────┬────────┘
                                 │ roteia por prefixo de path
              ┌──────────────────┼──────────────────┐
              │                  │                  │
     ┌────────▼──────┐  ┌───────▼───────┐  ┌──────▼────────────┐
     │ cell-pedidos  │  │ cell-estoque  │  │ cell-notificacoes │
     │  :8000        │  │  :8000        │  │  :8000            │
     │               │  │               │  │                   │
     │  DB próprio   │  │  DB próprio   │  │  DB próprio       │
     │  (Postgres)   │  │  (Postgres)   │  │  (Postgres)       │
     └───────┬───────┘  └───────┬───────┘  └────────┬──────────┘
             │                  │                    │
             └──────────────────▼────────────────────┘
                        ┌───────────────┐
                        │  Event Bus    │
                        │  (RabbitMQ)   │  :5672
                        └───────────────┘

Regra de boundary: células comunicam-se APENAS via API pública ou eventos.
Nunca compartilham banco de dados.
```

### Fluxo SAGA (happy path)

```
1. Cliente → POST /pedidos/           → cell-pedidos cria pedido (PENDENTE)
2. cell-pedidos → PedidoCriado        → Event Bus
3. cell-estoque ← PedidoCriado        → reserva estoque no próprio DB
4. cell-estoque → EstoqueReservado    → Event Bus
5. cell-pedidos ← EstoqueReservado    → atualiza pedido para CONFIRMADO
6. cell-pedidos → PedidoConfirmado    → Event Bus
7. cell-notificacoes ← PedidoConfirmado → envia notificação ao cliente
```

### Fluxo de compensação (sem estoque)

```
3b. cell-estoque → EstoqueInsuficiente → Event Bus
4b. cell-pedidos ← EstoqueInsuficiente → cancela pedido (CANCELADO)
5b. cell-pedidos → PedidoCancelado     → Event Bus
6b. cell-notificacoes ← PedidoCancelado → avisa cliente
```

---

## Demonstração manual — passo a passo

### Pilar 1 — Testando a SAGA

**Pedido com estoque disponível (Notebook Pro — 10 unidades):**

```bash
# Criar pedido
curl -X POST http://localhost/pedidos/ \
  -H "Content-Type: application/json" \
  -d '{
    "cliente_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
    "itens": [{
      "produto_id": "11111111-1111-1111-1111-111111111111",
      "quantidade": 1,
      "preco_unitario": 4999.90
    }]
  }'

# Copie o pedido_id da resposta e aguarde 3 segundos
sleep 3

# Consulte o status — deve ser CONFIRMADO
curl http://localhost/pedidos/{pedido_id}

# Veja a notificação enviada
curl http://localhost/notificacoes/
```

**Pedido sem estoque (Monitor 4K — 0 unidades):**

```bash
curl -X POST http://localhost/pedidos/ \
  -H "Content-Type: application/json" \
  -d '{
    "cliente_id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
    "itens": [{
      "produto_id": "44444444-4444-4444-4444-444444444444",
      "quantidade": 1,
      "preco_unitario": 2499.90
    }]
  }'

sleep 3

# Deve estar CANCELADO
curl http://localhost/pedidos/{pedido_id}
```

**Repor estoque e criar novo pedido:**

```bash
# Repõe Monitor 4K com 5 unidades
curl -X PUT http://localhost/estoque/44444444-4444-4444-4444-444444444444/repor \
  -H "Content-Type: application/json" \
  -d '{"quantidade": 5}'

# Cria pedido que agora deve ser confirmado
curl -X POST http://localhost/pedidos/ \
  -H "Content-Type: application/json" \
  -d '{
    "cliente_id": "cccccccc-cccc-cccc-cccc-cccccccccccc",
    "itens": [{
      "produto_id": "44444444-4444-4444-4444-444444444444",
      "quantidade": 1,
      "preco_unitario": 2499.90
    }]
  }'
```

---

### Pilar 2 — Plataforma e Observabilidade

**Interfaces disponíveis:**

| Interface | URL | Credenciais |
|---|---|---|
| API Gateway (Traefik) | http://localhost:8080 | — |
| Swagger cell-pedidos | http://localhost/pedidos/docs | — |
| Swagger cell-estoque | http://localhost/estoque/docs | — |
| Grafana (dashboards) | http://localhost:3000 | admin / poc123 |
| Jaeger (tracing) | http://localhost:16686 | — |
| RabbitMQ Management | http://localhost:15672 | poc / poc123 |
| Prometheus | http://localhost:9090 | — |

**Ver métricas de uma célula:**

```bash
# Métricas Prometheus raw
curl http://localhost/pedidos/metrics | grep http_requests

# Query no Prometheus
curl "http://localhost:9090/api/v1/query?query=http_requests_total"
```

**Ver traces distribuídos no Jaeger:**

1. Acesse http://localhost:16686
2. Selecione `cell-pedidos` no dropdown de Service
3. Clique em "Find Traces"
4. Clique em um trace para ver o caminho completo da requisição

---

### Pilar 3 — Fitness Functions

**Executar todas as fitness functions:**

```bash
pip install httpx aio-pika

# Todas de uma vez
python3 fitness-functions/run_all.py

# Individualmente
python3 fitness-functions/ff_boundary_isolation.py  # sem dependências
python3 fitness-functions/ff_contract_tests.py       # requer stack rodando
python3 fitness-functions/ff_latency_p99.py          # requer stack rodando
```

**Teste de Chaos Engineering (blast radius):**

```bash
# Requer Docker com permissão de stop/start
python3 fitness-functions/ff_chaos_bulkhead.py
```

Este teste:
1. Verifica que tudo está saudável
2. Derruba `cell-estoque`
3. Confirma que `cell-pedidos` e `cell-notificacoes` continuam operando
4. Reinicia `cell-estoque` e confirma recuperação automática

**Testar uma violação de boundary (exemplo educativo):**

```bash
# Adicione temporariamente ao cell-pedidos/app/infra/db.py:
# DATABASE_URL_ESTOQUE = "estoque123"  ← referência proibida

# Rode a fitness function
python3 fitness-functions/ff_boundary_isolation.py
# Deve retornar: REPROVADO — violação de boundary detectada
```

---

### Pilar 4 — Agente de IA com MCP

> Requer `ANTHROPIC_API_KEY` configurada no `.env`

**Interface do agente:**

```bash
# Swagger do agente
open http://localhost:9000/docs

# Listar ferramentas MCP disponíveis
curl http://localhost:9000/agente/tools
```

**Executar o agente em linguagem natural:**

```bash
# Verificação de saúde
curl -X POST http://localhost:9000/agente/executar \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Verifique a saúde de todas as células do sistema."}'

# Criar pedido via linguagem natural
curl -X POST http://localhost:9000/agente/executar \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Crie um pedido para o cliente aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa com 2 unidades do produto 22222222-2222-2222-2222-222222222222 a R$199.90 cada."
  }'

# Diagnóstico de sistema
curl -X POST http://localhost:9000/agente/executar \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Há algum produto com estoque baixo? Recomende ações."}'
```

**Demonstrar monitoramento autônomo:**

```bash
# Derrubar uma célula
docker stop cell-estoque

# Em outro terminal, ver o log de monitoramento do agente
curl http://localhost:9000/agente/monitor-log

# O agente detecta a anomalia no próximo ciclo (60s)
# e gera um relatório automático

# Restaurar
docker start cell-estoque
```

---

## Estrutura do repositório

```
poc-empresa-componivel/
│
├── cell-pedidos/              # PBC: Gestão de Pedidos (célula piloto)
│   ├── app/
│   │   ├── domain/
│   │   │   ├── pedido.py      # Entidade + regras de negócio puras
│   │   │   └── events.py      # Contratos de eventos de domínio
│   │   ├── infra/
│   │   │   ├── db.py          # PostgreSQL (SQLAlchemy async)
│   │   │   └── messaging.py   # Producer + Consumer RabbitMQ
│   │   └── api/
│   │       └── routes.py      # FastAPI endpoints
│   ├── main.py                # App principal + OTEL + Prometheus
│   ├── Dockerfile
│   └── requirements.txt
│
├── cell-estoque/              # PBC: Gestão de Estoque
├── cell-notificacoes/         # PBC: Notificações
│
├── agent-mcp/                 # Pilar 4: Agente de IA
│   ├── main.py                # Agente + MCP tools + loop de monitoramento
│   ├── Dockerfile
│   └── requirements.txt
│
├── fitness-functions/         # Pilar 3: Governança automatizada
│   ├── ff_boundary_isolation.py  # FF1: células não cruzam boundaries
│   ├── ff_contract_tests.py      # FF2: APIs respeitam contratos
│   ├── ff_latency_p99.py         # FF3: latência p99 < 200ms
│   ├── ff_chaos_bulkhead.py      # FF4: blast radius contido
│   └── run_all.py                # Executa todas as FFs
│
├── infra/
│   └── monitoring/
│       ├── prometheus.yml
│       ├── grafana-datasources.yml
│       └── grafana-dashboards.yml
│
├── .github/
│   └── workflows/
│       └── fitness-functions.yml  # CI/CD com FFs integradas
│
├── docker-compose.yml         # Stack completo
├── .env.example
├── demo.sh                    # Script de demo end-to-end
└── README.md
```

---

## Arquitetura de dados (sem compartilhamento)

Cada célula tem seu próprio banco de dados PostgreSQL em porta diferente:

| Célula | Banco | Porta | Usuário |
|---|---|---|---|
| cell-pedidos | `pedidos` | 5433 | pedidos |
| cell-estoque | `estoque` | 5434 | estoque |
| cell-notificacoes | `notificacoes` | 5435 | notificacoes |

**Nenhuma célula conhece a senha ou a URL de outra.** A Fitness Function de Boundary Isolation verifica isso automaticamente a cada commit.

---

## Dados de seed para testes

A célula de Estoque é inicializada com 4 produtos:

| UUID | Produto | Estoque |
|---|---|---|
| `11111111-...` | Notebook Pro | 10 unidades |
| `22222222-...` | Mouse Ergonômico | 50 unidades |
| `33333333-...` | Teclado Mecânico | 5 unidades |
| `44444444-...` | Monitor 4K | **0 unidades** ← para testar compensação |

---

## Comandos úteis

```bash
# Ver logs de uma célula específica
docker compose logs -f cell-pedidos

# Ver todos os logs em tempo real
docker compose logs -f

# Reiniciar uma célula sem derrubar o stack
docker compose restart cell-estoque

# Verificar exchanges e filas do RabbitMQ
curl -u poc:poc123 http://localhost:15672/api/exchanges
curl -u poc:poc123 http://localhost:15672/api/queues

# Acessar o banco de dados de uma célula
docker exec -it db-pedidos psql -U pedidos -d pedidos -c "SELECT * FROM pedidos;"

# Parar e limpar tudo (inclusive volumes)
docker compose down -v
```

---

## Troubleshooting

**Células não sobem:**
```bash
docker compose logs cell-pedidos | tail -20
# Verifique se os bancos estão healthy antes das células
docker compose ps db-pedidos
```

**Consumer não está processando eventos:**
```bash
# Verifique a fila no RabbitMQ
curl -u poc:poc123 http://localhost:15672/api/queues/%2F/pedidos.from-estoque
# O campo "messages" deve zerar após alguns segundos
```

**Agente MCP não funciona:**
```bash
# Verifique se a chave está configurada
docker exec agent-mcp env | grep ANTHROPIC
# Veja os logs do agente
docker compose logs agent-mcp
```

**Fitness function de latência falha:**
```bash
# O stack pode estar ainda aquecendo — aguarde 30s e reexecute
sleep 30 && python3 fitness-functions/ff_latency_p99.py
```

---

## Referência — mapeamento com o artigo

| Conceito do artigo | Implementação na PoC |
|---|---|
| Packaged Business Capability (PBC) | Cada `cell-*` é um PBC independente |
| Building Blocks | `Dockerfile` + `docker-compose` + `opentelemetry` embutidos em cada célula |
| Boundary Context | Bancos separados + regra de boundary verificada por fitness function |
| SAGA Pattern | Consumer/Producer assíncrono via RabbitMQ |
| Bulkhead | Células em containers isolados — falha não propaga |
| Fitness Functions | `fitness-functions/ff_*.py` integradas ao GitHub Actions |
| Platform Engineering | Traefik + Prometheus + Grafana + Jaeger como "plataforma" |
| MCP | `agent-mcp/main.py` expõe tools seguindo o padrão MCP |
| Célula Inteligente | Agente monitora, diagnostica e recomenda ações autonomamente |

---

## Próximos passos (além da PoC)

Para evoluir esta PoC em direção a um ambiente de produção, as próximas etapas naturais seriam:

- Adicionar autenticação JWT no API Gateway
- Implementar Pact para testes de contrato entre consumidor e provedor
- Adicionar Kubernetes para orquestração multi-nó
- Implementar circuit breaker (Resilience4j ou tenacity)
- Adicionar service mesh (Istio ou Linkerd) para mTLS entre células
- Expandir o agente com mais ferramentas MCP (analytics, alertas, auto-healing)

---

*PoC desenvolvida com base no artigo "[Como Construir uma Empresa Componível Inteligente](https://www.linkedin.com/pulse/como-construir-uma-empresa-componível-inteligente-rafael-sá-anselmo-jfmjf/)" — Rafael Sá Anselmo (2025)*
