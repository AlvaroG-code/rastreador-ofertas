"""Cómo se aplica a cada oferta. Con el modo prueba activado no sale nada del PC."""
from datetime import datetime

from . import config, db
from .cv import crear_pdf, nombre_pdf
from .fuentes import correo, infojobs


def metodo(o: dict) -> str:
    """'infojobs' (la app te inscribe), 'email' (borrador) o 'asistido' (último clic tuyo)."""
    if o["fuente"] == "infojobs" and not o["url_externa"] and infojobs.conectada():
        return "infojobs"
    if o["email"] and correo.configurada():
        return "email"
    return "asistido"


def es_simulacro(o: dict, ajustes: dict) -> bool:
    return bool(ajustes["modo_prueba"] or o["demo"])


def registrar(o: dict, doc: dict, perfil: dict, ajustes: dict, via: str, pdf: bytes | None = None) -> None:
    """Guarda la copia exacta del CV y apunta la candidatura."""
    pdf = pdf or crear_pdf(doc["cv"], perfil, ajustes["con_foto"])
    carpeta = config.DATOS / "enviados"
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / f"{o['id']}_{datetime.now():%Y%m%d_%H%M%S}_{nombre_pdf(perfil, o)}"
    archivo.write_bytes(pdf)
    db.guardar_candidatura(o["id"], via, es_simulacro(o, ajustes), archivo.name, doc["carta"])


def aplicar_infojobs(o: dict, doc: dict, perfil: dict, ajustes: dict, cerradas: list, abiertas: list) -> str:
    # El PDF se crea antes de enviar: si falla, no queda una inscripción sin apuntar.
    pdf, simulacro = crear_pdf(doc["cv"], perfil, ajustes["con_foto"]), es_simulacro(o, ajustes)
    if not simulacro:
        infojobs.inscribir(o["externo_id"], doc["carta"], cerradas, abiertas)
    registrar(o, doc, perfil, ajustes, "infojobs", pdf)
    return "Simulacro guardado. No se ha enviado nada a InfoJobs." if simulacro else "Inscripción enviada a InfoJobs."


def crear_borrador(o: dict, doc: dict, perfil: dict, ajustes: dict) -> str:
    if es_simulacro(o, ajustes):
        registrar(o, doc, perfil, ajustes, "email")
        return "Simulacro guardado. No se ha creado ningún borrador."
    pdf = crear_pdf(doc["cv"], perfil, ajustes["con_foto"])
    correo.crear_borrador(o["email"], f"Candidatura: {o['titulo']}", doc["carta"], pdf, nombre_pdf(perfil, o))
    return "Borrador creado en tu Gmail. Revísalo, envíalo y luego pulsa «Ya he aplicado»."
