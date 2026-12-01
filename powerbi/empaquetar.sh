#!/bin/sh
# Arma el zip para trabajar Power BI en una compu con Windows.
# Uso: sh powerbi/empaquetar.sh [destino.zip]   (por omisión ~/Downloads/OTC_PowerBI.zip)
# El zip lleva datos del socio formador (sin nombres, con sueldos): no se versiona ni se publica.
set -e
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
DESTINO="${1:-$HOME/Downloads/OTC_PowerBI.zip}"
PY="$RAIZ/.venv/bin/python"

for d in mysql postgres sqlserver; do "$PY" "$RAIZ/src/modelo_estrella.py" --dialecto "$d" > /dev/null; done

TMP="$RAIZ/salida/paquete"
rm -rf "$TMP"; P="$TMP/OTC_PowerBI"
mkdir -p "$P/1_base_de_datos/otros_servidores" "$P/2_csv_plan_b" "$P/3_power_bi"
cp "$RAIZ/powerbi/LEEME.html" "$P/"
cp "$RAIZ/docs/etapa4-powerbi.md" "$P/GUIA_COMPLETA_PowerBI.md"
cp "$RAIZ/powerbi/cargar_base.bat" "$RAIZ/powerbi/borrar_base.bat" "$RAIZ/salida/estrella_sqlserver.sql" "$P/1_base_de_datos/"
cp "$RAIZ/salida/estrella_mysql.sql" "$RAIZ/salida/estrella_postgres.sql" "$P/1_base_de_datos/otros_servidores/"
cp "$RAIZ"/salida/estrella_csv/*.csv "$P/2_csv_plan_b/"
perl -pe 's/\r?\n/\r\n/' "$RAIZ/powerbi/medidas.dax" > "$P/3_power_bi/medidas.dax"

rm -f "$DESTINO"
(cd "$TMP" && zip -qr -X "$DESTINO" OTC_PowerBI)
echo "Listo: $DESTINO"
