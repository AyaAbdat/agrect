#!/usr/bin/env bash
set -euo pipefail

cd /opt/agrect

umask 077
mkdir -p /root/backups
stamp="$(date +%Y%m%d-%H%M)"
out="/root/backups/agrect-${stamp}.sql.gz"
tmp="${out}.partial"
media_out="/root/backups/agrect-media-${stamp}.tar.gz"
media_tmp="${media_out}.partial"
trap 'rm -f "${tmp}" "${media_tmp}"' EXIT

docker compose --env-file .env.prod -f docker-compose.prod.yml exec -T db \
  sh -c 'pg_dump --username="$POSTGRES_USER" --dbname="$POSTGRES_DB"' \
  | gzip > "${tmp}"

mv "${tmp}" "${out}"

# Capture files (the media volume, MEDIA_DIR=/srv/agrect/media in the api service).
docker compose --env-file .env.prod -f docker-compose.prod.yml exec -T api \
  tar -C /srv/agrect -czf - media \
  > "${media_tmp}"

mv "${media_tmp}" "${media_out}"

for pattern in 'agrect-*.sql.gz' 'agrect-media-*.tar.gz'; do
  mapfile -t sorted < <(ls -1t /root/backups/${pattern})
  if (( ${#sorted[@]} > 14 )); then
    rm -f "${sorted[@]:14}"
  fi
done

echo "backup: ${out}"
echo "backup: ${media_out}"
