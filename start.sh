#!/bin/bash
set -e

# Check if python3-venv is installed
if ! dpkg -s python3-venv >/dev/null 2>&1; then
    echo "=========================================================="
    echo "Fehler: python3-venv ist nicht installiert."
    echo "Bitte führe folgenden Befehl aus und starte dieses Skript erneut:"
    echo ""
    echo "sudo apt install -y python3-venv"
    echo ""
    echo "=========================================================="
    exit 1
fi

echo "Erstelle virtuelle Umgebung..."
python3 -m venv venv

echo "Aktiviere Umgebung und installiere Abhängigkeiten..."
source venv/bin/activate
pip install -r requirements.txt

echo "Starte Anwendung..."
echo "Gehe im Browser auf: http://127.0.0.1:5000"
python app.py
