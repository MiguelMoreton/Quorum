"""Ubicaciones compartidas por la aplicación, los procesos auxiliares y el instalador."""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RECURSOS = BASE / "recursos"
SCRIPTS = BASE / "scripts"
DOCS = BASE / "docs"


def leer_config():
    """La primera ejecución usa los valores de ejemplo hasta que se guarden los ajustes."""
    local = BASE / "config.json"
    origen = local if local.is_file() else BASE / "config.ejemplo.json"
    return json.loads(origen.read_text(encoding="utf-8-sig"))
