from datetime import date

import pytest

from app import db
from app.distancia import MUNICIPIOS, buscar_municipio, km_oferta
from app.fuentes import demo
from app.puntuacion import anos_pedidos, conocimientos_perfil, detectar, puntuar
from app.texto import normalizar


def km(lugar, **cambios):
    return km_oferta({"ubicacion": lugar}, {**db.AJUSTES, **cambios})


def oferta(**x):
    return {"titulo": "Helpdesk junior", "descripcion": "Soporte con Linux y Windows. " * 8, "ubicacion": "Jerez de la Frontera",
            "publicada": date.today().isoformat(), **x}


def test_distancias_desde_sanlucar():
    assert km("Jerez de la Frontera, Cádiz") <= 30
    assert km("Huelva") > 150  # en línea recta son unos 75: hay que rodear por Sevilla
    assert 40 <= km("Cádiz") <= 60
    assert km("Sanlúcar de Barrameda") == 0
    assert km("Provincia de Cádiz") is None


def test_rio_tambien_con_coordenadas():
    almonte = MUNICIPIOS["Almonte"]
    assert km_oferta({"ubicacion": "", "lat": almonte[0], "lon": almonte[1]}, db.AJUSTES) > 130
    trebujena = MUNICIPIOS["Trebujena"]
    assert km_oferta({"ubicacion": "", "lat": trebujena[0], "lon": trebujena[1]}, db.AJUSTES) < 40
    assert km("Huelva", base_lat="37.261", base_lon="-6.945") < 5


@pytest.mark.parametrize("texto,esperado", [
    ("Jerez (Cádiz)", "Jerez de la Frontera"), ("El Puerto de Santa María, Cádiz", "El Puerto de Santa María"),
    ("Cádiz, Andalucía", "Cádiz"), ("Sanlúcar la Mayor, Sevilla", None), ("", None)])
def test_municipio(texto, esperado):
    assert buscar_municipio(texto) == esperado


@pytest.mark.parametrize("texto,anos", [
    ("al menos 2 años de experiencia", 2), ("experiencia mínima de 3 años", 3), ("1-2 años de experiencia", 1),
    ("sin experiencia", 0), ("No es necesaria experiencia", 0), ("somos una empresa con 10 años de experiencia", None),
    ("Experiencia: Al menos 1 año", 1), ("buen ambiente", None), ("cinco años de experiencia", 5)])
def test_anos(texto, anos):
    assert anos_pedidos(normalizar(texto)) == anos


def test_junior_cerca_gana_a_senior_lejos(datos):
    cerca = puntuar(oferta(), datos, db.AJUSTES)
    lejos = puntuar(oferta(titulo="Administrador de sistemas sénior", ubicacion="Madrid",
                           descripcion="Mínimo 5 años de experiencia con VMware y AWS."), datos, db.AJUSTES)
    assert cerca["nota"] > lejos["nota"] + 30
    assert lejos["fuera"] and not cerca["fuera"]


def test_remoto_no_cuenta_km(datos):
    r = puntuar(oferta(ubicacion="Madrid", remoto=1), datos, db.AJUSTES)
    assert not r["fuera"] and r["partes"][3]["puntos"] == 15
    assert puntuar(oferta(ubicacion="Madrid", remoto=1), datos, {**db.AJUSTES, "teletrabajo": False})["fuera"]


def test_hibrido_no_es_remoto(datos):
    assert puntuar(oferta(ubicacion="Madrid", descripcion="Trabajo híbrido con dos días de teletrabajo."), datos, db.AJUSTES)["fuera"]


def test_modos(datos):
    practicas = oferta(titulo="Prácticas de informática")
    ahora, futuro = ({**db.AJUSTES, "modo": m} for m in ("practicas", "empleo"))
    assert puntuar(practicas, datos, ahora)["nota"] > puntuar(practicas, datos, futuro)["nota"]
    assert puntuar(oferta(), datos, futuro)["nota"] > puntuar(oferta(), datos, ahora)["nota"]


def test_alertas_y_topes(datos):
    notas = {o["titulo"]: puntuar(o, datos, db.AJUSTES) for o in demo.ofertas()}
    curso = notas["Curso de ciberseguridad con bolsa de empleo"]
    assert curso["nota"] <= 20 and any(a["grave"] for a in curso["alertas"])
    assert notas["Camarero/a fines de semana"]["nota"] <= 35
    falso = puntuar(oferta(descripcion="Puesto junior. Imprescindible 4 años de experiencia."), datos, db.AJUSTES)
    assert any("junior" in a["texto"] for a in falso["alertas"])


def test_conocimientos(datos):
    assert conocimientos_perfil(datos) == {"Linux", "Windows", "SQL", "MySQL", "Gestión de incidencias"}
    assert detectar("Gestión de redes sociales") == []
    assert "Java" not in detectar("JavaScript") and "Windows" not in detectar("Windows Server 2022")
