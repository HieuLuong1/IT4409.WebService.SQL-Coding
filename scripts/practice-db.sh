#!/bin/sh
# Backup/restore physical practice databases only. Never connects to Supabase.
set -eu
umask 077
project_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$project_root"
local_mode=false
if [ "${1:-}" = "--local" ]; then
    local_mode=true
    shift
fi
compose() {
    if [ "$local_mode" = true ]; then
        docker compose --env-file "${LOCAL_COMPOSE_ENV_FILE:-.env}" -f docker-compose.yml "$@"
    else
        docker compose --env-file "${SERVER_ENV_FILE:-deploy/.env}" -f docker-compose.server.yml "$@"
    fi
}
create_empty() {
    if [ "$local_mode" = true ]; then
        (
            cd backend
            if [ -x .venv/bin/python ]; then
                .venv/bin/python -m app.sandbox.manage create-template "$1" --local
            else
                uv run python -m app.sandbox.manage create-template "$1" --local
            fi
        )
    else
        compose exec -T backend python -m app.sandbox.manage create-template "$1"
    fi
}
[ "$#" -ge 2 ] || { echo "Usage: $0 [--local] backup DB | [--local] restore NEW_DB FILE.dump" >&2; exit 1; }
action=$1
practice_name=$2
case "$practice_name" in
  ''|[0-9]*|*[!a-z0-9_]*) echo "Tên database không hợp lệ." >&2; exit 1 ;;
esac
case "$practice_name" in
  postgres|template0|template1|sqlarena_sandbox|pg_*|db_attempt_*|qx_*)
    echo "Chỉ backup/restore DB mẫu, không dùng tên hệ thống hay sandbox." >&2; exit 1 ;;
esac
case "$action" in
  backup)
    mkdir -p deploy/backups
    backup_file="deploy/backups/${practice_name}_$(date -u +%Y%m%dT%H%M%SZ).dump"
    temporary_file=$(mktemp "${backup_file}.XXXXXX")
    trap 'rm -f "$temporary_file"' EXIT HUP INT TERM
    compose exec -T sandbox-db pg_dump -U sandbox_admin -d "$practice_name" \
      --format=custom --no-owner --no-acl > "$temporary_file"
    mv "$temporary_file" "$backup_file"
    echo "Đã backup: $backup_file. Sao chép file sang nơi khác server."
    ;;
  restore)
    [ "$#" -eq 3 ] && [ -f "$3" ] || { echo "Cần file .dump có sẵn." >&2; exit 1; }
    # Fails if target already exists, so restore cannot overwrite a live template.
    create_empty "$practice_name"
    owner=$(compose exec -T sandbox-db psql -U sandbox_admin -d sqlarena_sandbox -At \
      -c "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='$practice_name'")
    compose exec -T sandbox-db pg_restore -U sandbox_admin --dbname="$practice_name" \
      --role="$owner" --no-owner --no-acl --clean --if-exists \
      --exit-on-error --single-transaction < "$3"
    echo "Đã khôi phục DB vật lý $practice_name; không thay đổi Supabase."
    ;;
  *) echo "Chỉ hỗ trợ backup hoặc restore." >&2; exit 1 ;;
esac
