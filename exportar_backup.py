"""
Exporta todos los datos de un backup .sqlite3 a JSON (backup_para_supabase.json)
SIN tocar tu .env ni tu base de datos de Supabase.
Uso: python exportar_backup.py
"""
import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
BACKUP_FILE = BASE_DIR / "backups" / "default-YonyZ-2026-12-19-045257.sqlite3"
OUTPUT_FILE = BASE_DIR / "backup_para_supabase.json"

if not BACKUP_FILE.exists():
    print(f"❌ No existe el archivo: {BACKUP_FILE}")
    sys.exit(1)

# Forzar SQLite ANTES de importar/inicializar Django (no toca .env)
os.environ["DATABASE_URL"] = f"sqlite:///{BACKUP_FILE.as_posix()}"
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "sistema_facturacion.settings")

import django
from django.conf import settings

# django.setup() ya lee DATABASE_URL=sqlite:///... sin sslmode
django.setup()
from django.db import connections

# Verificar que realmente estamos leyendo SQLite y no vacío
with connections["default"].cursor() as cur:
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )
    tablas = [r[0] for r in cur.fetchall()]
    total_filas = 0
    for t in tablas:
        cur.execute(f'SELECT COUNT(*) FROM "{t}"')
        n = cur.fetchone()[0]
        if n > 0:
            total_filas += n
            print(f"  - {t}: {n} registros")

print(f"\n📦 Total de registros encontrados en SQLite: {total_filas}")
if total_filas == 0:
    print("❌ El archivo SQLite no tiene registros.")
    sys.exit(1)

from django.core.management import call_command

with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
    call_command(
        "dumpdata",
        natural_foreign=True,
        natural_primary=True,
        exclude=["contenttypes", "auth.Permission", "sessions", "admin.LogEntry"],
        indent=2,
        stdout=f,
    )

# Contar objetos exportados en el JSON
with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
    data = json.load(f)

tamano_mb = OUTPUT_FILE.stat().st_size / (1024 * 1024)
print(f"\n✅ Exportados {len(data)} objetos a {OUTPUT_FILE.name} ({tamano_mb:.2f} MB)")
print("\nAhora cargalo en Supabase ejecutando:")
print(f"  python manage.py loaddata {OUTPUT_FILE.name}")
