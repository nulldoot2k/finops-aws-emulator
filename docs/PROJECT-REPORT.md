# Báo cáo bài thực hành FinTech AWS Emulator

## Kết quả

Project là một vertical slice local cho fintech MVP, gồm auth adapter FastAPI + Keycloak,
Mailpit cho password-reset email, transaction API, DynamoDB API qua AWS Emulator, wallet/
ledger và trading domain, bootstrap table, security checks, Docker Compose, test và CI. Đây là
sàn mô phỏng local, chưa phải production implementation.

## Kiến trúc

```mermaid
flowchart LR
Client[curl / client]
    Auth[auth-service :8081]
    KC[Keycloak :8180]
    MP[Mailpit :8025]
    API[FastAPI transaction-api<br/>:8080]
    Emulator[AWS Emulator<br/>:9297]
    Idem[(Idempotency table)]
    Tx[(Transactions table)]

    Client --> Auth
    Auth --> KC
    KC --> MP
    Client --> API
    API --> Emulator
    Emulator --> Idem
    Emulator --> Tx
```

Auth-service gọi Keycloak realm `finops`; register/login/refresh/logout/me đã có qua adapter.
Forgot-password yêu cầu Keycloak gửi one-time reset link qua SMTP tới Mailpit; endpoint reset
trực tiếp của adapter hiện trả `501` có chủ đích. Transaction API không gọi AWS thật. Emulator
tự sinh credential local và Compose chia sẻ credential file do emulator tạo cho app/bootstrap.
Emulator telemetry được tắt trong container. App và emulator chạy non-root UID:GID `1000:1000`,
credential volume được mount read-only ở app, và port chỉ publish trên loopback.

## Luồng nghiệp vụ

1. Client gửi transaction với source wallet, destination wallet, amount minor units, currency và `Idempotency-Key`.
2. API validate schema, amount dương, currency 3 chữ in hoa và hai wallet khác nhau.
3. API đọc idempotency table. Nếu key đã tồn tại, trả response cũ.
4. Nếu chưa có, tạo transaction id, ghi trạng thái `POSTED` vào transaction table.
5. API lưu response theo idempotency key và trả transaction id.
6. Client có thể đọc lại transaction bằng transaction id.

Wallet/ledger và matching engine chạy qua router local, repository hiện in-memory. Chưa có
double-entry journal, KYC, fraud scoring, settlement production, reconciliation, payment
provider hoặc ledger reversal production.

## Action step by step

```bash
cd /home/whoami/personal/fintech-aws-emulator-lab
./scripts/security-check.sh
docker compose up --build -d
```

Trong terminal khác:

```bash
curl -fsS http://127.0.0.1:8080/healthz | jq
curl -fsS http://127.0.0.1:8080/readyz | jq
curl -fsS -X POST http://127.0.0.1:8080/v1/transactions \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: project-payment-001' \
  -d '{"source_wallet_id":"wallet-customer-001","destination_wallet_id":"wallet-merchant-001","amount_minor":1250,"currency":"USD"}' | jq
```

Sau đó gửi lại lệnh POST cùng key để kiểm chứng idempotency và gọi GET bằng transaction id.
Chi tiết có trong [runbook](runbook.md).

## Phân bổ thư mục

- `auth_service/`: auth adapter tới Keycloak và Mailpit flow.
- `app/`: transaction application contract và DynamoDB adapter.
- `trading_service/`: wallet, ledger, order matching, settlement và audit domain.
- `infra/keycloak/`: realm local, client và SMTP configuration.
- `tests/`: smoke/contract tests không chứa dữ liệu nhạy cảm.
- `infra/`: image build cho AWS Emulator.
- `scripts/`: bootstrap và kiểm tra credential/YAML/Python.
- `.github/workflows/`: CI tối thiểu quyền đọc source.
- `docs/`: kiến trúc, threat model, runbook và báo cáo.

## Kết quả kiểm tra dự kiến

- `./scripts/security-check.sh`: pass khi không có credential pattern và Python/YAML hợp lệ.
- `python3 -m pytest -q`: pass health contract và bắt buộc idempotency key.
- `docker compose config`: compose hợp lệ.
- Auth smoke test: register/login/me và forgot-password neutral response; reset link kiểm tra trong Mailpit.
- Transaction smoke test: `/healthz` 200, `/readyz` 200 sau bootstrap,
  POST 201, retry cùng key giữ nguyên id.

## Kết quả xác minh trên workspace

Các kết quả dưới đây là kết quả lịch sử của workspace, không thay thế việc chạy lại kiểm tra sau
thay đổi. Xem [runbook](runbook.md) để phân biệt auth runtime, transaction persistence và domain tests.

- `./scripts/security-check.sh`: PASS.
- `python -m compileall app tests`: PASS.
- `PYTHONPATH=. .venv/bin/pytest -q`: PASS, 11 tests.
- `git diff --check`: PASS.
- `docker compose down -v --remove-orphans && docker compose up --build -d`: PASS trên clean volume.
- Docker runtime identity: PASS, app/emulator đều `uid=1000 gid=1000`.
- Docker health/readiness: PASS, `/healthz` và `/readyz` trả 200.
- Docker transaction E2E: PASS, POST/GET và retry cùng idempotency key giữ nguyên transaction ID.
- Docker trading E2E: PASS, hai user thật qua Keycloak tạo instrument, grant fixture, SELL/BUY; BUY `FILLED`, quantity `4`, buyer balance `99960`, buyer position `4`, seller position `6`.

Native end-to-end cũng đã chạy trên WSL sau khi cài AWS Emulator package: `/healthz` và `/readyz` trả 200,
POST transaction trả `201/POSTED`, retry cùng idempotency key trả cùng `transaction_id`, và GET đọc lại
đúng record. Docker là tùy chọn; cả native và container path đều đã được kiểm tra.

## Giới hạn và bước nâng cấp

AWS Emulator, Keycloak dev mode và Mailpit phù hợp local development/CI, không thay thế AWS
infrastructure hoặc IdP production. Không dùng chúng để kết luận IAM, security, HA, performance,
billing, EC2/VPC, email deliverability hoặc OpenShift HCP. Bước tiếp theo là hoàn tất packaging và
thay in-memory repositories bằng persistence bền vững, thêm OIDC Authorization Code + PKCE cho
client thật, Vault/KMS, double-entry ledger, outbox/event bus, observability, image signing và
AWS sandbox riêng với dữ liệu giả.

