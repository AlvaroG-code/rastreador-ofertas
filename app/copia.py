"""Copia de tus datos en un solo archivo, para pasarlos del PC a la web o al revés."""
import base64
import json

from . import config, db
from . import perfil as mod_perfil
from .fuentes import NOMBRES

MAXIMO = 20_000_000
TEXTOS = ("titulo", "empresa", "ubicacion", "descripcion", "url", "url_externa", "email", "contrato", "salario", "experiencia", "publicada")


def exportar() -> str:
    foto = config.DATOS / "foto.jpg"
    ofertas = []
    for o in db.ofertas():
        if o["demo"]:
            continue
        doc, cand = db.documento(o["id"]), db.candidatura(o["id"])
        ofertas.append({**{c: o[c] for c in (*TEXTOS, "fuente", "externo_id", "remoto", "lat", "lon", "estado")},
                        "documento": doc and {c: doc[c] for c in ("cv", "carta", "origen")},
                        "candidatura": cand and {c: cand[c] for c in ("metodo", "simulada", "fecha", "carta", "notas")}})
    return json.dumps({"app": "rastreador-ofertas", "perfil": mod_perfil.leer(), "ajustes": db.leer_ajustes(),
                       "foto": base64.b64encode(foto.read_bytes()).decode() if foto.exists() else "", "ofertas": ofertas},
                      ensure_ascii=False)


def _ajustes(datos) -> dict:
    """Solo ajustes conocidos y del mismo tipo que los de serie."""
    salida = {}
    for clave, serie in db.AJUSTES.items():
        valor = datos.get(clave) if isinstance(datos, dict) else None
        if clave in ("base_lat", "base_lon"):
            bien = valor == "" or isinstance(valor, (int, float))
        elif clave == "terminos":
            bien = isinstance(valor, list) and all(isinstance(x, str) for x in valor)
        elif clave == "pesos":
            bien = isinstance(valor, dict) and set(valor) == set(serie) and all(type(x) is int and 0 <= x <= 100 for x in valor.values())
        elif clave == "modo":
            bien = valor in ("practicas", "empleo")
        else:
            bien = type(valor) is type(serie)
        if bien:
            salida[clave] = valor
    return salida


def importar(crudo: bytes) -> str:
    """Cambia el perfil y añade las ofertas que falten. Lanza ValueError si el archivo no sirve."""
    if len(crudo) > MAXIMO:
        raise ValueError("demasiado grande")
    datos = json.loads(crudo.decode("utf-8-sig"))
    if not isinstance(datos, dict) or "perfil" not in datos:  # también vale un archivo con solo el perfil
        mod_perfil.guardar(mod_perfil.importar(datos))
        db.borrar_demo()
        return "Perfil importado."
    perfil = mod_perfil.importar(datos["perfil"])
    foto = base64.b64decode(str(datos.get("foto") or ""), validate=True)
    mod_perfil.guardar(perfil)
    db.borrar_demo()
    if foto.startswith(b"\xff\xd8"):  # solo JPEG
        (config.DATOS / "foto.jpg").write_bytes(foto)
    db.guardar_ajustes(_ajustes(datos.get("ajustes")))
    nuevas = 0
    ofertas = datos.get("ofertas")
    # Al revés, para que las más recientes queden otra vez arriba.
    for o in reversed(ofertas if isinstance(ofertas, list) else []):
        if not isinstance(o, dict) or o.get("fuente") not in NOMBRES or not o.get("externo_id"):
            continue
        limpia = {c: str(o.get(c) or "") for c in (*TEXTOS, "externo_id")} | {"remoto": bool(o.get("remoto"))}
        limpia |= {c: o[c] for c in ("lat", "lon") if isinstance(o.get(c), (int, float))}
        resultado, ident = db.guardar_oferta(o["fuente"], limpia)
        if not ident:
            continue
        nuevas += resultado == "nueva"
        cand, doc = o.get("candidatura"), o.get("documento")
        if isinstance(doc, dict) and isinstance(doc.get("cv"), dict) and not db.documento(ident):
            db.guardar_documento(ident, doc["cv"], str(doc.get("carta") or ""), str(doc.get("origen") or "reglas"))
        if isinstance(cand, dict) and not db.candidatura(ident):
            db.restaurar_candidatura(ident, cand)
        # Lo que ya hayas marcado aquí se respeta.
        if o.get("estado") in db.ESTADOS and db.oferta(ident)["estado"] == "nueva":
            db.cambiar_oferta(ident, estado=o["estado"])
    return f"Datos importados: tu perfil y {nuevas} ofertas nuevas."
