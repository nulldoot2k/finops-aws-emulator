# AWS Emulator trong dự án

## AWS Emulator là gì

AWS Emulator là một endpoint API AWS chạy local. SDK hoặc AWS CLI trỏ vào endpoint này để tạo và gọi tài nguyên giả mà không gửi request tới AWS thật.

AWS Emulator không phải AWS account, không có giao diện quản trị đồ họa và không tự cấp domain public.

## Capability tổng quát

Release của AWS Emulator có nhiều service API AWS được mount vào router. Các nhóm có thể dùng cho các bước mở rộng gồm:

| Nhóm | Ví dụ service | Trạng thái trong dự án |
|---|---|---|
| Database | DynamoDB | Đang dùng |
| Object storage | S3 | Chưa tích hợp |
| Messaging | SQS, SNS, EventBridge | Chưa tích hợp |
| Compute | Lambda, ECS | Chưa tích hợp |
| Container registry | ECR | Chưa tích hợp |
| API integration | API Gateway | Chưa tích hợp |
| Identity API | IAM, STS | Chưa dùng để đánh giá security thật |
| Observability | CloudWatch Logs | Chưa tích hợp |
| Cost API | Cost Explorer | Chưa tích hợp |

Danh sách service và mức tương thích phụ thuộc release. Việc một service có trong router không có nghĩa mọi API đã hoàn chỉnh. Một số operation có thể trả `501 NotImplemented`.

## Capability đang được chứng minh

Project hiện sử dụng DynamoDB API qua AWS SDK để:

1. Tạo bảng `finops-transactions`.
2. Tạo bảng `finops-idempotency`.
3. Ghi transaction.
4. Đọc transaction.
5. Lưu và kiểm tra idempotency key.
6. Chạy lại cùng request mà không tạo giao dịch trùng.

Endpoint nội bộ của emulator:

```text
https://127.0.0.1:9297
```

Endpoint kiểm tra trạng thái:

```text
https://127.0.0.1:9297/__admin/health
```

Ứng dụng dùng CA và credential giả do emulator tự sinh. Không dùng credential AWS thật.

## Flow triển khai hiện tại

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
Reverse proxy nhận request theo domain local
  ↓
API ghi và đọc dữ liệu từ DynamoDB Emulator
```

## Giới hạn

State của emulator phục vụ development và test local. Emulator không chứng minh được IAM boundary, HA, performance, billing, networking AWS, backup, disaster recovery hoặc production readiness.

Không dùng dữ liệu thật, credential thật, private key, số thẻ hoặc PII trong project.
