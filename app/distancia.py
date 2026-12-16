"""Kilómetros aproximados por carretera entre municipios.

No es un GPS: se calcula la línea recta y se corrige. Lo importante es el
Guadalquivir: entre Sanlúcar y Sevilla no hay puentes, así que para ir a
Huelva hay que pasar por Sevilla.
"""
import math
import re

from .texto import normalizar

# nombre: (latitud, longitud, provincia)
MUNICIPIOS = {
    "Sanlúcar de Barrameda": (36.778, -6.352, "Cádiz"), "Chipiona": (36.737, -6.437, "Cádiz"),
    "Rota": (36.623, -6.362, "Cádiz"), "El Puerto de Santa María": (36.594, -6.233, "Cádiz"),
    "Jerez de la Frontera": (36.685, -6.126, "Cádiz"), "Trebujena": (36.870, -6.177, "Cádiz"),
    "Puerto Real": (36.529, -6.190, "Cádiz"), "Cádiz": (36.527, -6.289, "Cádiz"),
    "San Fernando": (36.466, -6.199, "Cádiz"), "Chiclana de la Frontera": (36.419, -6.149, "Cádiz"),
    "Conil de la Frontera": (36.277, -6.088, "Cádiz"), "Vejer de la Frontera": (36.252, -5.963, "Cádiz"),
    "Barbate": (36.190, -5.922, "Cádiz"), "Medina-Sidonia": (36.457, -5.927, "Cádiz"),
    "Arcos de la Frontera": (36.751, -5.806, "Cádiz"), "Villamartín": (36.860, -5.645, "Cádiz"),
    "Ubrique": (36.678, -5.446, "Cádiz"), "Tarifa": (36.014, -5.606, "Cádiz"),
    "Algeciras": (36.131, -5.450, "Cádiz"), "Los Barrios": (36.185, -5.492, "Cádiz"),
    "San Roque": (36.210, -5.384, "Cádiz"), "La Línea de la Concepción": (36.168, -5.348, "Cádiz"),
    "Sevilla": (37.389, -5.984, "Sevilla"), "Lebrija": (36.920, -6.075, "Sevilla"),
    "Las Cabezas de San Juan": (36.982, -5.940, "Sevilla"), "Utrera": (37.185, -5.781, "Sevilla"),
    "Los Palacios y Villafranca": (37.162, -5.924, "Sevilla"), "Dos Hermanas": (37.283, -5.921, "Sevilla"),
    "Alcalá de Guadaíra": (37.338, -5.839, "Sevilla"), "Mairena del Aljarafe": (37.344, -6.064, "Sevilla"),
    "Tomares": (37.373, -6.046, "Sevilla"), "Bormujos": (37.373, -6.072, "Sevilla"),
    "Camas": (37.402, -6.033, "Sevilla"), "Coria del Río": (37.288, -6.054, "Sevilla"),
    "La Puebla del Río": (37.267, -6.063, "Sevilla"), "Isla Mayor": (37.131, -6.166, "Sevilla"),
    "La Rinconada": (37.487, -5.981, "Sevilla"), "Écija": (37.541, -5.083, "Sevilla"),
    "Carmona": (37.471, -5.646, "Sevilla"), "Osuna": (37.237, -5.103, "Sevilla"),
    "Huelva": (37.261, -6.945, "Huelva"), "Almonte": (37.264, -6.517, "Huelva"),
    "Matalascañas": (36.999, -6.546, "Huelva"), "Moguer": (37.275, -6.838, "Huelva"),
    "Palos de la Frontera": (37.228, -6.894, "Huelva"), "Lepe": (37.255, -7.204, "Huelva"),
    "Ayamonte": (37.213, -7.403, "Huelva"), "La Palma del Condado": (37.386, -6.552, "Huelva"),
    "Málaga": (36.721, -4.421, "Málaga"), "Marbella": (36.510, -4.886, "Málaga"),
    "Estepona": (36.427, -5.146, "Málaga"), "Ronda": (36.742, -5.166, "Málaga"),
    "Fuengirola": (36.540, -4.625, "Málaga"), "Torremolinos": (36.622, -4.500, "Málaga"),
    "Antequera": (37.019, -4.561, "Málaga"), "Córdoba": (37.888, -4.779, "Córdoba"),
    "Granada": (37.177, -3.599, "Granada"), "Jaén": (37.779, -3.785, "Jaén"),
    "Almería": (36.834, -2.464, "Almería"), "Madrid": (40.417, -3.704, "Madrid"),
    "Barcelona": (41.387, 2.170, "Barcelona"), "Valencia": (39.470, -0.376, "Valencia"),
    "Zaragoza": (41.649, -0.889, "Zaragoza"), "Murcia": (37.992, -1.131, "Murcia"),
    "Alicante": (38.345, -0.481, "Alicante"), "Bilbao": (43.263, -2.935, "Bizkaia"),
    "Badajoz": (38.879, -6.970, "Badajoz"), "Valladolid": (41.652, -4.724, "Valladolid"),
    "Salamanca": (40.970, -5.664, "Salamanca"), "A Coruña": (43.362, -8.412, "A Coruña"),
    "Vigo": (42.240, -8.721, "Pontevedra"), "Oviedo": (43.361, -5.849, "Asturias"),
    "Gijón": (43.532, -5.661, "Asturias"), "Santander": (43.462, -3.810, "Cantabria"),
    "Pamplona": (42.812, -1.646, "Navarra"), "Toledo": (39.863, -4.027, "Toledo"),
}
ALIAS = {
    "sanlucar": "Sanlúcar de Barrameda", "jerez": "Jerez de la Frontera",
    "puerto de santa maria": "El Puerto de Santa María", "chiclana": "Chiclana de la Frontera",
    "la linea": "La Línea de la Concepción", "arcos": "Arcos de la Frontera",
    "puebla del rio": "La Puebla del Río", "los palacios": "Los Palacios y Villafranca",
    "medina sidonia": "Medina-Sidonia", "la coruna": "A Coruña",
}
_POR_NOMBRE = {normalizar(n): n for n in MUNICIPIOS} | ALIAS
_NOMBRES = sorted(_POR_NOMBRE, key=len, reverse=True)  # los nombres largos primero
# Pueblos de Sevilla en la orilla derecha del río (la de Huelva).
_ORILLA_OESTE = {"Mairena del Aljarafe", "Tomares", "Bormujos", "Camas", "Coria del Río",
                 "La Puebla del Río", "Isla Mayor"}
FACTOR = 1.28  # la carretera es, de media, un 28 % más larga que la línea recta


def buscar_municipio(ubicacion: str) -> str | None:
    """Encuentra el municipio en textos como 'Jerez de la Frontera, Cádiz (Híbrido)'."""
    texto = normalizar(ubicacion)
    # "Provincia de Cádiz" no es la ciudad de Cádiz: no se puede saber la distancia.
    if not texto or re.search(r"provincia|alrededores|area de", texto):
        return None
    for parte in [*re.split(r"[,(/|·]|\s[-–]\s", texto), texto]:
        for nombre in _NOMBRES:
            if re.search(rf"\b{re.escape(nombre)}\b", parte):
                if nombre == "sanlucar" and re.search("la mayor|guadiana", parte):
                    return None  # son otros pueblos, en Sevilla y Huelva
                return _POR_NOMBRE[nombre]
    return None


def _recta(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def _al_oeste(punto, nombre=None) -> bool:
    """True si el punto queda al otro lado del Guadalquivir (lado de Huelva)."""
    if nombre:
        return nombre in _ORILLA_OESTE or MUNICIPIOS[nombre][2] == "Huelva"
    lat, lon = punto
    if not 36.79 <= lat <= 37.45 or lon < -7.6:
        return False
    return lon < -6.36 + (lat - 36.78) * 0.567  # línea aproximada del río


def km_entre(a, b, nombre_a=None, nombre_b=None) -> int:
    """Km aproximados por carretera. `a` y `b` son (lat, lon)."""
    if nombre_a and nombre_a == nombre_b:
        return 0
    paso = None
    if _al_oeste(a, nombre_a) != _al_oeste(b, nombre_b):
        paso = "Sevilla"
    elif "Cádiz" in (nombre_a, nombre_b) and "San Fernando" not in (nombre_a, nombre_b):
        paso = "Puerto Real"  # a Cádiz se entra por los puentes, no cruzando la bahía
    if paso:
        medio = MUNICIPIOS[paso][:2]
        return round((_recta(a, medio) + _recta(medio, b)) * FACTOR)
    return round(_recta(a, b) * FACTOR)


def km_oferta(oferta: dict, ajustes: dict) -> int | None:
    """Distancia desde tu base hasta la oferta, o None si no se puede saber."""
    if ajustes["base_lat"] and ajustes["base_lon"]:
        origen, nombre_origen = (float(ajustes["base_lat"]), float(ajustes["base_lon"])), None
    else:
        nombre_origen = buscar_municipio(ajustes["base"]) or "Sanlúcar de Barrameda"
        origen = MUNICIPIOS[nombre_origen][:2]
    nombre = buscar_municipio(oferta.get("ubicacion"))
    if nombre:
        return km_entre(origen, MUNICIPIOS[nombre][:2], nombre_origen, nombre)
    if oferta.get("lat") and oferta.get("lon"):
        return km_entre(origen, (float(oferta["lat"]), float(oferta["lon"])), nombre_origen)
    return None
