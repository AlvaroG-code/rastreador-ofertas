"""Adzuna: agregador con API gratuita para uso personal."""
from .. import config
from .base import ErrorFuente, pedir, sin_html

NOMBRE = "Adzuna"


def configurada() -> bool:
    return bool(config.clave("ADZUNA_APP_ID") and config.clave("ADZUNA_APP_KEY"))


def _convertir(o: dict) -> dict:
    lugar = o.get("location") or {}
    salario = ""
    if o.get("salary_min") and str(o.get("salary_is_predicted")) != "1":
        salario = f"{o['salary_min']:,.0f} - {o.get('salary_max') or o['salary_min']:,.0f} €/año".replace(",", ".")
    return {"externo_id": o["id"], "titulo": sin_html(o.get("title")), "empresa": (o.get("company") or {}).get("display_name", ""),
            "ubicacion": lugar.get("display_name", ""), "descripcion": sin_html(o.get("description")), "url": o.get("redirect_url"),
            "contrato": {"permanent": "Indefinido", "contract": "Temporal"}.get(o.get("contract_type"), ""),
            "salario": salario, "publicada": (o.get("created") or "")[:10], "lat": o.get("latitude"), "lon": o.get("longitude")}


def buscar(ajustes: dict) -> list[dict]:
    comunes = {"app_id": config.clave("ADZUNA_APP_ID"), "app_key": config.clave("ADZUNA_APP_KEY"),
               "results_per_page": 50, "max_days_old": 15, "sort_by": "date", "content-type": "application/json"}
    salida, errores = {}, []
    for termino in ajustes["terminos"][:8]:
        consultas = [{"what": termino, "where": ajustes["base"], "distance": ajustes["radio"]}]
        if ajustes["teletrabajo"]:
            consultas.append({"what": f"{termino} teletrabajo"})
        for extra in consultas:
            try:
                datos = pedir("GET", "https://api.adzuna.com/v1/api/jobs/es/search/1", NOMBRE, params={**comunes, **extra})
            except ErrorFuente as e:
                errores.append(e)
                continue
            for o in datos.get("results") or []:
                salida[str(o["id"])] = _convertir(o)
    if errores and not salida:
        raise errores[0]
    return list(salida.values())
