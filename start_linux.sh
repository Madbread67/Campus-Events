#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
.venv/bin/python -c 'from PyQt6.QtWidgets import QApplication' 2>/dev/null || .venv/bin/python -m pip install -r requirements.txt
exec .venv/bin/python main.py
