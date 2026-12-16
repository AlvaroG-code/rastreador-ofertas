"""Lee las alertas de empleo que los portales mandan a tu Gmail.

Solo abre la etiqueta que indiques y en modo lectura: no marca, mueve ni borra
nada. La app nunca entra en LinkedIn ni en Indeed.
"""
import email
import hashlib
import imaplib
import re
from datetime import date, timedelta
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup

from .. import config
from ..distancia import buscar_municipio
from ..texto import normalizar, url_segura
from .base import ErrorFuente

NOMBRE = "Alertas por email"
DIAS = 15
# portal: (dominio, patrón que identifica un enlace de oferta)
PORTALES = {
    "linkedin": ("linkedin.com", r"/jobs/view/(?:[^/?]*-)?(\d{6,})"),
    "indeed": ("indeed.com", r"[?&]jk=([0-9a-f]{8,})|/(?:rc|pagead)/clk|/viewjob"),
    "infojobs": ("infojobs.net", r"/of-i([0-9a-f]{20,})"),
    "tecnoempleo": ("tecnoempleo.com", r"/rf-([0-9a-z]{8,})"),
}
BOTONES = re.compile(r"^(?:ver|solicitar|inscrib|aplicar|postul|apply|view|see|mas info|leer mas|guardar|consultar|"
                     r"solicitud sencilla|easily apply|quiero)\b")


def configurada() -> bool:
    return bool(config.clave("GMAIL_USUARIO") and config.clave("GMAIL_CLAVE_APP"))


def _es_de(host: str, dominio: str) -> bool:
    return host == dominio or host.endswith("." + dominio)


def _clasificar(url: str) -> tuple[str, str, str] | None:
    """(portal, id, enlace limpio) si la URL es de una oferta conocida."""
    url = url_segura(url)
    if not url:
        return None
    u = urlparse(url)
    for portal, (dominio, patron) in PORTALES.items():
        if not _es_de((u.hostname or "").lower(), dominio):
            continue
        m = re.search(patron, url, re.I)
        if not m:
            return None
        ident = m.group(1) if m.lastindex else None
        if portal == "linkedin":
            return portal, ident, f"https://www.linkedin.com/jobs/view/{ident}/"
        if portal == "indeed" and ident:
            return portal, ident, f"https://es.indeed.com/viewjob?jk={ident}"
        if not ident:
            ident = (parse_qs(u.query).get("jk") or [hashlib.sha1(url.encode()).hexdigest()[:20]])[0]
        return portal, ident, url if portal == "indeed" else url.split("?")[0]
    return None


def _ficha(enlace) -> list[str]:
    """Textos de la tarjeta de la oferta: sube por el HTML sin mezclar ofertas."""
    mejor, nodo = [], enlace
    propio = _clasificar(enlace["href"])[1]
    for _ in range(9):
        nodo = nodo.parent
        if nodo is None or nodo.name in ("body", "html", "[document]"):
            break
        ids = {c[1] for a in nodo.find_all("a", href=True) if (c := _clasificar(a["href"]))}
        if ids - {propio}:
            break
        mejor = [re.sub(r"\s+", " ", x).strip() for x in nodo.stripped_strings]
    return [x for x in mejor if x]


def extraer(html: str, fecha: str = "") -> list[tuple[str, dict]]:
    """Ofertas que hay dentro del HTML de un correo: [(portal, oferta)]."""
    sopa, ofertas = BeautifulSoup(html, "html.parser"), {}
    for etiqueta in sopa(["style", "script", "head"]):
        etiqueta.decompose()
    for a in sopa.find_all("a", href=True):
        c = _clasificar(a["href"])
        if not c:
            continue
        portal, ident, url = c
        texto = re.sub(r"\s+", " ", a.get_text(" ")).strip()
        textos = _ficha(a)
        actual = ofertas.setdefault((portal, ident), {"url": url, "titulo": "", "textos": []})
        if len(textos) > len(actual["textos"]):
            actual["textos"] = textos
        if texto and not actual["titulo"] and not BOTONES.match(normalizar(texto)) and len(texto) > 4:
            # Si toda la tarjeta es un enlace, el título es solo la primera línea.
            lineas = [x for x in (re.sub(r"\s+", " ", s).strip() for s in a.stripped_strings) if x]
            actual["titulo"] = lineas[0] if lineas else texto
    salida = []
    for (portal, ident), o in ofertas.items():
        if not o["titulo"]:
            continue
        resto = [x for x in o["textos"] if x != o["titulo"] and not BOTONES.match(normalizar(x)) and x not in "·|-"]
        empresa = ubicacion = ""
        if resto:
            # LinkedIn escribe "Empresa · Ciudad"; los demás, en líneas separadas.
            trozos = [t.strip() for t in re.split(r"\s[·|]\s", resto[0]) if t.strip()] + resto[1:]
            lugar = next((t for t in trozos[:5] if buscar_municipio(t) or re.search(r"remoto|teletrabajo|provincia", normalizar(t))), "")
            empresa = next((t for t in trozos[:3] if t != lugar and len(t) < 80), "")
            ubicacion = lugar if len(lugar) < 120 else ""
            if portal == "linkedin" and " · " in resto[0]:  # aquí el lugar es siempre lo último
                empresa, ubicacion = (x.strip()[:120] for x in resto[0].rsplit(" · ", 1))
        salida.append((portal, {
            "externo_id": ident, "titulo": o["titulo"], "empresa": empresa, "ubicacion": ubicacion, "url": o["url"],
            "descripcion": "\n".join(resto)[:1500], "publicada": fecha,
            "remoto": portal == "linkedin" and "(en remoto)" in normalizar(ubicacion)}))
    return salida


def _abrir():
    try:
        con = imaplib.IMAP4_SSL("imap.gmail.com", timeout=30)
        con.login(config.clave("GMAIL_USUARIO"), config.clave("GMAIL_CLAVE_APP").replace(" ", ""))
        return con
    except imaplib.IMAP4.error:
        raise ErrorFuente("Gmail no acepta la clave. Tiene que ser una contraseña de aplicación.") from None
    except OSError:
        raise ErrorFuente("No se puede conectar con Gmail.") from None


def _utf7(nombre: str) -> str:
    """Los nombres de carpeta con tildes usan una codificación propia en IMAP."""
    import base64
    return re.sub(r"[^\x20-\x7e]+", lambda m: "&" + base64.b64encode(m.group().encode("utf-16-be")).decode()
                  .rstrip("=").replace("/", ",") + "-", nombre.replace("&", "&-"))


def buscar(ajustes: dict) -> list[tuple[str, dict]]:
    etiqueta, con = config.clave("GMAIL_ETIQUETA", "Ofertas"), _abrir()
    try:
        carpeta = _utf7(etiqueta).replace("\\", "").replace('"', "")
        if con.select(f'"{carpeta}"', readonly=True)[0] != "OK":
            raise ErrorFuente(f"No existe la etiqueta «{etiqueta}» en tu Gmail.")
        meses = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
        desde = date.today() - timedelta(days=DIAS)
        _, datos = con.search(None, "SINCE", f"{desde.day:02d}-{meses[desde.month - 1]}-{desde.year}")
        salida, sin_reconocer = [], 0
        for numero in (datos[0] or b"").split()[-80:]:
            _, partes = con.fetch(numero, "(BODY.PEEK[])")
            crudo = next((p[1] for p in partes if isinstance(p, tuple)), None)
            if not crudo:
                continue
            mensaje = email.message_from_bytes(crudo)
            try:
                fecha = parsedate_to_datetime(mensaje["Date"]).date().isoformat()
            except (TypeError, ValueError):
                fecha = ""
            halladas = []
            for parte in mensaje.walk():
                if parte.get_content_type() == "text/html":
                    html = (parte.get_payload(decode=True) or b"").decode(parte.get_content_charset() or "utf-8", "replace")
                    halladas += extraer(html, fecha)
            sin_reconocer += not halladas
            salida += halladas
    except imaplib.IMAP4.error:
        raise ErrorFuente("Gmail ha cortado la conexión. Prueba otra vez.") from None
    finally:
        try:
            con.logout()
        except (imaplib.IMAP4.error, OSError):
            pass
    if sin_reconocer and not salida:
        raise ErrorFuente(f"Hay {sin_reconocer} correos en «{etiqueta}», pero no reconozco ofertas en ellos.")
    return salida


def crear_borrador(destino: str, asunto: str, cuerpo: str, pdf: bytes, nombre: str):
    """Deja un borrador en Gmail con el CV adjunto. No envía nada."""
    m = EmailMessage()
    m["To"], m["From"] = destino, config.clave("GMAIL_USUARIO")
    m["Subject"] = re.sub(r"\s+", " ", asunto)
    m.set_content(cuerpo)
    m.add_attachment(pdf, maintype="application", subtype="pdf", filename=nombre)
    con = _abrir()
    try:
        # El nombre de la carpeta depende del idioma; se busca por su marca.
        for linea in con.list()[1]:
            hallada = re.search(rb'\\Drafts\b.*?\) "[^"]*" (.+)$', linea or b"")
            if hallada:
                estado, _ = con.append(hallada.group(1).decode(), r"(\Draft)", None, m.as_bytes())
                if estado == "OK":
                    return
        raise ErrorFuente("No encuentro la carpeta de borradores de Gmail.")
    except imaplib.IMAP4.error:
        raise ErrorFuente("Gmail no ha dejado crear el borrador.") from None
    finally:
        try:
            con.logout()
        except (imaplib.IMAP4.error, OSError):
            pass
