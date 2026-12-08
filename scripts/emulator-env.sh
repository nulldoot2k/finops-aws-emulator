#!/usr/bin/env bash
set -euo pipefail

credentials_file="${AWS_EMULATOR_CREDENTIALS_FILE:-$HOME/.aws/emulator/9297/emulator_credentials}"
if [ ! -r "$credentials_file" ]; then
  echo "Missing emulator credentials: $credentials_file" >&2
  echo "Start aws-emulator first, then source this file again." >&2
  return 1 2>/dev/null || exit 1
fi

export AWS_ACCESS_KEY_ID="$(awk -F' = ' '/aws_access_key_id/{print $2; exit}' "$credentials_file")"
export AWS_SECRET_ACCESS_KEY="$(awk -F' = ' '/aws_secret_access_key/{print $2; exit}' "$credentials_file")"
export AWS_DEFAULT_REGION="${AWS_REGION:-us-west-2}"
export AWS_REGION="$AWS_DEFAULT_REGION"
export AWS_ENDPOINT_URL="${AWS_ENDPOINT_URL:-https://127.0.0.1:9297}"
export AWS_CA_BUNDLE="${AWS_CA_BUNDLE:-$HOME/.aws/emulator/9297/ca.pem}"

