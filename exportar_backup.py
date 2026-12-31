import os
import sqlite3
import json
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "sistema_facturacion.settings")
django.setup()

from django.conf import settings
from django.db import connections
from django.core.management import call_command

backup_file = os.path.join(
    os.getcwd(), "backups", "default-2026-12-04-221339.sqlite3"
)

# Cerramos conexiones actuales y apuntamos temporalmente al backup SQLite
connections["default"].close()
settings.DATABASES["default"] = {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": backup_file,
    "ATOMIC_REQUESTS": False,
    "AUTOCOMMIT": True,
    "CONN_MAX_AGE": 0,
    "CONN_HEALTH_CHECKS": False,
    "OPTIONS": {},
    "TIME_ZONE": None,
    "USER": "",
    "PASSWORD": "",
    "HOST": "",
    "PORT": "",
    "TEST": {"CHARSET": None, "COLLATION": None, "MIRROR": None, "NAME": None},
}

with open("datos_backup.json", "w", encoding="utf-8") as f:
    call_command(
        "dumpdata",
        natural_foreign=True,
        natural_primary=True,
        exclude=["contenttypes", "auth.Permission", "sessions"],
        indent=2,
        stdout=f,
    )

print("Exportación completada en datos_backup.json")