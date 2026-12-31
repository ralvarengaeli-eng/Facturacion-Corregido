"""
Restaura las fechas originales (auto_now_add=True) desde el backup SQLite hacia Supabase
usando SQL directo por lotes (sin pasar por el ORM, ~2-4 seg en total).
Uso: python restaurar_fechas.py
"""
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SQLITE_FILE = BASE_DIR / "backups" / "default-YonyZ-2026-12-19-045257.sqlite3"

if not SQLITE_FILE.exists():
    print(f"❌ No existe {SQLITE_FILE}")
    sys.exit(1)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "sistema_facturacion.settings")

import django

django.setup()

from django.db import connection, transaction

engine = connection.settings_dict["ENGINE"]
host = connection.settings_dict.get("HOST", "local")
print(f"🔌 Destino: {engine} ({host})")

if "postgresql" not in engine:
    print("❌ DATABASE_URL no apunta a PostgreSQL (Supabase).")
    sys.exit(1)

# Tablas y columnas con auto_now_add=True que fueron sobrescritas por bulk_create
tablas_fechas = [
    ("facturacion_caja", "fecha_apertura"),
    ("facturacion_venta", "fecha"),
    ("facturacion_pagodeuda", "fecha"),
    ("facturacion_movimientocaja", "fecha"),
    ("facturacion_pedidococina", "fecha"),
    ("facturacion_registroauditoria", "fecha"),
]

def parse_utc(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    dt = datetime.fromisoformat(str(val).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt

sq = sqlite3.connect(str(SQLITE_FILE))
sq_cur = sq.cursor()

BATCH_SIZE = 500

try:
    with transaction.atomic():
        with connection.cursor() as pg_cur:
            for tabla, col in tablas_fechas:
                sq_cur.execute(f'SELECT id, "{col}" FROM "{tabla}"')
                filas = sq_cur.fetchall()
                if not filas:
                    print(f"  - {tabla}.{col}: 0 filas")
                    continue

                actualizadas = 0
                for i in range(0, len(filas), BATCH_SIZE):
                    lote = filas[i : i + BATCH_SIZE]
                    placeholders = ",".join(["(%s::bigint, %s::timestamptz)"] * len(lote))
                    params = []
                    for pk, val in lote:
                        params.append(pk)
                        params.append(parse_utc(val))

                    sql = (
                        f'UPDATE "{tabla}" AS t '
                        f'SET "{col}" = v.val '
                        f'FROM (VALUES {placeholders}) AS v(id, val) '
                        f'WHERE t.id = v.id'
                    )
                    pg_cur.execute(sql, params)
                    actualizadas += len(lote)

                print(f"  ✅ {tabla}.{col}: {actualizadas} fechas restauradas")

    print("\n🎉 ¡Todas las fechas originales fueron restauradas en Supabase!")
finally:
    sq.close()
