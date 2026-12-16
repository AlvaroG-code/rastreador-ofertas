"""Piezas comunes a todos los portales."""
import re

import httpx


class ErrorFuente(Exception):
    """Error que se puede enseñar al usuario (nunca incluye claves)."""


def pedir(metodo: str, url: str, portal: str, **opciones):
    """Petición HTTP con mensajes claros. La URL no se muestra porque puede llevar la clave."""
    try:
        r = httpx.request(metodo, url, timeout=25, **opciones)
    except httpx.HTTPError:
        raise ErrorFuente(f"No se puede conectar con {portal}.") from None
    if r.status_code in (401, 403):
        raise ErrorFuente(f"{portal} no acepta la clave. Revisa el archivo .env.")
    if r.status_code == 429:
        raise ErrorFuente(f"Has llegado al límite de consultas de {portal}. Prueba mañana.")
    if r.status_code >= 400:
        detalle = ""
        try:
            datos = r.json()
            detalle = datos.get("error_description") or datos.get("error") or datos.get("display") or ""
        except (ValueError, AttributeError):
            pass
        raise ErrorFuente(f"{portal} ha devuelto un error {r.status_code}. {str(detalle)[:200]}".strip())
    try:
        return r.json() if r.content else {}
    except ValueError:
        raise ErrorFuente(f"{portal} ha respondido algo que no se entiende.") from None


def sin_html(texto: str) -> str:
    from bs4 import BeautifulSoup
    texto = str(texto or "")
    if re.search(r"<\w+[^>]*>|&\w+;", texto):
        texto = BeautifulSoup(texto, "html.parser").get_text("\n")
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\xa0]+", " ", texto)).strip()
