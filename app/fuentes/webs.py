"""Webs de empleo que se pueden leer sin clave: Tecnoempleo, Infoempleo y Ticjob.

Se lee poco y despacio: solo listados públicos, con pausa entre páginas, y
siempre que el robots.txt de la web lo permita en ese momento. Si una web
bloquea la lectura, la app lo dice y no intenta saltárselo.
"""
import json
import re
import time
from urllib.parse import quote_plus, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .. import db
from ..distancia import MUNICIPIOS, buscar_municipio, km_oferta
from ..texto import normalizar
from .base import ErrorFuente, sin_html

AGENTE = "RastreadorOfertas/1.0 (uso personal)"
PAUSA = 1.5      # segundos entre páginas de la misma web
MAX_FICHAS = 20  # fichas completas que se abren por web en cada búsqueda


def permitida(robots: str, url: str) -> bool:
    """Aplica el robots.txt a una URL (reglas con * y $; gana la más larga)."""
    grupos, agentes, leyendo_reglas = {}, [], False
    for linea in robots.splitlines():
        campo, _, valor = linea.split("#")[0].partition(":")
        campo, valor = campo.strip().lower(), valor.strip()
        if campo == "user-agent":
            if leyendo_reglas:
                agentes, leyendo_reglas = [], False
            agentes.append(valor.lower())
            grupos.setdefault(valor.lower(), [])
        elif campo in ("allow", "disallow"):
            leyendo_reglas = True
            if valor:
                for a in agentes:
                    grupos[a].append((campo == "allow", valor))
    u = urlparse(url)
    ruta = (u.path or "/") + (f"?{u.query}" if u.query else "")
    mejor = (-1, True)
    for permite, regla in grupos.get("rastreadorofertas", grupos.get("*", [])):
        patron = re.escape(regla).replace(r"\*", ".*")
        patron = patron[:-2] + "$" if patron.endswith(r"\$") else patron
        if re.match(patron, ruta):
            mejor = max(mejor, (len(regla), permite))
    return mejor[1]


class Lector:
    """Descarga páginas de una web respetando sus límites."""
    def __init__(self, nombre: str, origen: str):
        self.nombre, self.origen, self.robots, self.ultima = nombre, origen, None, 0.0

    def _bajar(self, url: str) -> httpx.Response:
        time.sleep(max(0, self.ultima + PAUSA - time.monotonic()))
        try:
            return httpx.request("GET", url, timeout=25, follow_redirects=True, headers={"User-Agent": AGENTE})
        except httpx.HTTPError:
            raise ErrorFuente(f"No se puede conectar con {self.nombre}.") from None
        finally:
            self.ultima = time.monotonic()

    def leer(self, ruta: str) -> BeautifulSoup:
        url = urljoin(self.origen, ruta)
        if urlparse(url).hostname != urlparse(self.origen).hostname:
            raise ErrorFuente(f"Enlace extraño en {self.nombre}.")
        if self.robots is None:
            r = self._bajar(urljoin(self.origen, "/robots.txt"))
            if r.status_code >= 400 and r.status_code != 404:
                raise ErrorFuente(f"{self.nombre} no deja leer sus ofertas ahora mismo.")
            self.robots = r.text if r.status_code == 200 else ""
        if not permitida(self.robots, url):
            raise ErrorFuente(f"{self.nombre} ya no permite leer esa página. Usa sus alertas por email.")
        r = self._bajar(url)
        if r.status_code in (401, 403, 429):
            raise ErrorFuente(f"{self.nombre} ha bloqueado la lectura. Prueba más tarde o usa sus alertas por email.")
        if r.status_code >= 400:
            raise ErrorFuente(f"{self.nombre} ha devuelto un error {r.status_code}.")
        return BeautifulSoup(r.text, "html.parser")


def _texto(nodo, selector: str) -> str:
    hallado = nodo.select_one(selector)
    return re.sub(r"\s+", " ", hallado.get_text(" ")).strip() if hallado else ""


def _fecha(texto: str) -> str:
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", texto)
    return f"{m[3]}-{m[2]}-{m[1]}" if m else ""


def provincias(ajustes: dict) -> list[str]:
    """Provincias que tocan tu radio, empezando por la más cercana."""
    cerca = {}
    for nombre, (_, _, provincia) in MUNICIPIOS.items():
        km = km_oferta({"ubicacion": nombre}, ajustes)
        if km is not None and km <= ajustes["radio"]:
            cerca[provincia] = min(km, cerca.get(provincia, km))
    return sorted(cerca, key=cerca.get)[:5]


def ficha(sopa: BeautifulSoup) -> dict:
    """Datos que la propia web publica para buscadores (schema.org JobPosting)."""
    for guion in sopa.find_all("script", type="application/ld+json"):
        try:
            d = json.loads(guion.string or "", strict=False)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get("@type") != "JobPosting":
            continue
        lugar = d.get("jobLocation") or {}
        lugar = (lugar[0] if lugar else {}) if isinstance(lugar, list) else lugar
        direccion = lugar.get("address") or {}
        partes = [direccion.get("addressLocality"), direccion.get("addressRegion")] if isinstance(direccion, dict) else []
        exp = d.get("experienceRequirements")
        datos = {"descripcion": sin_html(d.get("description")), "publicada": str(d.get("datePosted") or "")[:10],
                 "ubicacion": ", ".join(dict.fromkeys(sin_html(p) for p in partes if p)),
                 "experiencia": exp if isinstance(exp, str) else "", "remoto": d.get("jobLocationType") == "TELECOMMUTE"}
        return {c: v for c, v in datos.items() if v}
    return {}


def _afinar_lugar(o: dict):
    """Muchas ofertas ponen la capital y el pueblo real solo sale en el texto."""
    m = re.search(r"(?:ubicad[oa]s?|situad[oa]s?|oficinas?|sede|centro de trabajo|presencial) en ([^.,;\n]{3,40})", o.get("descripcion", ""), re.I)
    real, puesto = buscar_municipio(m[1]) if m else None, buscar_municipio(o.get("ubicacion"))
    if real and puesto and real != puesto and MUNICIPIOS[puesto][2] == puesto == MUNICIPIOS[real][2]:
        o["ubicacion"] = f"{real}, {puesto}"


def _completar(lector: Lector, fuente: str, ofertas: dict) -> list[dict]:
    """Abre la ficha de las ofertas nuevas para tener la descripción entera."""
    abiertas = 0
    for o in ofertas.values():
        if abiertas < MAX_FICHAS and not db.existe(fuente, o["externo_id"]):
            abiertas += 1
            try:
                detalle = ficha(lector.leer(o["url"]))
            except ErrorFuente:
                abiertas = MAX_FICHAS  # no se insiste: se guardan con el resumen
                detalle = {}
            if o.get("remoto"):
                detalle.pop("ubicacion", None)
            o |= detalle
        _afinar_lugar(o)
    return list(ofertas.values())


def _comprobar(sopa: BeautifulSoup, ofertas: list, nombre: str):
    """Distingue «no hay ofertas» de «la web ha cambiado y ya no sé leerla»."""
    if not ofertas and not re.search(r"no (?:hay|se han encontrado|hemos encontrado|existen)|sin resultados|\b0 ofertas", normalizar(sopa.get_text(" "))):
        raise ErrorFuente(f"{nombre} ha cambiado su página y no encuentro las ofertas.")


# ---------- Tecnoempleo ----------
PROVINCIAS_TE = {
    "A Coruña": 231, "Alicante": 234, "Almería": 235, "Asturias": 236, "Badajoz": 238, "Barcelona": 240, "Bizkaia": 241,
    "Cádiz": 244, "Cantabria": 245, "Córdoba": 249, "Granada": 253, "Huelva": 255, "Jaén": 257, "Madrid": 263, "Málaga": 264,
    "Murcia": 266, "Navarra": 267, "Pontevedra": 270, "Salamanca": 271, "Sevilla": 274, "Toledo": 278, "Valencia": 279,
    "Valladolid": 280, "Zaragoza": 282}


def leer_tecnoempleo(sopa: BeautifulSoup) -> list[dict]:
    salida = []
    for a in sopa.select("h3 a[href*='/rf-']"):
        ident = re.search(r"/rf-([0-9a-z]{8,})", a["href"])
        caja = a.find_parent("div", class_="row")
        if not ident or not caja:
            continue
        linea, resumen = caja.select_one("span.d-lg-none"), caja.select_one("span.hidden-md-down")
        lugar = _texto(linea, "b") if linea else ""
        remoto = "100% remoto" in lugar
        empresa = a.find_parent("h3").find_next_sibling("a")
        salida.append({
            "externo_id": ident[1], "titulo": a.get_text(" ", strip=True), "url": urljoin("https://www.tecnoempleo.com", a["href"]),
            "empresa": empresa.get_text(" ", strip=True) if empresa else "", "ubicacion": "Teletrabajo" if remoto else lugar,
            "remoto": remoto, "descripcion": resumen.get_text("\n", strip=True) if resumen else "",
            "publicada": _fecha(linea.get_text(" ") if linea else "")})
    return salida


class Tecnoempleo:
    NOMBRE = "Tecnoempleo"

    @staticmethod
    def configurada() -> bool:
        return True

    @classmethod
    def buscar(cls, ajustes: dict) -> list[dict]:
        lector, ofertas = Lector(cls.NOMBRE, "https://www.tecnoempleo.com"), {}
        for i, provincia in enumerate(p for p in provincias(ajustes) if p in PROVINCIAS_TE):
            sopa = lector.leer(f"/ofertas-trabajo/?te=&pr={PROVINCIAS_TE[provincia]}")
            leidas = leer_tecnoempleo(sopa)
            if not i:
                _comprobar(sopa, leidas, cls.NOMBRE)
            ofertas |= {o["externo_id"]: o for o in leidas if ajustes["teletrabajo"] or not o["remoto"]}
        if ajustes["teletrabajo"]:
            for palabra in ("soporte", "sistemas"):
                leidas = leer_tecnoempleo(lector.leer(f"/ofertas-trabajo/?te={palabra}+remoto"))
                ofertas |= {o["externo_id"]: o for o in leidas if o["remoto"]}
        return _completar(lector, "tecnoempleo", ofertas)


# ---------- Infoempleo ----------
AREAS_IE = ("tecnologia-e-informatica", "telecomunicaciones")


def leer_infoempleo(sopa: BeautifulSoup) -> list[dict]:
    salida = []
    for caja in sopa.select("li.job-offer-card"):
        a = caja.select_one("h2 a[href*='/ofertasdetrabajo/']")
        ident = re.search(r"/(\d{5,})/?$", a["href"]) if a else None
        if not ident:
            continue
        salida.append({
            "externo_id": ident[1], "titulo": a.get_text(" ", strip=True), "url": urljoin("https://www.infoempleo.com", a["href"]),
            "empresa": _texto(caja, ".company-name"), "ubicacion": _texto(caja, ".offer-location")[:120],
            "contrato": _texto(caja, ".offer-contract-fact > span"), "experiencia": _texto(caja, ".offer-experience-fact > span"),
            "descripcion": _texto(caja, ".offer-description")})
    return salida


def _es_remota(o: dict) -> bool:
    return bool(re.search(r"remot|teletrabajo", normalizar(o["titulo"])))


def _en_zona(o: dict, cerca: list[str]) -> bool:
    municipio, lugar = buscar_municipio(o["ubicacion"]), normalizar(o["ubicacion"])
    return bool(municipio and MUNICIPIOS[municipio][2] in cerca) or any(normalizar(p) in lugar for p in cerca)


class Infoempleo:
    NOMBRE = "Infoempleo"

    @staticmethod
    def configurada() -> bool:
        return True

    @classmethod
    def buscar(cls, ajustes: dict) -> list[dict]:
        lector, ofertas, cerca = Lector(cls.NOMBRE, "https://www.infoempleo.com"), {}, provincias(ajustes)
        for provincia in cerca:
            slug = {"Bizkaia": "vizcaya", "A Coruña": "a-corunna"}.get(provincia) or normalizar(provincia).replace(" ", "-")
            for area in AREAS_IE:
                ofertas |= {o["externo_id"]: o for o in leer_infoempleo(lector.leer(f"/trabajo/en_{slug}/area-de-empresa_{area}/"))}
        nacionales = []
        if ajustes["teletrabajo"]:
            sopa = lector.leer("/trabajo/area-de-empresa_tecnologia-e-informatica/")
            leidas = leer_infoempleo(sopa)
            _comprobar(sopa, leidas, cls.NOMBRE)
            nacionales += [o | {"remoto": True} for o in leidas if _es_remota(o)]
        if ajustes["practicas"]:
            for o in leer_infoempleo(lector.leer("/primer-empleo/area-de-empresa_tecnologia-e-informatica/")):
                municipio = buscar_municipio(o["ubicacion"])
                if _es_remota(o) or (municipio and MUNICIPIOS[municipio][2] in cerca):
                    nacionales.append(o)
        ofertas |= {o["externo_id"]: o for o in nacionales}
        # Al abrir la ficha se sabe el lugar real: fuera lo que está en otro país o provincia.
        return [o for o in _completar(lector, "infoempleo", ofertas) if _es_remota(o) or _en_zona(o, cerca)]


# ---------- Ticjob ----------
ANDALUCIA = {"Almería", "Cádiz", "Córdoba", "Granada", "Huelva", "Jaén", "Málaga", "Sevilla"}


def leer_ticjob(sopa: BeautifulSoup) -> list[dict]:
    salida = []
    for caja in sopa.select(".job-card[data-url]"):
        ident, descripcion = re.search(r"/(\d+)$", caja["data-url"]), caja.select_one(".job-description")
        if not ident:
            continue
        lugar = _texto(caja, ".location-field")
        remoto = normalizar(lugar) == "remoto"
        salida.append({
            "externo_id": ident[1], "titulo": _texto(caja, ".job-title"), "url": urljoin("https://ticjob.es", caja["data-url"]),
            "empresa": _texto(caja, ".job-card-label-header h3"), "ubicacion": "Teletrabajo" if remoto else lugar, "remoto": remoto,
            "descripcion": sin_html(descripcion.get_text("\n")) if descripcion else "", "publicada": _fecha(_texto(caja, ".date-field"))})
    return salida


class Ticjob:
    NOMBRE = "Ticjob"

    @staticmethod
    def configurada() -> bool:
        return True

    @classmethod
    def buscar(cls, ajustes: dict) -> list[dict]:
        lector, ofertas, cerca = Lector(cls.NOMBRE, "https://ticjob.es"), {}, set(provincias(ajustes))
        for i, termino in enumerate(ajustes["terminos"][:8]):
            sopa = lector.leer(f"/esp/busqueda?keywords={quote_plus(termino)}&keywordOptions=AND")
            leidas = leer_ticjob(sopa)
            if not i:
                _comprobar(sopa, leidas, cls.NOMBRE)
            for o in leidas:
                municipio = buscar_municipio(o["ubicacion"])
                # Ticjob a veces solo dice la comunidad autónoma.
                zona = MUNICIPIOS[municipio][2] in cerca if municipio else "andaluc" in normalizar(o["ubicacion"]) and bool(cerca & ANDALUCIA)
                if (o["remoto"] and ajustes["teletrabajo"]) or zona:
                    ofertas[o["externo_id"]] = o
        return list(ofertas.values())
