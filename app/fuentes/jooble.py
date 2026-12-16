"""Jooble: agregador con API gratuita (100 consultas al día por clave)."""
from .. import config
from .base import pedir, sin_html

NOMBRE = "Jooble"
RADIOS = (0, 4, 8, 16, 26, 40, 80)  # los únicos que admite


def configurada() -> bool:
    return bool(config.clave("JOOBLE_API_KEY"))


def buscar(ajustes: dict) -> list[dict]:
    radio = next((r for r in RADIOS if r >= ajustes["radio"]), 80)
    salida = {}
    for termino in ajustes["terminos"][:8]:
        consultas = [{"keywords": termino, "location": ajustes["base"], "radius": str(radio)}]
        if ajustes["teletrabajo"]:
            consultas.append({"keywords": f"{termino} teletrabajo", "location": "España"})
        for cuerpo in consultas:
            datos = pedir("POST", f"https://es.jooble.org/api/{config.clave('JOOBLE_API_KEY')}", NOMBRE, json=cuerpo)
            for o in datos.get("jobs") or []:
                salida[str(o["id"])] = {
                    "externo_id": o["id"], "titulo": sin_html(o.get("title")), "empresa": o.get("company") or "",
                    "ubicacion": o.get("location") or "", "descripcion": sin_html(o.get("snippet")), "url": o.get("link"),
                    "salario": o.get("salary") or "", "contrato": o.get("type") or "", "publicada": (o.get("updated") or "")[:10]}
    return list(salida.values())
