# FinOps local fintech MVP

Local reference implementation cho các ranh giới chính của một nền tảng fintech: identity, wallet/ledger, trading và transaction persistence. Toàn bộ dữ liệu trong repo là dữ liệu giả; không dùng tiền thật, PII, số thẻ, credential AWS thật hoặc private key.

## Trạng thái MVP

| Capability | Hiện trạng trong code | Ghi chú |
|---|---|---|
| Auth register/login/refresh/logout/me | Có trong `auth_service/` qua Keycloak | Login dùng password grant cho local; realm được import từ `infra/keycloak/finops-realm.json`. |
| Forgot password | Có | Keycloak gửi one-time reset link qua Mailpit; API reset trực tiếp trả `501` có chủ đích. |
| Transaction API | Có | FastAPI + DynamoDB API qua AWS Emulator; yêu cầu `Idempotency-Key`. |
| Wallet và ledger | Có runtime local | Có tạo ví, nạp, rút, kiểm tra ownership, ledger entries và audit; repository hiện in-memory. |
| Matching engine | Có domain và router local | Limit order, price-time matching, partial fill và settlement; instrument/order flow cần operator seed để demo đầy đủ. |
| JWT bảo vệ transaction/trading runtime | Có | `app/auth.py` verify chữ ký RS256, issuer, audience, expiry và JWKS từ Keycloak. |

Chi tiết kiến trúc, flow và các khoảng trống được ghi trong [docs/architecture.md](docs/architecture.md). Hướng dẫn thao tác và smoke test nằm ở [docs/runbook.md](docs/runbook.md).

## Quick start local

```bash
cd /home/whoami/personal/fintech-aws-emulator-lab
./scripts/security-check.sh
docker compose up --build -d
```

Các cổng bind trên loopback:

- Auth service: `http://127.0.0.1:8081`
- Keycloak: `http://127.0.0.1:8180`
- Mailpit UI/API: `http://127.0.0.1:8025`
- Mailpit SMTP: `127.0.0.1:1025`
- AWS Emulator/transaction-api: `https://127.0.0.1:9297` và `http://127.0.0.1:8080`

Auth, transaction, wallet và forgot-password smoke test đầy đủ dùng `curl` + `jq` nằm trong [docs/runbook.md](docs/runbook.md). Trading matching được kiểm chứng bằng unit test và API router; đây là sàn mô phỏng local, không kết nối broker hay tiền thật.

## Cấu trúc

```text
auth_service/          Adapter auth FastAPI → Keycloak
app/                   Transaction API và DynamoDB bootstrap
trading_service/       Wallet, ledger, order book, matching, settlement
infra/keycloak/        Realm local và client OIDC
infra/aws-emulator/    Image AWS Emulator
tests/                 Contract và domain tests
scripts/               Bootstrap/security checks
docs/                  Kiến trúc, runbook và giới hạn MVP
docker-compose.yml     Local services
```

## Tài liệu

- [Kiến trúc và trạng thái capability](docs/architecture.md)
- [Runbook từng bước và smoke test](docs/runbook.md)
- [HTML presentation trình diễn tổng quan](docs/presentation.html)
- [AWS Emulator capabilities](docs/aws-emulator-capabilities.md)
- [Contribution standard](CONTRIBUTING.md)

## Kiểm tra nhanh

```bash
python3 -m pytest -q
docker compose config
git diff --check
```

Không commit thay đổi local khi chưa review; đây là workspace development.

