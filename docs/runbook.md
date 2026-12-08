# Runbook local MVP

## 1. Khởi động

```bash
cd /home/whoami/personal/fintech-aws-emulator-lab
./scripts/security-check.sh
docker compose up --build -d
docker compose ps
```

Kiểm tra các service:

```bash
curl -fsS http://127.0.0.1:8081/healthz | jq
curl -fsS http://127.0.0.1:8081/readyz | jq
curl -kfsS https://127.0.0.1:9297/__admin/health
curl -fsS http://127.0.0.1:8080/healthz | jq
curl -fsS http://127.0.0.1:8080/readyz | jq
```

## 2. Register và login qua Keycloak adapter

```bash
curl -fsS -X POST http://127.0.0.1:8081/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","password":"LocalOnlyPass123!","first_name":"Alice","last_name":"Local"}' | jq
```

```bash
TOKEN_JSON="$(curl -fsS -X POST http://127.0.0.1:8081/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","password":"LocalOnlyPass123!"}')"
ACCESS_TOKEN="$(jq -r '.access_token' <<<"$TOKEN_JSON")"
REFRESH_TOKEN="$(jq -r '.refresh_token' <<<"$TOKEN_JSON")"
jq '{token_type, expires_in, refresh_expires_in, scope}' <<<"$TOKEN_JSON"
```

Kiểm tra principal:

```bash
curl -fsS http://127.0.0.1:8081/v1/auth/me \
  -H "Authorization: Bearer $ACCESS_TOKEN" | jq
```

Refresh và logout:

```bash
curl -fsS -X POST http://127.0.0.1:8081/v1/auth/refresh \
  -H 'Content-Type: application/json' \
  -d "$(jq -cn --arg token "$REFRESH_TOKEN" '{refresh_token:$token}')" | jq '{token_type, expires_in, scope}'

curl -i -fsS -X POST http://127.0.0.1:8081/v1/auth/logout \
  -H 'Content-Type: application/json' \
  -d "$(jq -cn --arg token "$REFRESH_TOKEN" '{refresh_token:$token}')"
```

## 3. Forgot password

```bash
curl -fsS -X POST http://127.0.0.1:8081/v1/auth/forgot-password \
  -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com"}' | jq

curl -fsS http://127.0.0.1:8025/api/v1/messages | jq
```

Mở `http://127.0.0.1:8025` để lấy link và hoàn thành reset trong giao diện Keycloak.

## 4. Wallet smoke test có jq

```bash
WALLET_ID="wallet-alice-001"
curl -fsS -X POST http://127.0.0.1:8080/v1/trading/wallets \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' \
  -d "$(jq -cn --arg id "$WALLET_ID" '{wallet_id:$id,currency:"USD"}')" | jq

curl -fsS -X POST "http://127.0.0.1:8080/v1/trading/wallets/$WALLET_ID/deposit" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' \
  -d '{"amount_minor":100000}' | jq

curl -fsS "http://127.0.0.1:8080/v1/trading/wallets/$WALLET_ID" \
  -H "Authorization: Bearer $ACCESS_TOKEN" | jq
```

## 5. Transaction smoke test có jq

Chạy với `ACCESS_TOKEN` đã lấy ở bước login:

```bash
PAYMENT='{"source_wallet_id":"wallet-customer-001","destination_wallet_id":"wallet-merchant-001","amount_minor":1250,"currency":"USD"}'

FIRST="$(curl -fsS -X POST http://127.0.0.1:8080/v1/transactions \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: local-payment-001' \
  -d "$PAYMENT")"
echo "$FIRST" | jq
TX_ID="$(jq -r '.transaction_id' <<<"$FIRST")"

RETRY="$(curl -fsS -X POST http://127.0.0.1:8080/v1/transactions \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: local-payment-001' \
  -d "$PAYMENT")"
test "$(jq -r '.transaction_id' <<<"$RETRY")" = "$TX_ID"

curl -fsS http://127.0.0.1:8080/v1/transactions/"$TX_ID" \
  -H "Authorization: Bearer $ACCESS_TOKEN" | jq
```

## 6. Trading end to end

```bash
python3 -m pytest -q tests/test_trading_domain.py tests/test_auth_service.py
```

```bash
./scripts/e2e-trading.sh | jq
```

## 7. Kiểm tra, log và dừng

```bash
python3 -m pytest -q
docker compose config
git diff --check
docker compose logs --tail=100 auth-service keycloak mailpit transaction-api bootstrap
```

Dừng local:

```bash
docker compose down
```

Xóa volume emulator và dữ liệu local:

```bash
docker compose down -v
```

