---
marp: true
theme: default
paginate: false
---

# FinOps local fintech MVP

### Từ đăng nhập đến giao dịch chứng khoán mô phỏng

```text
Client
  │  register / login → JWT
  ▼
auth-service :8081 ──> Keycloak :8180 ──> Mailpit :8025
  │  Bearer JWT
  ├──────────────> transaction-api :8080 ──> AWS Emulator :9297
  │                                             └─ DynamoDB
  └──────────────> Trading runtime
                    wallet → deposit → order book → matching → settlement
```

| Runbook action | Kết quả cần thấy |
|---|---|
| `docker compose up --build -d` | Các service `Up`, API `ready` |
| Register + login | Nhận `access_token` và `refresh_token` |
| Tạo wallet + deposit | Balance được cập nhật |
| Gửi transaction + `Idempotency-Key` | Retry cùng key không tạo record trùng |
| `./scripts/e2e-trading.sh \| jq` | BUY `FILLED`, trade `4`, buyer position `4`, seller position `6` |

### Demo command

```bash
docker compose up --build -d
./scripts/e2e-trading.sh | jq
```

**Thông điệp chính:** Keycloak xác thực, AWS Emulator lưu transaction local, trading runtime khớp lệnh và settlement; toàn bộ chạy trên `127.0.0.1`, không dùng tài khoản AWS hay tiền thật.
