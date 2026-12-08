#!/usr/bin/env bash
set -euo pipefail

endpoint="${AWS_ENDPOINT_URL:-https://127.0.0.1:9297}"
region="${AWS_REGION:-us-west-2}"

export AWS_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID:-local}"
export AWS_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY:-local}"
export AWS_DEFAULT_REGION="$region"

credentials_file="${AWS_EMULATOR_CREDENTIALS_FILE:-$HOME/.aws/emulator/9297/emulator_credentials}"
if [ -r "$credentials_file" ]; then
  # AWS Emulator creates the only valid local credentials after startup.
  export AWS_ACCESS_KEY_ID="$(awk -F' = ' '/aws_access_key_id/{print $2; exit}' "$credentials_file")"
  export AWS_SECRET_ACCESS_KEY="$(awk -F' = ' '/aws_secret_access_key/{print $2; exit}' "$credentials_file")"
fi

ca_file="${AWS_CA_BUNDLE:-$HOME/.aws/emulator/9297/ca.pem}"
if [ -r "$ca_file" ]; then
  export AWS_CA_BUNDLE="$ca_file"
fi

aws --endpoint-url "$endpoint" dynamodb create-table \
  --table-name "${TRANSACTIONS_TABLE:-finops-transactions}" \
  --attribute-definitions AttributeName=transaction_id,AttributeType=S \
  --key-schema AttributeName=transaction_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST 2>/dev/null || true

aws --endpoint-url "$endpoint" dynamodb create-table \
  --table-name "${IDEMPOTENCY_TABLE:-finops-idempotency}" \
  --attribute-definitions AttributeName=idempotency_key,AttributeType=S \
  --key-schema AttributeName=idempotency_key,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST 2>/dev/null || true

echo "DynamoDB project tables are ready at $endpoint"

