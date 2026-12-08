#!/usr/bin/env bash
set -euo pipefail

root_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root_dir"

status=0
if rg -n --hidden --glob '!.git/**' --glob '!*.md' \
  '(AKIA[0-9A-Z]{16}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----|aws_secret_access_key\s*=\s*[^$\{])' .; then
  echo "Potential credential material detected" >&2
  status=1
fi

python3 -m compileall -q app tests || status=1
python3 - <<'PY' || status=1
import pathlib
import yaml

yaml.safe_load(pathlib.Path("docker-compose.yml").read_text())
print("docker-compose.yml: valid YAML")
PY

exit "$status"

