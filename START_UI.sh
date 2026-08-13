#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHONPATH=src python start_ui.py --host 127.0.0.1 --port 8144
