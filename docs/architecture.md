# Kiến trúc dự án

## Bối cảnh

Dự án chuyển phần nghiệp vụ tối thiểu từ `finops-bootstrap` thành một vertical slice:
API transaction ở edge, persistence giả lập bằng DynamoDB API và AWS Emulator chạy local.
Không có payment gateway, identity provider hay tiền thật.

## Component

```mermaid
flowchart LR
    Client[Client / curl]
    API[Transaction API<br/>FastAPI :8080<br/>UID:GID 1000:1000]
    Emulator[AWS Emulator<br/>localhost:9297<br/>TLS local]
    Tx[(finops-transactions)]
    Idem[(finops-idempotency)]

    Client --> API
    API -->|boto3 + endpoint override| Emulator
    Emulator --> Tx
    Emulator --> Idem
```

- `transaction-api`: nhận request, validate amount/currency, chống trùng bằng `Idempotency-Key`, ghi transaction POSTED.
- `finops-transactions`: transaction record; `amount_minor` là integer, tránh floating point.
- `finops-idempotency`: lưu response theo idempotency key để retry không tạo giao dịch mới.
- `bootstrap`: tạo hai bảng khi compose khởi động; không chứa credential thật.
- `security-check.sh`: quét pattern credential, compile Python và parse compose YAML.

## Ranh giới nghiệp vụ

```mermaid
flowchart TD
    UI[Customer / Merchant UI<br/>ngoài phạm vi]
    Edge[Edge / API facade<br/>transaction-api]
    Wallet[Wallet orchestration<br/>wallet IDs giả]
    Ledger[Ledger authority<br/>POSTED demo record]
    Idem[Idempotency control<br/>DynamoDB table riêng]

    UI --> Edge
    Edge --> Wallet
    Edge --> Ledger
    Edge --> Idem
```

Trong source workspace, Ledger mới là balance authority và reversal phải là journal mới.
Dự án này chỉ dựng một lát cắt transaction để minh họa API/IaC/CI; không tuyên bố đã triển khai ledger
double-entry production.

## Threat model và kiểm soát

| Rủi ro | Kiểm soát trong dự án | Khoảng trống cố ý |
|---|---|---|
| Lộ credential | Emulator tự sinh credential local, secret scan, không commit `.env` | Chưa có Vault/KMS thật |
| Retry tạo giao dịch trùng | `Idempotency-Key` + bảng riêng | Chưa mô phỏng distributed lock đầy đủ |
| Sai số tiền | integer minor units + giới hạn amount | Chưa có currency/FX policy |
| Expose emulator | bind port vào `127.0.0.1`, telemetry off | Chưa test network policy thật |
| Container privilege | app/emulator chạy UID:GID `1000:1000` | Chưa có image signing/admission |
| Health giả | `/healthz` và `/readyz` riêng | Chưa có metrics/tracing |

AWS Emulator không phù hợp để kiểm tra IAM policy, security boundary, HA hoặc hạ tầng EC2.
Vì vậy không dùng dự án này để kết luận app fintech đã production-ready hay có thể triển khai HCP.

## Truy cập ứng dụng

Người dùng truy cập `http://finops.localhost`. Nginx nhận request tại cổng 80,
chuyển tiếp tới transaction API nội bộ tại `127.0.0.1:8080`, và truyền các header
`Host`, `X-Real-IP`, `X-Forwarded-For` cùng `X-Forwarded-Proto`.

Tên miền `finops.localhost` chỉ có hiệu lực trên máy chạy Compose. Đây là domain
local cho phát triển, không phải public DNS hay endpoint internet.

