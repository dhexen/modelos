#!/bin/sh
# Cron semanal (lunes 07:00):  0 7 * * 1 /ruta/a/modelos/cron/vigia-semanal.sh
# Aplica los cambios con commit LOCAL en cada proyecto; no hace push. Revisa informes/ultimo.md.
cd "$(dirname "$0")/.." || exit 1
mkdir -p informes
python3 -I vigia.py --aplicar >> informes/cron.log 2>&1
