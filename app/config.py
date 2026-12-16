"""Rutas y claves. Las claves se leen del archivo .env, que nunca se sube a Git."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = Path(os.environ.get("RASTREADOR_DATOS", RAIZ / "datos"))
PUERTO = 8765
# La versión web corre entera en el navegador: no puede leer portales, usar Gmail ni crear PDF con Chrome.
WEB = os.environ.get("RASTREADOR_WEB") == "1"
ORIGEN = f"http://localhost:{PUERTO}"


def clave(nombre: str, defecto: str = "") -> str:
    """Se lee cada vez, así no hay que reiniciar la app al cambiar el .env."""
    archivo = Path(os.environ.get("RASTREADOR_ENV", RAIZ / ".env"))
    if archivo.exists():
        for linea in archivo.read_text(encoding="utf-8-sig").splitlines():
            nombre_linea, igual, valor = linea.strip().partition("=")
            if igual and nombre_linea.strip() == nombre:
                return valor.strip().strip("\"'") or defecto
    return defecto
