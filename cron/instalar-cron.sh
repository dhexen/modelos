#!/bin/sh
# Añade (una sola vez) la línea del cron: lunes 07:00. Quitar: crontab -e y borrar la línea.
RUTA="$(cd "$(dirname "$0")" && pwd)/vigia-semanal.sh"
if crontab -l 2>/dev/null | grep -qF "$RUTA"; then echo "Ya estaba instalado."; exit 0; fi
( crontab -l 2>/dev/null; echo "0 7 * * 1 $RUTA" ) | crontab -
echo "Instalado: 0 7 * * 1 $RUTA"
