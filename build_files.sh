#!/bin/bash
set -e

echo "Instalando dependencias..."
python3.12 -m pip install --break-system-packages -r requirements.txt

echo "Recolectando archivos estáticos..."
python3.12 manage.py collectstatic --noinput --clear
