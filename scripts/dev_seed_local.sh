#!/usr/bin/env sh
set -eu

BASE_URL="${BASE_URL:-http://127.0.0.1:18000}"
BOOTSTRAP_USERNAME="${BOOTSTRAP_USERNAME:-admin}"
BOOTSTRAP_PASSWORD_FILE="${BOOTSTRAP_PASSWORD_FILE:-.secrets/bootstrap_admin_password.txt}"

TOKEN="$(
  curl -sS -X POST "${BASE_URL}/api/auth/login" \
    -H "Content-Type: application/json" \
    --data "{\"username\":\"${BOOTSTRAP_USERNAME}\",\"password\":\"$(tr -d '\n' < "${BOOTSTRAP_PASSWORD_FILE}")\"}" \
  | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p'
)"

if [ -z "${TOKEN}" ]; then
  echo "failed to login and obtain access token" >&2
  exit 1
fi

LISTENERS_JSON="$(curl -sS "${BASE_URL}/api/collector/listeners" -H "Authorization: Bearer ${TOKEN}")"
case "${LISTENERS_JSON}" in
  *'"protocol":"netflow_v9"'*'"port":9000'*)
    ;;
  *)
    curl -sS -X POST "${BASE_URL}/api/collector/listeners" \
      -H "Authorization: Bearer ${TOKEN}" \
      -H "Content-Type: application/json" \
      --data '{"name":"NetFlow local","protocol":"netflow_v9","bind_host":"0.0.0.0","port":9000,"enabled":true,"change_reason":"bootstrap local dev"}' >/dev/null
    ;;
esac

LINKS_JSON="$(curl -sS "${BASE_URL}/api/links" -H "Authorization: Bearer ${TOKEN}")"
case "${LINKS_JSON}" in
  *'"tag":"dev_nf01"'*)
    ;;
  *)
    curl -sS -X POST "${BASE_URL}/api/links" \
      -H "Authorization: Bearer ${TOKEN}" \
      -H "Content-Type: application/json" \
      --data '{"router_ip":"127.0.0.1","router_name":"DEV-EXPORTER-LOCAL","protocol":"netflow_v9","ifindex":10,"vlan":null,"tag":"dev_nf01","description":"DEV-NETFLOW-LOCAL","color_hex":"2C7A7B","sampling_rate_in":1,"sampling_rate_out":1,"enabled":true,"change_reason":"bootstrap local dev"}' >/dev/null
    ;;
esac

echo "local seed applied: listener netflow_v9:9000 and link tag=dev_nf01"
