# Báo cáo bài thực hành FinTech AWS Emulator

## Kết quả

Đã tạo project `/home/whoami/personal/fintech-aws-emulator-lab` dựa trên phân tách nghiệp vụ của
`course-k8s/finops-bootstrap`. Project là một vertical slice local cho transaction fintech, gồm
FastAPI, DynamoDB API qua AWS Emulator, bootstrap table, security checks, Docker Compose, test và CI.

## Kiến trúc

```mermaid
flowchart LR
    Client[curl / client]
    API[FastAPI transaction-api<br/>:8080]
    Emulator[AWS Emulator<br/>:9297]
    Idem[(Idempotency table)]
    Tx[(Transactions table)]

    Client --> API
    API --> Emulator
    Emulator --> Idem
    Emulator --> Tx
```

Ứng dụng không gọi AWS thật. Các service đều chạy local; emulator tự sinh credential local và
Compose chia sẻ credential file do emulator tạo cho app/bootstrap.
Emulator telemetry được tắt trong container. App và emulator chạy non-root UID:GID `1000:1000`,
credential volume được mount read-only ở app, và port chỉ publish trên loopback.

## Luồng nghiệp vụ

1. Client gửi transaction với source wallet, destination wallet, amount minor units, currency và `Idempotency-Key`.
2. API validate schema, amount dương, currency 3 chữ in hoa và hai wallet khác nhau.
3. API đọc idempotency table. Nếu key đã tồn tại, trả response cũ.
4. Nếu chưa có, tạo transaction id, ghi trạng thái `POSTED` vào transaction table.
5. API lưu response theo idempotency key và trả transaction id.
6. Client có thể đọc lại transaction bằng transaction id.

Đây là mô phỏng học tập. Chưa có double-entry journal, authorization, KYC, fraud scoring,
settlement, reconciliation, payment provider hoặc ledger reversal production.

## Action step by step

```bash
cd /home/whoami/personal/fintech-aws-emulator-lab
./scripts/security-check.sh
docker compose up --build
```

Trong terminal khác:

```bash
curl -fsS http://127.0.0.1:8080/healthz
curl -fsS http://127.0.0.1:8080/readyz
curl -fsS -X POST http://127.0.0.1:8080/v1/transactions \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: lab-payment-001' \
  -d '{"source_wallet_id":"wallet-customer-001","destination_wallet_id":"wallet-merchant-001","amount_minor":1250,"currency":"USD"}'
```

Sau đó gửi lại lệnh POST cùng key để kiểm chứng idempotency và gọi GET bằng transaction id.
Chi tiết có trong [runbook](runbook.md).

## Phân bổ thư mục

- `app/`: application contract và DynamoDB adapter.
- `tests/`: smoke/contract tests không chứa dữ liệu nhạy cảm.
- `infra/`: image build cho AWS Emulator.
- `scripts/`: bootstrap và kiểm tra credential/YAML/Python.
- `.github/workflows/`: CI tối thiểu quyền đọc source.
- `docs/`: kiến trúc, threat model, runbook và báo cáo.

## Kết quả kiểm tra dự kiến

- `./scripts/security-check.sh`: pass khi không có credential pattern và Python/YAML hợp lệ.
- `python3 -m pytest -q`: pass health contract và bắt buộc idempotency key.
- `docker compose config`: compose hợp lệ.
- Smoke test: `/healthz` 200, `/readyz` 200 sau bootstrap, POST 201, retry cùng key giữ nguyên id.

## Kết quả xác minh trên workspace

- `./scripts/security-check.sh`: PASS.
- `python -m compileall app tests`: PASS.
- `python -m pytest -q`: PASS, 2 tests.
- `git diff --check`: PASS.
- `docker compose down -v --remove-orphans && docker compose up --build -d`: PASS trên clean volume.
- Docker runtime identity: PASS, app/emulator đều `uid=1000 gid=1000`.
- Docker health/readiness: PASS, `/healthz` và `/readyz` trả 200.
- Docker transaction E2E: PASS, POST/GET và retry cùng idempotency key giữ nguyên transaction ID.

Native end-to-end cũng đã chạy trên WSL sau khi cài AWS Emulator package: `/healthz` và `/readyz` trả 200,
POST transaction trả `201/POSTED`, retry cùng idempotency key trả cùng `transaction_id`, và GET đọc lại
đúng record. Docker là tùy chọn; cả native và container path đều đã được kiểm tra.

## Giới hạn và bước nâng cấp

AWS Emulator phù hợp local development/CI, không thay thế AWS infrastructure thật. Không dùng nó
để test IAM, security, HA, performance, billing, EC2/VPC hoặc OpenShift HCP. Bước tiếp theo nếu cần
tiến gần production là thêm OIDC, policy enforcement, Vault/KMS, double-entry ledger, outbox/event
bus, observability, image signing và một AWS sandbox riêng với dữ liệu giả.

