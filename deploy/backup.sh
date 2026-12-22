#!/bin/sh
# Uso: agenda | agora | listar | restaurar <arquivo>
set -eu
umask 077
DIR=${BACKUP_DIR:-/backups}
DB=${DB:-lastro}
KEEP=${KEEP:-14}

copiar() { # $1 = prefixo
    file="$DIR/$1-$(date +%Y%m%d-%H%M%S).dump"
    # Só ganha o nome final depois de completo e legível.
    if ! pg_dump -Fc -d "$DB" -f "$file.parcial" || ! pg_restore -l "$file.parcial" >/dev/null; then
        rm -f "$file.parcial"
        echo "BACKUP FALHOU em $(date)" >&2
        return 1
    fi
    mv "$file.parcial" "$file"
    chown "$(stat -c %u:%g "$DIR")" "$file" 2>/dev/null || true
    echo "Cópia gravada: $(basename "$file") ($(du -h "$file" | cut -f1))"
}

limpar() { # apaga só as cópias automáticas mais antigas
    ls -1t "$DIR"/auto-*.dump 2>/dev/null | tail -n +"$((KEEP + 1))" | while IFS= read -r old; do rm -f -- "$old"; done
}

restaurar() {
    source="$DIR/$(basename "$1")"
    [ -f "$source" ] || { echo "Não encontrei $(basename "$1") em backups/." >&2; exit 1; }
    others=$(psql -d postgres -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname = '$DB'")
    [ "$others" = 0 ] || { echo "O banco está em uso. Rode antes: docker compose stop api worker backup" >&2; exit 1; }
    psql -d postgres -qc "DROP DATABASE IF EXISTS ${DB}_restaurado" -c "CREATE DATABASE ${DB}_restaurado"
    # Restaura em um banco à parte: se o arquivo estiver ruim, o atual fica como está.
    if ! pg_restore --exit-on-error --no-owner -d "${DB}_restaurado" "$source"; then
        psql -d postgres -qc "DROP DATABASE ${DB}_restaurado"
        echo "Arquivo inválido. Nada foi alterado." >&2
        exit 1
    fi
    copiar antes-de-restaurar
    psql -d postgres -q -v ON_ERROR_STOP=1 --single-transaction \
        -c "ALTER DATABASE ${DB} RENAME TO ${DB}_antigo" -c "ALTER DATABASE ${DB}_restaurado RENAME TO ${DB}"
    psql -d postgres -qc "DROP DATABASE ${DB}_antigo"
    echo "Restaurado de $(basename "$source"). Rode agora: docker compose up -d"
}

case "${1:-}" in
agenda)
    while :; do
        # Ao religar o computador, só copia se a última tiver mais de 20 horas.
        if [ -z "$(find "$DIR" -name 'auto-*.dump' -mmin -1200 2>/dev/null)" ]; then copiar auto && limpar || true; fi
        sleep 3600
    done ;;
agora) copiar manual ;;
listar) ls -1t "$DIR"/*.dump 2>/dev/null | xargs -r -n1 basename ;;
restaurar) [ -n "${2:-}" ] || { echo "Informe o arquivo." >&2; exit 1; }; restaurar "$2" ;;
*) echo "Uso: agenda | agora | listar | restaurar <arquivo>" >&2; exit 1 ;;
esac
