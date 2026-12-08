# Contribution standard

## Commit

Commit message phải dùng Conventional Commits:

```text
<type>(<scope>): <description>
```

Các type được dùng:

```text
feat      thêm capability
fix       sửa lỗi
docs      cập nhật tài liệu
test      cập nhật kiểm thử
refactor  thay đổi cấu trúc không đổi hành vi
build     thay đổi build hoặc dependency
ci        thay đổi pipeline
security  thay đổi kiểm soát bảo mật
```

Description viết ngắn, dùng động từ, không chứa credential, token, private key, PII hoặc dữ liệu production.

Ví dụ:

```text
feat(api): add transaction idempotency
fix(runtime): wait for emulator readiness
docs(project): explain local access flow
```

## Pull Request

Không push trực tiếp vào branch `main` cho thay đổi tính năng hoặc sửa lỗi.

Mỗi thay đổi phải mở Pull Request và nêu rõ:

1. Mục tiêu.
2. Phạm vi file thay đổi.
3. Rủi ro.
4. Kết quả kiểm thử.
5. Ảnh hưởng bảo mật hoặc dữ liệu.

## Merge

Chỉ merge khi:

1. CI thành công.
2. Security check thành công.
3. Test thành công.
4. Có review phù hợp.
5. Không còn comment blocking.
6. Branch được cập nhật với `main` nếu có xung đột.

Merge strategy mặc định là Squash and merge. Không merge khi CI đang pending hoặc thất bại.

## Kiểm tra local

```bash
./scripts/security-check.sh
python3 -m pytest -q
docker compose config
git diff --check
```
