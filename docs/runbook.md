# Runbook dự án

## Mục tiêu

Phần này mô phỏng một khoản thanh toán từ ví khách hàng sang ví cửa hàng.

```text
wallet-customer-001  →  wallet-merchant-001
```

Giá trị `amount_minor: 1250` là 1250 đơn vị nhỏ nhất. Với USD, có thể hiểu là 12.50 USD.
API chỉ lưu số nguyên, chưa thực hiện quy đổi tiền tệ.

## 0. Điều kiện

- Linux/WSL2, Docker Engine + Compose plugin.
- `curl` và `jq` để kiểm tra JSON từ API.
- Không cần AWS account hoặc AWS credential thật.
- Dữ liệu dùng trong dự án phải là dữ liệu giả.

## 1. Kiểm tra source

```bash
cd /home/whoami/personal/fintech-aws-emulator-lab
./scripts/security-check.sh
```

Nếu đã clone repository sang thư mục khác, thay dòng `cd` bằng đường dẫn thư mục clone của anh.

## 2. Build và khởi động

```bash
docker compose up --build -d
```

Compose khởi động AWS Emulator, tạo hai DynamoDB table qua service `bootstrap`, rồi chạy API
trực tiếp tại `http://127.0.0.1:8080`. Emulator bind tại `127.0.0.1:9297`.
Emulator tự sinh credential local; Compose chia sẻ credential file đó cho app, không dùng key giả.

Database nằm bên trong service `aws-emulator`, không có service database riêng. Service `bootstrap` tạo hai bảng `finops-transactions` và `finops-idempotency`; transaction API dùng hai bảng này để lưu giao dịch và chống tạo trùng.

Luồng đọc ghi là:

```text
curl
  ↓
transaction-api
  ↓ boto3 DynamoDB API
aws-emulator
  ├── finops-transactions
  └── finops-idempotency
```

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
curl -fsS http://127.0.0.1:8080/healthz | jq
curl -fsS http://127.0.0.1:8080/readyz | jq
```

`healthz` chỉ kiểm tra process API còn sống. `readyz` kiểm tra API đã kết nối được với hai bảng DynamoDB Emulator.
Chỉ chuyển sang bước tạo giao dịch khi cả hai lệnh trả JSON thành công.

## 4. Tạo giao dịch

Request dưới đây có ý nghĩa là ví khách hàng thanh toán cho ví cửa hàng:

| Trường | Ý nghĩa |
|---|---|
| `source_wallet_id` | Ví nguồn bị trừ tiền |
| `destination_wallet_id` | Ví đích nhận tiền |
| `amount_minor` | Số tiền ở đơn vị nhỏ nhất |
| `currency` | Loại tiền, phải là ba chữ in hoa |

`Idempotency-Key` là mã duy nhất của yêu cầu thanh toán. Nếu client bị timeout và gửi lại cùng mã, hệ thống trả lại giao dịch cũ thay vì tạo giao dịch thứ hai.

Chạy lệnh:

```bash
curl -fsS -X POST http://127.0.0.1:8080/v1/transactions \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: project-payment-001' \
  -d '{"source_wallet_id":"wallet-customer-001","destination_wallet_id":"wallet-merchant-001","amount_minor":1250,"currency":"USD"}' | jq
```

Kết quả mẫu:

```json
{
  "transaction_id": "213719d0-3725-46d9-8209-4d191e09fcda",
  "status": "POSTED",
  "source_wallet_id": "wallet-customer-001",
  "destination_wallet_id": "wallet-merchant-001",
  "amount_minor": 1250,
  "currency": "USD"
}
```

Giải thích kết quả:

| Trường | Ý nghĩa |
|---|---|
| `transaction_id` | Mã giao dịch do hệ thống tạo, dùng để đọc lại giao dịch |
| `status` | `POSTED` nghĩa là giao dịch đã được ghi nhận |
| `source_wallet_id` | Ví nguồn của giao dịch |
| `destination_wallet_id` | Ví đích của giao dịch |
| `amount_minor` | Số tiền đã ghi nhận |
| `currency` | Loại tiền đã ghi nhận |

## 5. Kiểm tra idempotency

Gửi lại nguyên request với cùng `Idempotency-Key`:

```bash
curl -fsS -X POST http://127.0.0.1:8080/v1/transactions \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: project-payment-001' \
  -d '{"source_wallet_id":"wallet-customer-001","destination_wallet_id":"wallet-merchant-001","amount_minor":1250,"currency":"USD"}' | jq
```

Kết quả phải có cùng `transaction_id` như lần đầu. Đây là bằng chứng hệ thống không tạo giao dịch trùng.

## 6. Đọc lại giao dịch

Lấy giá trị `transaction_id` từ kết quả POST, rồi thay vào lệnh dưới đây:

```bash
curl -fsS http://127.0.0.1:8080/v1/transactions/213719d0-3725-46d9-8209-4d191e09fcda | jq
```

Kết quả GET phải khớp với kết quả POST ở các trường `transaction_id`, `status`, hai wallet, `amount_minor` và `currency`.

## 7. Test và kiểm tra CI

```bash
python3 -m pytest -q
docker compose config
git diff --check
```

CI chạy security check, compile/test Python trên runner với quyền `contents: read`.

## 8. Xem dữ liệu trong database giả lập

Liệt kê bảng:

```bash
docker compose exec -T transaction-api python - <<'PY'
import boto3
import os

db = boto3.resource(
    "dynamodb",
    endpoint_url=os.environ["AWS_ENDPOINT_URL"],
    region_name=os.environ["AWS_REGION"],
)

print([table.name for table in db.tables.all()])
PY
```

Đọc các giao dịch đã ghi:

```bash
docker compose exec -T transaction-api python - <<'PY'
import boto3
import json
import os

db = boto3.resource(
    "dynamodb",
    endpoint_url=os.environ["AWS_ENDPOINT_URL"],
    region_name=os.environ["AWS_REGION"],
)

items = db.Table("finops-transactions").scan()["Items"]
print(json.dumps(items, default=str, indent=2))
PY
```

Các lệnh trên dùng credential giả và CA đã được mount vào container API. Không dùng AWS account thật.

AWS Emulator hiện giữ dữ liệu bảng trong bộ nhớ process. Volume `aws-emulator-state` lưu CA, credential và cấu hình emulator, không phải file database giao dịch. Vì vậy khởi động lại hoặc tạo lại container `aws-emulator` sẽ làm mất dữ liệu giao dịch. Đây là database phục vụ development và test, chưa phải persistence production.

## 9. Dừng và reset

```bash
docker compose down -v
```

`-v` xóa state volume của emulator; chỉ dùng trong môi trường phát triển. Không chạy lệnh này trên môi trường
có dữ liệu cần giữ.

