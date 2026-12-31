#!/bin/bash
echo "Instalando dependencias..."
python3.12 -m pip install -r requirements.txt

echo "Recolectando archivos estáticos..."
python3.12 manage.py collectstatic --noinput --clear