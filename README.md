# FinOps AWS Emulator

Dự án mô phỏng một luồng giao dịch fintech an toàn bằng FastAPI, DynamoDB API và AWS Emulator.
Dự án kế thừa ranh giới nghiệp vụ từ `finops-bootstrap`:
Edge → Wallet → Ledger; dữ liệu chỉ là dữ liệu giả.

## Mục tiêu

- Chạy một transaction API local, không cần AWS account; emulator tự sinh credential local.
- Lưu transaction và idempotency record qua DynamoDB API.
- Tách application, infrastructure, security checks và tài liệu vận hành.
- Có điểm kiểm soát DevSecOps trước khi chạy dự án.

## Phạm vi an toàn

Đây là sandbox development/testing. Không dùng số thẻ, token, PII, private key,
tiền thật hoặc credential AWS thật. AWS Emulator không thay thế IAM/security,
networking, HA hay hạ tầng EC2 cần cho OpenShift HCP.

## Cấu trúc

```text
app/                    FastAPI transaction service
tests/                  Unit/API tests
infra/aws-emulator/     Container image cho AWS Emulator
scripts/                Bootstrap và security checks
docs/                   Architecture, runbook và project report
.github/workflows/      CI local-safe
docker-compose.yml      App + AWS Emulator
```

## Quick start

```bash
./scripts/security-check.sh
docker compose build
docker compose up
```

API nội bộ chạy tại `127.0.0.1:8080` và được truy cập qua reverse proxy tại
`http://finops.localhost`. Trên Linux và WSL2, tên miền `.localhost` trỏ về
loopback theo mặc định. Xem [docs/runbook.md](docs/runbook.md) để bootstrap table,
gọi API và reset môi trường phát triển.

## Tài liệu

- [Kiến trúc](docs/architecture.md)
- [AWS Emulator capabilities](docs/aws-emulator-capabilities.md)
- [Runbook từng bước](docs/runbook.md)
- [Báo cáo dự án](docs/PROJECT-REPORT.md)
- [Contribution standard](CONTRIBUTING.md)

