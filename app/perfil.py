"""Tus datos. Se guardan en datos/perfil.json, solo en este PC."""
import json

from . import config

VACIO = {
    "nombre": "", "telefono": "", "email": "", "ciudad": "", "enlaces": [], "titulacion": "", "asir_terminado": False,
    "conocimientos": [], "experiencia": [], "formacion": [], "cursos": [], "idiomas": [], "respuestas": [],
}


def leer() -> dict:
    archivo = config.DATOS / "perfil.json"
    guardado = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else {}
    return {**json.loads(json.dumps(VACIO)), **guardado}


EJEMPLO = {
    "ejemplo": True, "nombre": "Ana Ejemplo", "telefono": "600 000 000", "email": "ana@example.com", "ciudad": "Sanlúcar de Barrameda, Cádiz",
    "enlaces": ["github.com/ana-ejemplo"], "titulacion": "Administración de Sistemas Informáticos en Red (ASIR)", "asir_terminado": False,
    "conocimientos": [{"grupo": "Sistemas", "items": ["Linux", "Windows", "VirtualBox"]}, {"grupo": "Redes", "items": ["VLAN", "DHCP", "DNS"]},
                      {"grupo": "Desarrollo", "items": ["HTML", "SQL", "Git"]}],
    "experiencia": [{"puesto": "Dependienta", "empresa": "Tienda de informática (ejemplo)", "fechas": "2024 - 2026",
                     "puntos": ["Atención al cliente y resolución de incidencias.", "Montaje y diagnóstico de equipos."]}],
    "formacion": [{"titulo": "CFGS ASIR", "centro": "Instituto de ejemplo", "fechas": "2026 - 2028"}],
    "idiomas": ["Español nativo", "Inglés B1"], "respuestas": [{"pregunta": "¿Tienes carnet y coche?", "respuesta": "Sí, carnet B"}],
}


def importar(datos) -> dict:
    """Comprueba un perfil exportado y se queda solo con lo conocido. Lanza ValueError si no sirve."""
    if not isinstance(datos, dict) or not str(datos.get("nombre") or "").strip():
        raise ValueError("no es un perfil")

    def lista(valor):
        return valor if isinstance(valor, list) else []

    def filas(clave, campos):
        return [{c: str(x.get(c) or "") for c in campos} for x in lista(datos.get(clave)) if isinstance(x, dict)]

    def textos(valor):
        return [str(x) for x in lista(valor) if isinstance(x, (str, int, float))]

    return {
        **{c: str(datos.get(c) or "") for c in ("nombre", "telefono", "email", "ciudad", "titulacion")},
        "asir_terminado": datos.get("asir_terminado") is True, "enlaces": textos(datos.get("enlaces")), "idiomas": textos(datos.get("idiomas")),
        "conocimientos": [{"grupo": str(g.get("grupo") or "Otros"), "items": textos(g.get("items"))}
                          for g in lista(datos.get("conocimientos")) if isinstance(g, dict)],
        "experiencia": [{**{c: str(e.get(c) or "") for c in ("puesto", "empresa", "fechas")}, "puntos": textos(e.get("puntos"))}
                        for e in lista(datos.get("experiencia")) if isinstance(e, dict)],
        "formacion": filas("formacion", ("titulo", "centro", "fechas")), "respuestas": filas("respuestas", ("pregunta", "respuesta")),
        "cursos": [{"nombre": str(c.get("nombre") or ""), "terminado": c.get("terminado") is True}
                   for c in lista(datos.get("cursos")) if isinstance(c, dict)]}


def guardar(perfil: dict):
    config.DATOS.mkdir(parents=True, exist_ok=True)
    (config.DATOS / "perfil.json").write_text(json.dumps(perfil, ensure_ascii=False, indent=2), encoding="utf-8")
