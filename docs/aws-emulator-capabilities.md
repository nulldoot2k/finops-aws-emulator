# AWS Emulator capabilities

AWS Emulator là dependency chạy local, cung cấp endpoint tương thích AWS API để project kiểm thử persistence mà không kết nối AWS account hoặc phát sinh chi phí cloud. Nó không phải AWS account, không cung cấp domain public và không thay thế security boundary của AWS thật.

## Phạm vi project sử dụng

| Capability | Trạng thái | Thành phần sử dụng |
|---|---|---|
| DynamoDB API | Đang dùng | Transaction API và bootstrap |
| Tạo bảng local | Đang dùng | `finops-transactions`, `finops-idempotency` |
| Ghi và đọc transaction | Đang dùng | Transaction API |
| Idempotency key | Đang dùng | Transaction API |
| S3, SQS, SNS, EventBridge | Chưa tích hợp | Không thuộc runtime hiện tại |
| Lambda, ECS, ECR, API Gateway | Chưa tích hợp | Không thuộc runtime hiện tại |
| IAM, STS, CloudWatch, Cost Explorer | Không dùng để đánh giá production security | Keycloak đảm nhiệm identity local |

Các service khác có thể tồn tại trong release của emulator, nhưng project chỉ cam kết hành vi đã được kiểm thử trong source và test suite hiện tại.

## Endpoint và dữ liệu local

Endpoint TLS của emulator:

```text
https://127.0.0.1:9297
```

Endpoint kiểm tra trạng thái:

```text
https://127.0.0.1:9297/__admin/health
```

Ứng dụng dùng CA và credential giả do emulator tự sinh. Không dùng credential AWS thật.

Bootstrap runtime:

```text
Docker Compose
  ↓
AWS Emulator khởi động
  ↓
Credential và CA local được sinh
  ↓
Bootstrap tạo DynamoDB tables
  ↓
Transaction API khởi động
  ↓
127.0.0.1:8080 nhận request local
  ↓
API ghi và đọc dữ liệu từ DynamoDB Emulator
```

## Giới hạn và không cam kết

State của emulator phục vụ local development và automated test. Kết quả chạy với emulator không chứng minh được IAM boundary, HA, performance, billing, networking AWS, backup, disaster recovery, durability hoặc production readiness.

Không sử dụng emulator để xử lý dữ liệu thật, credential thật, private key, số thẻ hoặc PII. Khi triển khai cloud, cần thay adapter bằng dịch vụ AWS thật và thực hiện lại kiểm thử security, reliability, performance và disaster recovery.
