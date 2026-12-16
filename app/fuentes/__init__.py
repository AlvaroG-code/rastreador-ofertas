"""Portales. Para añadir uno: un archivo con NOMBRE, configurada() y buscar()."""
from concurrent.futures import ThreadPoolExecutor

from .. import db
from . import adzuna, correo, infojobs, jooble
from .base import ErrorFuente
from .webs import Infoempleo, Tecnoempleo, Ticjob

# Por orden de prioridad inicial.
NOMBRES = {"infojobs": "InfoJobs", "linkedin": "LinkedIn", "tecnoempleo": "Tecnoempleo", "indeed": "Indeed",
           "infoempleo": "Infoempleo", "ticjob": "Ticjob", "adzuna": "Adzuna", "jooble": "Jooble", "manual": "Añadida a mano", "demo": "Ejemplo"}
CONECTORES = {"infojobs": infojobs, "correo": correo, "tecnoempleo": Tecnoempleo, "infoempleo": Infoempleo, "ticjob": Ticjob,
              "adzuna": adzuna, "jooble": jooble}


def buscar_todo(ajustes: dict) -> list[dict]:
    """Consulta los portales configurados. Si uno falla, los demás siguen."""
    activos = {c: x for c, x in CONECTORES.items() if x.configurada()}
    if not activos:
        return []
    informe = []
    # A la vez entre portales; dentro de cada uno se va despacio.
    with ThreadPoolExecutor(len(activos)) as hilos:
        tareas = {c: hilos.submit(x.buscar, ajustes) for c, x in activos.items()}
    for clave, conector in activos.items():
        cuenta = {"nueva": 0, "duplicada": 0, "repetida": 0}
        try:
            for x in tareas[clave].result():
                fuente, oferta = x if isinstance(x, tuple) else (clave, x)
                cuenta[db.guardar_oferta(fuente, oferta)[0]] += 1
            informe.append({"nombre": conector.NOMBRE, "error": "", **cuenta})
        except ErrorFuente as e:
            informe.append({"nombre": conector.NOMBRE, "error": str(e), **cuenta})
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            informe.append({"nombre": conector.NOMBRE, "error": f"La respuesta ha cambiado de formato ({type(e).__name__}).", **cuenta})
    return informe
