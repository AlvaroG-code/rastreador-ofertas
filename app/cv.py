"""Crea el CV y la carta para cada oferta usando solo datos de tu perfil."""
import base64
import re

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import config
from .puntuacion import conocimientos_perfil, detectar, es_practicas, texto_oferta
from .texto import normalizar

_plantillas = Environment(loader=FileSystemLoader(config.RAIZ / "app" / "templates"),
                          autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)


def enfoque(o: dict, tengo: set[str]) -> str:
    """Área que se destaca. Solo nombra redes o bases de datos si están en tu perfil."""
    titulo = normalizar(o["titulo"])
    if re.search(r"soporte|help ?desk|service ?desk|\bcau\b|microinform", titulo):
        return "Soporte IT y atención a usuarios"
    if "Redes" in tengo and re.search(r"\bredes\b|telecom|\bnoc\b", titulo):
        return "Redes y sistemas"
    if {"HTML", "SQL"} <= tengo and re.search(r"web|programador|desarrollador", titulo):
        return "Web, bases de datos y sistemas"
    return "Sistemas, redes y soporte IT" if "Redes" in tengo else "Sistemas y soporte IT"


def lista(palabras: list[str]) -> str:
    return palabras[0] if len(palabras) == 1 else ", ".join(palabras[:-1]) + " y " + palabras[-1] if palabras else ""


def crear_basico(perfil: dict, o: dict) -> tuple[dict, str]:
    """Versión sin IA: elige y ordena tus datos según lo que pide la oferta."""
    pedidos, tengo = detectar(texto_oferta(o)), conocimientos_perfil(perfil)
    comunes = [c for c in pedidos if c in tengo]
    practicas, terminado = es_practicas(o), perfil["asir_terminado"]

    def relevancia(texto):
        return -len(set(detectar(texto)) & set(comunes))

    grupos = [{"grupo": g["grupo"], "items": sorted(g["items"], key=relevancia)}
              for g in sorted(perfil["conocimientos"], key=lambda g: relevancia(" . ".join([g["grupo"], *g["items"]])))]
    incidencias = any("Gestión de incidencias" in detectar(p) for e in perfil["experiencia"] for p in e["puntos"])
    quien = "Técnico Superior en ASIR" if terminado else "Estudiante de ASIR"
    area = enfoque(o, tengo)
    nucleo = [c.lower() if c in ("Redes", "Virtualización", "Hardware") else c for c in comunes
              if c != "Gestión de incidencias" and not (c == "SQL" and "MySQL" in comunes)][:5]

    frases = [f"{quien}, con interés en {area[0].lower() + area[1:]}."]
    if nucleo:
        frases.append(f"{'Tengo formación' if terminado else 'Me estoy formando y practico'} con {lista(nucleo)}.")
    if incidencias:
        frases.append("Aporto experiencia real en el diagnóstico, la resolución y la documentación de incidencias.")
    if practicas:
        frases.append("Busco empresa para mis prácticas.")

    cv = {"titular": f"{quien} | {area}", "resumen": " ".join(frases), "conocimientos": grupos,
          "experiencia": [{**e, "puntos": sorted(e["puntos"], key=relevancia)} for e in perfil["experiencia"]],
          "formacion": perfil["formacion"], "cursos": [c["nombre"] for c in perfil["cursos"] if c["terminado"]],
          "idiomas": perfil["idiomas"]}

    estudios = perfil["titulacion"] or "ASIR"
    parrafos = [f"Hola:\n\nMe interesa {'la plaza de prácticas' if practicas else 'el puesto'} de «{o['titulo']}»"
                f"{' en ' + o['empresa'] if o.get('empresa') else ''}."
                f" {'He terminado' if terminado else 'Estoy estudiando'} {estudios}."]
    if nucleo:
        parrafos.append(f"De lo que pedís, ya trabajo con {lista(nucleo)}{'' if terminado else ' en el ciclo'}.")
    if incidencias:
        trabajo = next(e for e in perfil["experiencia"] if any("Gestión de incidencias" in detectar(p) for p in e["puntos"]))
        parrafos.append(f"Además, en {trabajo['empresa'].split('(')[0].split(',')[0].strip()} ({trabajo['fechas']}) me he dedicado a "
                        "diagnosticar, resolver y documentar incidencias en tiempo real, siguiendo procedimientos y con prioridades claras. "
                        "Es una forma de trabajar que encaja bien en un equipo técnico.")
    parrafos.append("Aprendo rápido y tengo ganas de seguir creciendo en sistemas. Me encantaría poder contároslo en una entrevista.")
    parrafos.append(f"Un saludo,\n{perfil['nombre']}")
    return cv, "\n\n".join(parrafos)


def texto_cv(cv: dict) -> str:
    partes = [cv["titular"], cv["resumen"], *cv["cursos"]]
    partes += [x for g in cv["conocimientos"] for x in (g["grupo"], *g["items"])]
    partes += [p for e in cv["experiencia"] for p in e["puntos"]]
    return " . ".join(partes)


def no_demostrados(texto: str, perfil: dict) -> list[str]:
    """Conocimientos que aparecen en el texto y no están en tu perfil."""
    tengo = conocimientos_perfil(perfil)
    return [c for c in detectar(texto) if c not in tengo]


def html_cv(cv: dict, perfil: dict, con_foto: bool) -> str:
    foto, archivo = "", config.DATOS / "foto.jpg"
    if con_foto and archivo.exists():
        foto = "data:image/jpeg;base64," + base64.b64encode(archivo.read_bytes()).decode()
    return _plantillas.get_template("cv.html").render(cv=cv, p=perfil, foto=foto)


def crear_pdf(cv: dict, perfil: dict, con_foto: bool = True) -> bytes:
    """Convierte el CV en un PDF de una página con texto seleccionable."""
    if config.WEB:  # ahí el PDF lo hace el propio navegador, al imprimir esta página
        return html_cv(cv, perfil, con_foto).encode()
    from playwright.sync_api import Error, sync_playwright
    try:
        return _imprimir(html_cv(cv, perfil, con_foto), sync_playwright, Error)
    except Error as e:
        raise RuntimeError("No se ha podido crear el PDF. Prueba otra vez.") from e


def _imprimir(html: str, sync_playwright, Error) -> bytes:
    with sync_playwright() as pw:
        navegador = None
        for canal in ("chrome", "msedge", None):
            try:
                navegador = pw.chromium.launch(channel=canal)
                break
            except Error:
                continue
        if not navegador:
            raise RuntimeError("No encuentro Chrome ni Edge para crear el PDF.")
        try:
            pagina = navegador.new_page(viewport={"width": 794, "height": 1123})
            pagina.set_content(html, wait_until="load")
            alto = pagina.evaluate("document.querySelector('main').getBoundingClientRect().bottom")
            # Si no cabe en un A4 se reduce un poco, hasta un mínimo legible.
            escala = max(0.72, min(1, 1118 / alto))
            return pagina.pdf(format="A4", print_background=True, scale=escala, tagged=True,
                              margin=dict(top="0", bottom="0", left="0", right="0"))
        finally:
            navegador.close()


def nombre_pdf(perfil: dict, o: dict) -> str:
    limpio = normalizar(f"{perfil['nombre']} {o.get('empresa') or o['titulo']}")
    return "CV_" + re.sub(r"[^a-z0-9]+", "_", limpio).strip("_")[:70] + ".pdf"
