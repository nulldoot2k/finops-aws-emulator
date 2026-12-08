# Runbook local MVP

Runbook này dùng Linux/WSL2, Docker Engine + Compose plugin, `curl` và `jq`. Chỉ dùng dữ liệu giả.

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
curl -kfsS https://127.0.0.1:9297/__admin/health | jq
curl -fsS http://127.0.0.1:8080/healthz | jq
curl -fsS http://127.0.0.1:8080/readyz | jq
```

`readyz` của transaction-api chỉ pass sau khi bootstrap tạo `finops-transactions` và `finops-idempotency`. Keycloak dev mode và auth adapter cũng phải healthy trước khi chạy các lệnh có Bearer token.

## 2. Register và login qua Keycloak adapter

Register gọi Admin API phía sau auth-service. Password tối thiểu 12 ký tự.

```bash
curl -fsS -X POST http://127.0.0.1:8081/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","password":"LocalOnlyPass123!","first_name":"Alice","last_name":"Local"}' | jq
```

Register hiện đặt `emailVerified=true`, nên không có email xác minh. Login dùng password grant local; lưu access/refresh token vào biến shell tạm thời, không commit hoặc ghi vào log.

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

## 3. Forgot password và Mailpit

Endpoint luôn trả thông điệp trung lập để không làm lộ account tồn tại. Với email đã đăng ký, Keycloak tạo one-time `UPDATE_PASSWORD` link và gửi qua SMTP local tới Mailpit.

```bash
curl -fsS -X POST http://127.0.0.1:8081/v1/auth/forgot-password \
  -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com"}' | jq

curl -fsS http://127.0.0.1:8025/api/v1/messages | jq
```

Mở `http://127.0.0.1:8025` để lấy link và hoàn thành reset trong giao diện Keycloak. `POST /v1/auth/reset-password` hiện trả `501` có chủ đích; adapter chưa nhận/đổi one-time token trực tiếp.

## 4. Wallet smoke test có jq

Sau khi login, tạo ví và nạp tiền. `amount_minor=100000` tương đương 1,000.00 USD.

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

API không nhận `user_id` từ request; owner lấy từ `sub` trong token đã verify.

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

## 6. Trading domain và matching

Wallet deposit/withdraw và price-time matching được kiểm chứng bằng unit tests:

```bash
python3 -m pytest -q tests/test_trading_domain.py tests/test_auth_service.py
```

Test matching chứng minh BUY 4 ACME ở limit 11 khớp resting SELL ở 10, settlement cash/position, ledger entries và audit event. Endpoint tạo instrument yêu cầu scope `instrument:write`; dùng operator token trong môi trường demo.

Để chạy E2E qua Docker với hai tài khoản thật trong Keycloak, dùng script local sau:

```bash
./scripts/e2e-trading.sh | jq
```

Script tạo hai user tạm thời, gán `operator` cho seller bằng admin API local, tạo instrument, cấp 10 cổ phiếu mô phỏng, đặt SELL 10.00 và BUY 4.00 ở limit 11.00. Kết quả mong đợi là BUY `FILLED`, trade quantity `4`, buyer balance `99960`, buyer position `4` và seller position `6`. Endpoint `portfolios/{symbol}/grant` chỉ là fixture operator cho local; không dùng cho production issuance/custody.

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

Xóa volume emulator và dữ liệu local chỉ khi chấp nhận mất state:

```bash
docker compose down -v
```

## 8. Giới hạn local và yêu cầu production

Local dùng admin/password mặc định, HTTP nội bộ, Mailpit, in-memory wallet/trading repositories, AWS Emulator và state không bền vững. Không có HA, backup/restore, IAM boundary, KMS/Vault, fraud/KYC, reconciliation, rate limiting, distributed locking, metrics/tracing hoặc disaster recovery.

Trước production cần ít nhất: IdP OIDC chuẩn với secret rotation/MFA; TLS và network policy; persistent double-entry ledger với atomic transaction/conditional writes; durable order/event log và matching failover; idempotency/replay/reconciliation; managed secrets/KMS; audit retention; observability/alerting; load/security/chaos testing; backup/restore và runbook vận hành. AWS Emulator không cung cấp bằng chứng cho các yêu cầu đó.

