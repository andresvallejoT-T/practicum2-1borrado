"""Rutas del proyecto: todo se calcula desde la raíz para que sea replicable."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = ROOT / "data" / "raw"
EJEMPLOS = ROOT / "data" / "ejemplos"
LOCAL = ROOT / ".local"
SQL = ROOT / "sql"
