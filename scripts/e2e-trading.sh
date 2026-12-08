#!/usr/bin/env bash
set -euo pipefail

# Local-only E2E. It uses the documented development admin credentials and
# creates disposable users in the imported Keycloak realm.

AUTH_URL="${AUTH_URL:-http://127.0.0.1:8081}"
API_URL="${API_URL:-http://127.0.0.1:8080}"
KC_URL="${KC_URL:-http://127.0.0.1:8180}"
SUFFIX="${E2E_SUFFIX:-$(date +%s)}"
PASSWORD="${E2E_PASSWORD:-CorrectHorseBattery12!}"
SELLER_EMAIL="e2e-seller-${SUFFIX}@example.com"
BUYER_EMAIL="e2e-buyer-${SUFFIX}@example.com"
SELLER_WALLET="wallet-seller-${SUFFIX}"
BUYER_WALLET="wallet-buyer-${SUFFIX}"
SYMBOL="E2E${SUFFIX: -8}"

register() {
  curl -fsS -X POST "$AUTH_URL/v1/auth/register" \
    -H 'Content-Type: application/json' \
    -d "$(jq -cn --arg email "$1" --arg password "$PASSWORD" \
      '{email:$email,password:$password,first_name:"E2E",last_name:"Trader"}')"
}

login() {
  curl -fsS -X POST "$AUTH_URL/v1/auth/login" \
    -H 'Content-Type: application/json' \
    -d "$(jq -cn --arg email "$1" --arg password "$PASSWORD" \
      '{email:$email,password:$password}')" | jq -r '.access_token'
}

SELLER="$(register "$SELLER_EMAIL")"
BUYER="$(register "$BUYER_EMAIL")"
SELLER_ID="$(jq -r '.user_id' <<<"$SELLER")"
BUYER_ID="$(jq -r '.user_id' <<<"$BUYER")"

ADMIN_TOKEN="$(curl -fsS -X POST "$KC_URL/realms/master/protocol/openid-connect/token" \
  -d 'client_id=admin-cli' -d 'username=admin' -d 'password=admin' \
  -d 'grant_type=password' | jq -r '.access_token')"
OPERATOR_ROLE="$(curl -fsS "$KC_URL/admin/realms/finops/roles/operator" \
  -H "Authorization: Bearer $ADMIN_TOKEN")"
curl -fsS -X POST \
  "$KC_URL/admin/realms/finops/users/$SELLER_ID/role-mappings/realm" \
  -H "Authorization: Bearer $ADMIN_TOKEN" -H 'Content-Type: application/json' \
  -d "[$OPERATOR_ROLE]" >/dev/null

SELLER_TOKEN="$(login "$SELLER_EMAIL")"
BUYER_TOKEN="$(login "$BUYER_EMAIL")"

curl -fsS -X POST "$API_URL/v1/trading/wallets" \
  -H "Authorization: Bearer $SELLER_TOKEN" -H 'Content-Type: application/json' \
  -d "$(jq -cn --arg id "$SELLER_WALLET" '{wallet_id:$id,currency:"USD"}')" >/dev/null
curl -fsS -X POST "$API_URL/v1/trading/wallets" \
  -H "Authorization: Bearer $BUYER_TOKEN" -H 'Content-Type: application/json' \
  -d "$(jq -cn --arg id "$BUYER_WALLET" '{wallet_id:$id,currency:"USD"}')" >/dev/null
curl -fsS -X POST "$API_URL/v1/trading/wallets/$BUYER_WALLET/deposit" \
  -H "Authorization: Bearer $BUYER_TOKEN" -H 'Content-Type: application/json' \
  -d '{"amount_minor":100000}' >/dev/null

curl -fsS -X POST "$API_URL/v1/trading/instruments" \
  -H "Authorization: Bearer $SELLER_TOKEN" -H 'Content-Type: application/json' \
  -d "$(jq -cn --arg symbol "$SYMBOL" \
    '{symbol:$symbol,name:"E2E Demo Corporation",currency:"USD"}')" >/dev/null
curl -fsS -X POST "$API_URL/v1/trading/portfolios/$SYMBOL/grant" \
  -H "Authorization: Bearer $SELLER_TOKEN" -H 'Content-Type: application/json' \
  -d "$(jq -cn --arg user "$SELLER_ID" \
    '{target_user_id:$user,quantity:10,average_price:"9.00"}')" >/dev/null
curl -fsS -X POST "$API_URL/v1/trading/orders" \
  -H "Authorization: Bearer $SELLER_TOKEN" -H 'Content-Type: application/json' \
  -d "$(jq -cn --arg wallet "$SELLER_WALLET" --arg symbol "$SYMBOL" \
    '{wallet_id:$wallet,symbol:$symbol,side:"SELL",quantity:10,limit_price:"10.00"}')" >/dev/null
TRADE="$(curl -fsS -X POST "$API_URL/v1/trading/orders" \
  -H "Authorization: Bearer $BUYER_TOKEN" -H 'Content-Type: application/json' \
  -d "$(jq -cn --arg wallet "$BUYER_WALLET" --arg symbol "$SYMBOL" \
    '{wallet_id:$wallet,symbol:$symbol,side:"BUY",quantity:4,limit_price:"11.00"}')")"

BUYER_BALANCE="$(curl -fsS "$API_URL/v1/trading/wallets/$BUYER_WALLET" \
  -H "Authorization: Bearer $BUYER_TOKEN")"
SELLER_POSITION="$(curl -fsS "$API_URL/v1/trading/portfolios/$SYMBOL" \
  -H "Authorization: Bearer $SELLER_TOKEN")"
BUYER_POSITION="$(curl -fsS "$API_URL/v1/trading/portfolios/$SYMBOL" \
  -H "Authorization: Bearer $BUYER_TOKEN")"

jq -n \
  --arg symbol "$SYMBOL" \
  --arg order_status "$(jq -r '.order.status' <<<"$TRADE")" \
  --argjson trade "$(jq '.trades[0]' <<<"$TRADE")" \
  --argjson buyer_balance "$BUYER_BALANCE" \
  --argjson seller_position "$SELLER_POSITION" \
  --argjson buyer_position "$BUYER_POSITION" \
  '{symbol:$symbol,order_status:$order_status,trade:$trade,buyer_balance:$buyer_balance,seller_position:$seller_position,buyer_position:$buyer_position}'
