"""
Copia directa y rápida desde el backup SQLite hacia Supabase (PostgreSQL).
- Lee local desde SQLite (0.05 seg, 0 consultas a Supabase)
- Convierte booleanos 0/1 -> False/True automáticamente
- Inserta en lotes de 500 con bulk_create (ignore_conflicts=True) -> ~5-10 seg en total
- Resetea secuencias de IDs en PostgreSQL al final
Uso: python cargar_a_supabase.py
"""
import io
import os
import sqlite3
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SQLITE_FILE = BASE_DIR / "backups" / "default-YonyZ-2026-12-19-045257.sqlite3"

if not SQLITE_FILE.exists():
    print(f"❌ No existe {SQLITE_FILE}")
    sys.exit(1)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "sistema_facturacion.settings")

import django

django.setup()

from django.apps import apps
from django.core.management import call_command
from django.db import connection, models, transaction

engine = connection.settings_dict["ENGINE"]
host = connection.settings_dict.get("HOST", "local")
print(f"🔌 Destino: {engine} ({host})")

if "postgresql" not in engine:
    print("❌ DATABASE_URL no apunta a PostgreSQL (Supabase). Revisá tu .env y quitá el '#'.")
    sys.exit(1)

# Orden respetando claves foráneas
modelos_orden = [
    "auth.User",
    "auth.Group",
    "facturacion.Cliente",
    "facturacion.Producto",
    "facturacion.Caja",
    "facturacion.Venta",
    "facturacion.DetalleVenta",
    "facturacion.ItemVentaManual",
    "facturacion.PagoDeuda",
    "facturacion.MovimientoCaja",
    "facturacion.PedidoCocina",
    "facturacion.DetallePedido",
    "facturacion.RegistroAuditoria",
]

sq = sqlite3.connect(str(SQLITE_FILE))
sq.row_factory = sqlite3.Row
sq_cur = sq.cursor()

print(f"📖 Leyendo directo desde {SQLITE_FILE.name}...")
print("🚀 Insertando en Supabase en lotes de 500 (sin consultas previas)...\n")

try:
    with transaction.atomic():
        for label in modelos_orden:
            modelo = apps.get_model(label)
            tabla = modelo._meta.db_table

            # Verificar si la tabla existe en SQLite
            sq_cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (tabla,)
            )
            if not sq_cur.fetchone():
                continue

            # Columnas reales del modelo en Django (usando attname, ej: cliente_id)
            campos_por_columna = {
                f.column: f
                for f in modelo._meta.concrete_fields
            }

            sq_cur.execute(f'SELECT * FROM "{tabla}"')
            filas = sq_cur.fetchall()
            if not filas:
                print(f"  - {label}: 0 registros (vacía)")
                continue

            columnas_sqlite = [d[0] for d in sq_cur.description]
            objetos = []
            for fila in filas:
                kwargs = {}
                for col in columnas_sqlite:
                    campo = campos_por_columna.get(col)
                    if campo is None:
                        continue
                    val = fila[col]
                    if val is not None and isinstance(campo, models.BooleanField):
                        val = bool(val)
                    kwargs[campo.attname] = val
                objetos.append(modelo(**kwargs))

            modelo.objects.bulk_create(objetos, batch_size=500, ignore_conflicts=True)
            print(f"  ✅ {label}: {len(objetos)} registros enviados")

    print("\n🔄 Ajustando secuencias de IDs en PostgreSQL...")
    sql_buf = io.StringIO()
    call_command("sqlsequencereset", "facturacion", "auth", stdout=sql_buf, no_color=True)
    sql = sql_buf.getvalue().strip()
    if sql:
        with connection.cursor() as cur:
            cur.execute(sql)
    print("✅ Secuencias actualizadas.")

    print("\n🎉 ¡Migración completada en Supabase!")
finally:
    sq.close()
