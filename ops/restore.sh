#!/usr/bin/env bash
# Restauration PayTrack depuis une archive produite par backup.sh.
# Usage : restore.sh <archive> ; variables : PAYTRACK_RESTORE_DB_URL (base CIBLE, existante et vide), PAYTRACK_STORAGE_DIR,
#         BACKUP_PASSPHRASE (si l'archive est chiffrée .enc).
set -euo pipefail
ARCHIVE="${1:?archive requise}"
: "${PAYTRACK_RESTORE_DB_URL:?URI libpq de la base cible requise}"
STORAGE_DIR="${PAYTRACK_STORAGE_DIR:-./data/files}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
if [[ "$ARCHIVE" == *.enc ]]; then
  openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in "$ARCHIVE" -out "$WORK/archive.tar" -pass env:BACKUP_PASSPHRASE
  tar -C "$WORK" -xf "$WORK/archive.tar"
else
  tar -C "$WORK" -xf "$ARCHIVE"
fi
( cd "$WORK" && sha256sum -c MANIFEST.sha256 )   # intégrité vérifiée AVANT toute restauration
pg_restore --no-owner --exit-on-error --dbname="$PAYTRACK_RESTORE_DB_URL" "$WORK/database.dump"
mkdir -p "$STORAGE_DIR"
tar -C "$STORAGE_DIR" -xzf "$WORK/files.tar.gz"
echo "Restauration terminée. Lancez : alembic upgrade head (no-op si la version est à jour) puis vérifiez /health/ready."
