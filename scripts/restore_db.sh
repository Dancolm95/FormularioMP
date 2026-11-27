#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# -ne 2 ]]; then
  echo "Uso: $0 /ruta/respaldo.dump restore_nombre_nuevo" >&2
  exit 2
fi
archive=$1
target=$2
if [[ ! "$target" =~ ^restore_[a-z0-9_]+$ || ${#target} -gt 63 ]]; then
  echo "Use un nombre nuevo de hasta 63 caracteres: restore_ seguido de letras minúsculas, números o _." >&2
  exit 2
fi
if [[ ! -f "$archive" || ! -r "$archive" ]]; then
  echo "El respaldo no es un archivo legible." >&2
  exit 2
fi
archive_dir=$(cd -- "$(dirname -- "$archive")" && pwd -P)
archive="$archive_dir/$(basename -- "$archive")"
project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd -- "$project_dir"

# Reject unreadable archives before creating a database.
docker compose exec -T db pg_restore --list < "$archive" > /dev/null
docker compose exec -T db sh -eu -c '
  target=$1
  if [ "$target" = "${POSTGRES_DB:?}" ]; then
    echo "No se puede restaurar sobre la base configurada de la aplicación." >&2
    exit 1
  fi
  export PGPASSWORD="${POSTGRES_PASSWORD:?}"
  # createdb fails if the destination exists; never drop or clean a database.
  exec createdb --username="${POSTGRES_USER:?}" --template=template0 -- "$target"
' sh "$target"

docker compose exec -T db sh -eu -c '
  export PGPASSWORD="${POSTGRES_PASSWORD:?}"
  exec pg_restore --username="${POSTGRES_USER:?}" --dbname="$1" \
    --single-transaction --exit-on-error --no-owner --no-privileges
' sh "$target" < "$archive"
echo "Restauración completada en: $target"
