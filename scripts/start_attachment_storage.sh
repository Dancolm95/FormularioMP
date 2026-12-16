#!/bin/sh
set -eu

case "${ATTACHMENTS_BUCKET:-}" in
    ''|*[!a-z0-9.-]*) echo "Configure un nombre de bucket válido." >&2; exit 1 ;;
esac
case "${ATTACHMENTS_ACCESS_KEY_ID:-}" in
    ''|*[!a-zA-Z0-9_-]*) echo "Configure ATTACHMENTS_ACCESS_KEY_ID con letras, números, guiones o guiones bajos." >&2; exit 1 ;;
esac
case "${ATTACHMENTS_SECRET_ACCESS_KEY:-}" in
    ''|*[!a-zA-Z0-9_-]*) echo "Configure ATTACHMENTS_SECRET_ACCESS_KEY con letras, números, guiones o guiones bajos." >&2; exit 1 ;;
esac
if [ "${#ATTACHMENTS_SECRET_ACCESS_KEY}" -lt 32 ]; then
    echo "Configure ATTACHMENTS_SECRET_ACCESS_KEY con al menos 32 caracteres." >&2
    exit 1
fi

umask 077
config=$(mktemp /tmp/formulario-s3.XXXXXX)
printf '{"identities":[{"name":"formulario-web","credentials":[{"accessKey":"%s","secretKey":"%s"}],"actions":["Read:%s","Write:%s","List:%s"]}]}\n' \
    "$ATTACHMENTS_ACCESS_KEY_ID" "$ATTACHMENTS_SECRET_ACCESS_KEY" \
    "$ATTACHMENTS_BUCKET" "$ATTACHMENTS_BUCKET" "$ATTACHMENTS_BUCKET" > "$config"
chown seaweed "$config"

exec /entrypoint.sh mini -dir=/data -ip=storage -ip.bind=0.0.0.0 \
    -s3.config="$config" -bucket="$ATTACHMENTS_BUCKET" \
    -s3.iam=false -s3.autoCreateBucket=false -s3.port.iceberg=0 -s3.port.lance=0 \
    -webdav=false -admin.ui=false -vector=false
