#!/bin/bash
# ============================================
# 🐙 KrakenBot - Arranque Rápido
# Haz doble clic en este archivo para iniciar
# ============================================

cd "$(dirname "$0")"

echo "============================================"
echo "🐙 Iniciando KrakenBot..."
echo "============================================"

# Crear entorno virtual si no existe
if [ ! -d "venv" ]; then
    echo "📦 Creando entorno virtual..."
    python3 -m venv venv
    source venv/bin/activate
    echo "📦 Instalando dependencias..."
    pip install -r requirements.txt
else
    source venv/bin/activate
fi

# Ejecutar bot
python main.py

# Si el bot se detiene, esperar antes de cerrar
echo ""
echo "⚠️  El bot se detuvo. Presiona Enter para cerrar."
read
