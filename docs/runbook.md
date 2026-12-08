# Runbook bài lab

## 0. Điều kiện

- Linux/WSL2, Docker Engine + Compose plugin.
- Không cần AWS account hoặc AWS credential thật.
- Dữ liệu dùng trong lab phải là dữ liệu giả.

## 1. Kiểm tra source

```bash
cd /home/whoami/personal/fintech-aws-emulator-lab
./scripts/security-check.sh
```

## 2. Build và khởi động

```bash
docker compose up --build
```

Compose khởi động AWS Emulator, tạo hai DynamoDB table qua service `bootstrap`, rồi chạy API.
API bind tại `127.0.0.1:8080`; emulator bind tại `127.0.0.1:9297`.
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
curl -fsS http://127.0.0.1:8080/healthz
curl -fsS http://127.0.0.1:8080/readyz
```

Tạo giao dịch giả:

```bash
curl -fsS -X POST http://127.0.0.1:8080/v1/transactions \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: lab-payment-001' \
  -d '{"source_wallet_id":"wallet-customer-001","destination_wallet_id":"wallet-merchant-001","amount_minor":1250,"currency":"USD"}'
```

Gửi lại đúng request với cùng idempotency key phải trả cùng `transaction_id`, không tạo record mới.
Dùng transaction id trả về để gọi:

```bash
curl -fsS http://127.0.0.1:8080/v1/transactions/<transaction-id>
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

`-v` xóa state volume của emulator; chỉ dùng vì đây là lab. Không chạy lệnh này trên môi trường
có dữ liệu cần giữ.

