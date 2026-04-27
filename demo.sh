#!/bin/bash
# demo.sh — Script de demonstração end-to-end da PoC
# Demonstra todos os 4 pilares em sequência
set -e

BASE="http://localhost"
AGENT="http://localhost:9000"
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
RED='\033[0;31m'
NC='\033[0m'

pause() { echo; read -p "  Pressione Enter para continuar..." ; echo; }

header() {
  echo
  echo -e "${CYAN}══════════════════════════════════════════════════════${NC}"
  echo -e "${CYAN}  $1${NC}"
  echo -e "${CYAN}══════════════════════════════════════════════════════${NC}"
}

step() { echo -e "${YELLOW}▶ $1${NC}"; }
ok()   { echo -e "${GREEN}✓ $1${NC}"; }
info() { echo -e "  $1"; }

# ─── Pré-requisitos ─────────────────────────────────────────────────
header "PoC — Empresa Componível Inteligente | Demo End-to-End"
info "Este script demonstra os 4 Pilares do framework em ação"
info "Certifique-se que o stack está rodando: docker compose up -d"
pause

# ─── Pilar 1: Células isoladas ───────────────────────────────────────
header "PILAR 1 — Arquitetura Componível"
step "Verificando que cada célula é independente..."

for cell in pedidos estoque notificacoes; do
  STATUS=$(curl -sf "$BASE/$cell/health" | python3 -c "import sys,json; print(json.load(sys.stdin)['status'])" 2>/dev/null || echo "DOWN")
  [ "$STATUS" = "ok" ] && ok "$cell: UP" || echo -e "${RED}✗ $cell: DOWN${NC}"
done

step "Consultando estoque disponível..."
curl -sf "$BASE/estoque/" | python3 -m json.tool
pause

# ─── Pilar 1: SAGA — Pedido com Estoque Disponível ─────────────────
header "PILAR 1 — SAGA: Pedido com Estoque Disponível"
step "Criando pedido para Notebook Pro (estoque: 10 unidades)..."

RESP=$(curl -sf -X POST "$BASE/pedidos/" \
  -H "Content-Type: application/json" \
  -d '{
    "cliente_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
    "itens": [
      {"produto_id": "11111111-1111-1111-1111-111111111111",
       "quantidade": 1, "preco_unitario": 4999.90}
    ]
  }')

echo "$RESP" | python3 -m json.tool
PEDIDO_ID=$(echo "$RESP" | python3 -c "import sys,json; print(json.load(sys.stdin)['pedido_id'])")
ok "Pedido criado: $PEDIDO_ID (status: PENDENTE)"
info "Evento PedidoCriado publicado no Event Bus..."

step "Aguardando SAGA completar (estoque reserva → pedido confirma → notificação)..."
sleep 4

step "Status final do pedido:"
curl -sf "$BASE/pedidos/$PEDIDO_ID" | python3 -m json.tool
ok "Pedido deve estar CONFIRMADO"

step "Notificação enviada ao cliente:"
curl -sf "$BASE/notificacoes/" | python3 -c "
import sys, json
notifs = json.load(sys.stdin)
if notifs:
    print(json.dumps(notifs[0], indent=2, ensure_ascii=False))
else:
    print('Nenhuma notificação ainda (aguarde alguns segundos)')
"
pause

# ─── Pilar 1: SAGA — Pedido sem Estoque (compensação) ──────────────
header "PILAR 1 — SAGA: Compensação (Estoque Insuficiente)"
step "Criando pedido para Monitor 4K (estoque: 0 unidades)..."

RESP2=$(curl -sf -X POST "$BASE/pedidos/" \
  -H "Content-Type: application/json" \
  -d '{
    "cliente_id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
    "itens": [
      {"produto_id": "44444444-4444-4444-4444-444444444444",
       "quantidade": 1, "preco_unitario": 2499.90}
    ]
  }')

PEDIDO_ID2=$(echo "$RESP2" | python3 -c "import sys,json; print(json.load(sys.stdin)['pedido_id'])")
ok "Pedido criado: $PEDIDO_ID2"
sleep 4

step "Status final (deve ser CANCELADO):"
curl -sf "$BASE/pedidos/$PEDIDO_ID2" | python3 -m json.tool
pause

# ─── Pilar 2: Plataforma — Observabilidade ──────────────────────────
header "PILAR 2 — Engenharia de Plataforma"
step "Verificando métricas Prometheus de cada célula..."

for cell in cell-pedidos cell-estoque cell-notificacoes; do
  COUNT=$(curl -sf "http://localhost:9090/api/v1/query?query=http_requests_total%7Bjob%3D%22$cell%22%7D" \
    2>/dev/null | python3 -c "
import sys, json
d = json.load(sys.stdin)
results = d.get('data', {}).get('result', [])
total = sum(float(r['value'][1]) for r in results)
print(f'{total:.0f}')
" 2>/dev/null || echo "N/A")
  info "$cell: $COUNT requests processados"
done

ok "Dashboard Grafana: http://localhost:3000 (admin/poc123)"
ok "Traces Jaeger: http://localhost:16686"
ok "RabbitMQ Management: http://localhost:15672 (poc/poc123)"
pause

# ─── Pilar 3: Fitness Functions ─────────────────────────────────────
header "PILAR 3 — Arquitetura Evolutiva (Fitness Functions)"
step "Executando FF1: Boundary Isolation..."
python3 fitness-functions/ff_boundary_isolation.py

step "Executando FF2: Contract Tests..."
python3 fitness-functions/ff_contract_tests.py
pause

# ─── Pilar 4: Agente de IA ──────────────────────────────────────────
header "PILAR 4 — IA Agêntica com MCP"

if [ -z "$ANTHROPIC_API_KEY" ] || [ "$ANTHROPIC_API_KEY" = "sua_chave_aqui" ]; then
  echo -e "${YELLOW}  Agente em modo passivo (ANTHROPIC_API_KEY não configurada)${NC}"
  info "Para ativar: export ANTHROPIC_API_KEY=sua_chave && docker compose restart agent-mcp"
else
  step "Consultando agente: estado do sistema..."
  curl -sf -X POST "$AGENT/agente/executar" \
    -H "Content-Type: application/json" \
    -d '{"prompt": "Verifique a saúde do sistema e me dê um resumo do que aconteceu nos pedidos recentes."}' \
    | python3 -c "import sys,json; print(json.load(sys.stdin)['resultado'])"

  pause

  step "Testando detecção autônoma de anomalia..."
  info "Derrubando célula de Estoque por 10 segundos..."
  docker stop cell-estoque > /dev/null 2>&1

  sleep 3
  curl -sf -X POST "$AGENT/agente/executar" \
    -H "Content-Type: application/json" \
    -d '{"prompt": "Verifique urgentemente a saúde do sistema. Há algum problema? Qual a causa e a ação recomendada?"}' \
    | python3 -c "import sys,json; print(json.load(sys.stdin)['resultado'])"

  info "Restaurando célula..."
  docker start cell-estoque > /dev/null 2>&1
  sleep 8
fi

# ─── Resumo ──────────────────────────────────────────────────────────
header "Demo Concluída"
ok "PILAR 1 — Arquitetura Componível: 3 PBCs isolados, SAGA coreografado"
ok "PILAR 2 — Engenharia de Plataforma: Docker, Gateway, Observabilidade"
ok "PILAR 3 — Arquitetura Evolutiva: Fitness Functions no pipeline"
ok "PILAR 4 — IA Agêntica: Agente MCP com monitoramento autônomo"
echo
info "Interfaces disponíveis:"
info "  API Gateway:   http://localhost"
info "  Swagger Pedidos: http://localhost/pedidos/docs"
info "  Grafana:       http://localhost:3000"
info "  Jaeger:        http://localhost:16686"
info "  RabbitMQ:      http://localhost:15672"
info "  Agente MCP:    http://localhost:9000/docs"
info "  Prometheus:    http://localhost:9090"
echo
