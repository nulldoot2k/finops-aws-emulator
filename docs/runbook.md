# Runbook dự án

## 0. Điều kiện

- Linux/WSL2, Docker Engine + Compose plugin.
- Không cần AWS account hoặc AWS credential thật.
- Dữ liệu dùng trong dự án phải là dữ liệu giả.

## 1. Kiểm tra source

```bash
cd finops-aws-emulator
./scripts/security-check.sh
```

## 2. Build và khởi động

```bash
docker compose up --build
```

Compose khởi động AWS Emulator, tạo hai DynamoDB table qua service `bootstrap`, chạy API,
rồi đưa API qua reverse proxy Nginx. Người dùng truy cập ứng dụng tại
`http://finops.localhost`; API nội bộ vẫn bind tại `127.0.0.1:8080` và emulator bind tại
`127.0.0.1:9297`.
Emulator tự sinh credential local; Compose chia sẻ credential file đó cho app, không dùng key giả.

Nếu chạy native thay vì Compose:

```bash
aws-emulator --telemetry off
# terminal khác
source scripts/emulator-env.sh
./scripts/bootstrap-emulator.sh
AWS_ENDPOINT_URL=https://127.0.0.1:9297 "$PWD/.venv/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8080
```

## 3. Smoke test

```bash
curl -fsS http://finops.localhost/healthz
curl -fsS http://finops.localhost/readyz
```

Nếu môi trường không tự phân giải tên miền `.localhost`, thêm dòng sau vào `/etc/hosts`:

```text
127.0.0.1 finops.localhost
```

Tạo giao dịch giả:

```bash
curl -fsS -X POST http://finops.localhost/v1/transactions \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: project-payment-001' \
  -d '{"source_wallet_id":"wallet-customer-001","destination_wallet_id":"wallet-merchant-001","amount_minor":1250,"currency":"USD"}'
```

Gửi lại đúng request với cùng idempotency key phải trả cùng `transaction_id`, không tạo record mới.
Dùng transaction id trả về để gọi:

```bash
curl -fsS http://finops.localhost/v1/transactions/<transaction-id>
```

## 4. Test và kiểm tra CI

```bash
python3 -m pytest -q
docker compose config
git diff --check
```

CI chạy security check, compile/test Python trên runner với quyền `contents: read`.

## 5. Dừng và reset

```bash
docker compose down -v
```

`-v` xóa state volume của emulator; chỉ dùng trong môi trường phát triển. Không chạy lệnh này trên môi trường
có dữ liệu cần giữ.

