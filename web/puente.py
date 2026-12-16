"""Une el navegador con la app: hace de servidor web, pero en memoria."""
import os

os.environ |= {"RASTREADOR_WEB": "1", "RASTREADOR_DATOS": "/datos", "RASTREADOR_ENV": "/datos/no-hay-claves"}

import anyio.to_thread


async def _sin_hilos(funcion, *args, **_):
    return funcion(*args)  # en el navegador no hay hilos


anyio.to_thread.run_sync = _sin_hilos

from app import config, db, perfil  # noqa: E402
from app.fuentes import demo  # noqa: E402
from app.main import app  # noqa: E402

if not (config.DATOS / "perfil.json").exists():  # primera visita
    perfil.guardar(perfil.EJEMPLO)
    for o in demo.ofertas():
        db.guardar_oferta("demo", o)


async def pedir(metodo: str, url: str, tipo: str, cuerpo):
    ruta, _, consulta = url.partition("?")
    cuerpo = cuerpo.to_bytes()
    host = b"localhost:8765"
    peticion = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": metodo, "scheme": "http", "path": ruta,
        "raw_path": ruta.encode(), "query_string": consulta.encode(), "root_path": "", "client": ("127.0.0.1", 1), "server": ("localhost", 8765),
        "headers": [(b"host", host), (b"origin", b"http://" + host), (b"content-type", (tipo or "text/plain").encode()),
                    (b"content-length", str(len(cuerpo)).encode())]}
    partes, estado, cabeceras, enviado = [], 500, {}, False

    async def recibir():
        nonlocal enviado
        if enviado:
            return {"type": "http.disconnect"}
        enviado = True
        return {"type": "http.request", "body": cuerpo, "more_body": False}

    async def enviar(m):
        nonlocal estado, cabeceras
        if m["type"] == "http.response.start":
            estado, cabeceras = m["status"], {c.decode().lower(): v.decode("latin-1") for c, v in m["headers"]}
        elif m["type"] == "http.response.body":
            partes.append(m.get("body", b""))

    await app(peticion, recibir, enviar)
    return estado, cabeceras, b"".join(partes)
