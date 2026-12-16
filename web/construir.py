"""Prepara la versión web en la carpeta `sitio/`. Uso: python web/construir.py"""
import importlib.util
import shutil
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SITIO = RAIZ / "sitio"


def main():
    shutil.rmtree(SITIO, ignore_errors=True)
    SITIO.mkdir()
    for archivo in ("web/index.html", "web/arranque.js", "app/static/app.js", "app/static/estilo.css"):
        shutil.copy(RAIZ / archivo, SITIO)
    with zipfile.ZipFile(SITIO / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(RAIZ / "web" / "puente.py", "puente.py")
        for f in sorted((RAIZ / "app").rglob("*")):  # solo código: nunca datos/ ni .env
            if f.suffix in (".py", ".html", ".css", ".js"):
                z.write(f, f.relative_to(RAIZ).as_posix())
        # Pyodide no trae python-multipart, que es Python puro.
        carpeta = Path(importlib.util.find_spec("python_multipart").origin).parent
        for f in sorted(carpeta.glob("*.py")):
            z.write(f, f"python_multipart/{f.name}")
        for f in carpeta.parent.glob("python_multipart-*.dist-info/**/*"):
            if f.is_file():
                z.write(f, f.relative_to(carpeta.parent).as_posix())
    print("Listo:", *(f"{f.name} ({f.stat().st_size // 1024} KB)" for f in sorted(SITIO.iterdir())))


if __name__ == "__main__":
    main()
