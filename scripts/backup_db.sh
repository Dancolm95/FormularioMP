#!/usr/bin/env bash
# Inherits COMPOSE_FILE / COMPOSE_PROJECT_NAME when targeting another environment.
set -euo pipefail
umask 077

if [[ $# -ne 1 || -z $1 ]]; then
  echo "Uso: $0 /ruta/protegida/respaldo.dump" >&2
  exit 2
fi
output_dir=$(cd -- "$(dirname -- "$1")" && pwd -P)
output="$output_dir/$(basename -- "$1")"
if [[ -e "$output" || -L "$output" ]]; then
  echo "El destino ya existe; no se sobrescribirá." >&2
  exit 1
fi
project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd -- "$project_dir"
temporary=$(mktemp "$output.partial.XXXXXX")
trap 'rm -f -- "$temporary"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

docker compose exec -T db sh -eu -c '
  export PGPASSWORD="${POSTGRES_PASSWORD:?}"
  exec pg_dump --username="${POSTGRES_USER:?}" --dbname="${POSTGRES_DB:?}" --format=custom
' > "$temporary"

# A hard link publishes the completed dump without replacing an existing file.
ln -- "$temporary" "$output"
echo "Respaldo creado: $output"
