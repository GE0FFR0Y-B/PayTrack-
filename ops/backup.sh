#!/usr/bin/env bash
# Sauvegarde PayTrack : base PostgreSQL (pg_dump -Fc) + fichiers chiffrés applicatifs + manifeste SHA-256.
# Variables : PAYTRACK_BACKUP_DB_URL (URI libpq), PAYTRACK_STORAGE_DIR, BACKUP_DIR (défaut ./backups),
#             BACKUP_PASSPHRASE (optionnelle : chiffre l'archive finale en AES-256 via openssl).
set -euo pipefail
: "${PAYTRACK_BACKUP_DB_URL:?URI libpq de la base requise (ex. postgresql://user:pass@host:5432/paytrack)}"
STORAGE_DIR="${PAYTRACK_STORAGE_DIR:-./data/files}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$BACKUP_DIR"
pg_dump --format=custom --no-owner --dbname="$PAYTRACK_BACKUP_DB_URL" --file="$WORK/database.dump"
if [ -d "$STORAGE_DIR" ]; then tar -C "$STORAGE_DIR" -czf "$WORK/files.tar.gz" . ; else tar -czf "$WORK/files.tar.gz" --files-from /dev/null; fi
( cd "$WORK" && sha256sum database.dump files.tar.gz > MANIFEST.sha256 && echo "created_utc=$STAMP" > INFO.txt )
OUT="$BACKUP_DIR/paytrack-$STAMP.tar"
tar -C "$WORK" -cf "$OUT" database.dump files.tar.gz MANIFEST.sha256 INFO.txt
if [ -n "${BACKUP_PASSPHRASE:-}" ]; then
  openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -in "$OUT" -out "$OUT.enc" -pass env:BACKUP_PASSPHRASE
  rm -f "$OUT"; OUT="$OUT.enc"
fi
echo "Sauvegarde écrite : $OUT"
