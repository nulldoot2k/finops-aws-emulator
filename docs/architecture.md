# Kiến trúc FinTech local MVP

## Mục tiêu và nguyên tắc

Đây là local reference implementation của một fintech backend với identity, transaction persistence, wallet/ledger và trading. Client gọi HTTP API; mọi service chạy bằng Docker Compose trên `127.0.0.1`. Keycloak, Mailpit và AWS Emulator chỉ phục vụ runtime local.

## Một bức tranh toàn cảnh

```text
Client
  ├─ register/login/refresh/logout ─> auth-service ─> Keycloak
  │                                      └─────────> Mailpit (reset email)
  ├─ Bearer JWT ─> transaction-api ─> AWS Emulator ─> DynamoDB tables
  └─ Bearer JWT ─> trading runtime ─> wallet/ledger/order book/portfolio
                                      └────────────> Keycloak JWKS
```

Luồng nghiệp vụ chính: user đăng ký và đăng nhập để nhận JWT; tạo wallet và nạp tiền mô phỏng; operator tạo instrument và cấp position fixture; seller đặt SELL, buyer đặt BUY; matching engine áp dụng price-time priority; settlement cập nhật cash, position, ledger và audit event. Transaction API là luồng persistence riêng, dùng `Idempotency-Key` để retry không tạo record trùng.

| Thành phần | Ý nghĩa |
|---|---|
| `auth-service` | Adapter HTTP cho register, login, refresh, logout, me và forgot password. |
| Keycloak | User store và OIDC issuer, phát hành JWT cho realm `finops`. |
| Mailpit | SMTP inbox local để nhận reset password, không gửi email thật. |
| `transaction-api` | Validate JWT/request và lưu transaction qua DynamoDB API. |
| AWS Emulator | Endpoint AWS API local; project dùng DynamoDB-compatible API. |
| Trading runtime | Wallet, ledger entries, portfolio, order book, matching và settlement. |

## Sơ đồ runtime hiện tại

```mermaid
flowchart LR
    Client[curl / local client]
    Auth[auth-service :8081]
    KC[Keycloak :8180\nrealm finops]
    MP[Mailpit UI :8025\nSMTP :1025]
    Tx[transaction-api :8080\nFastAPI]
    Emu[AWS Emulator :9297]
    T[(finops-transactions)]
    I[(finops-idempotency)]

    Client --> Auth
    Auth --> KC
    KC --> MP
    Client --> Tx
    Tx --> Emu
    Emu --> T
    Emu --> I
```

Auth service gọi Keycloak Admin API để register user, token endpoint để login/refresh/logout và JWKS để kiểm tra token cho `/v1/auth/me`. Transaction API cũng verify cùng JWT trước khi vào transaction/trading router. Realm cấu hình SMTP host `mailpit:1025`; Mailpit nhận reset email và hiển thị tại `http://127.0.0.1:8025`.

Transaction API dùng hai DynamoDB table trong AWS Emulator. `healthz` chỉ kiểm tra process; `readyz` gọi `load()` trên cả hai table. Compose bind các cổng vào `127.0.0.1` và emulator tự sinh credential/CA local.

## Auth và trust boundary

```text
Client
  ├─ POST /v1/auth/register ──> auth-service ──> Keycloak Admin API
  ├─ POST /v1/auth/login ─────> auth-service ──> Keycloak token endpoint
  ├─ POST /v1/auth/forgot-password
  │                              └─> Keycloak execute-actions-email ──> Mailpit
  └─ Authorization: Bearer ... ─> /v1/auth/me
                                  └─ JWT signature + issuer + audience + expiry
```

Realm `finops` có client public `finops-auth-adapter`, resource audience `finops-api`, direct access grants và các role `customer`, `operator`, `admin`. Customer được cấp wallet/order/portfolio ở lớp domain; operator được cấp instrument management; admin được cấp toàn bộ scope. `auth-service` đánh dấu user đăng ký là `emailVerified: true`; vì vậy register local không gửi email xác minh.

`app/auth.py` dùng issuer `http://127.0.0.1:8180/realms/finops`, JWKS nội bộ, audience `finops-api`, `sub`, expiry và RS256. Compose truyền riêng public issuer và internal JWKS URL vì transaction-api dùng chung network namespace với emulator.

## Wallet và ledger domain

`trading_service/models.py` định nghĩa `Wallet`, `LedgerEntry`, `PortfolioPosition` và `AuditEvent`. Router runtime hiện hỗ trợ tạo ví, balance, deposit và withdraw. `WalletService` hỗ trợ:

1. `deposit`: yêu cầu `wallet:write`, số dương, đúng owner; tăng balance và append `DEPOSIT`.
2. `withdraw`: yêu cầu `wallet:write`, kiểm tra insufficient balance; giảm balance và append `WITHDRAW` âm.
3. `balance`: yêu cầu `wallet:read`, chỉ đọc wallet của principal.

Mỗi mutation ghi audit event. Đây là journal domain tối thiểu, chưa phải double-entry ledger: chưa có account chart, debit/credit invariant, transaction boundary bền vững, reconciliation, reversal hoặc idempotency cho wallet mutation. Repository hiện là in-memory; router local đã có endpoint tạo ví.

## Trading và matching engine

`TradingService` hỗ trợ instrument, limit order, cancel và portfolio. Router runtime nằm dưới `/v1/trading`. Khi submit order, code kiểm tra scope, ownership/currency, cash cho BUY và position cho SELL. `_match()` chọn opposite open orders theo price-time priority:

- BUY khớp SELL có giá `<=` limit price; SELL khớp BUY có giá `>=` limit price.
- Giá execution là giá của resting order.
- Hỗ trợ partial fill; order chuyển `OPEN`, `PARTIALLY_FILLED`, `FILLED` hoặc `CANCELLED`.
- `_settle()` trừ cash của buyer, cộng cash seller, cập nhật portfolio hai bên, append `TRADE_BUY`/`TRADE_SELL` và audit `trade.executed`.

Đây là matching engine single-process với `RLock`, không phải matching engine production: order book/ledger không durable, chưa có reservation/escrow, precision/tick-size enforcement đầy đủ, concurrency đa instance, replay, event log hay recovery. Router có các route `/v1/trading/...` và image đã package `trading_service`; instrument management và local position grant vẫn giới hạn cho operator. Grant nhận `target_user_id` vì đây là fixture phát hành giả đặc quyền, không phải ownership input của lệnh giao dịch.

## Transaction persistence

`POST /v1/transactions` validate wallet IDs, amount `1..10_000_000`, currency `^[A-Z]{3}$`, khác wallet và bắt buộc `Idempotency-Key`. Request đầu tiên ghi `POSTED` vào `finops-transactions` và response vào `finops-idempotency`; retry cùng key trả response cũ. Đây là transaction record demo, không tự động trừ/cộng wallet và không phải ledger settlement.

## Khoảng trống có chủ đích của MVP

1. Thay repository in-memory bằng persistence có transaction/conditional writes; thêm idempotency và audit durability.
2. Thêm order reservation/escrow, durable event log, replay, reconciliation và recovery cho matching engine.
3. Thay password grant adapter bằng Authorization Code + PKCE cho client thực; local password grant chỉ phục vụ curl smoke test.
4. Dùng Keycloak production mode, secret rotation, TLS, MFA, rate limits và observability.

