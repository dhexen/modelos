#!/bin/sh
# Lo lanza el cron (ver GUIA.md). Carga las claves de modelos/.env, aplica y deja el informe.
cd "$(dirname "$0")/.." || exit 1
mkdir -p informes
if [ -f .env ]; then set -a; . ./.env; set +a; fi
echo "=== $(date '+%F %T')" >> informes/cron.log
python3 -I vigia.py --aplicar >> informes/cron.log 2>&1
