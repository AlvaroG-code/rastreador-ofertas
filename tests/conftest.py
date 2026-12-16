import json
import os
import tempfile

# Los tests usan una carpeta temporal: nunca tocan tus datos ni tu .env.
os.environ["RASTREADOR_DATOS"] = tempfile.mkdtemp(prefix="rastreador_")
os.environ["RASTREADOR_ENV"] = os.path.join(os.environ["RASTREADOR_DATOS"], "claves.env")

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, db, main, perfil

PERFIL = {
    "nombre": "Ana Prueba", "telefono": "600000000", "email": "ana@example.com", "ciudad": "Sanlúcar", "enlaces": ["ana.example.com"],
    "titulacion": "ASIR", "asir_terminado": False,
    "conocimientos": [{"grupo": "Sistemas", "items": ["Linux (Debian, Ubuntu)", "Windows"]}, {"grupo": "Datos", "items": ["MySQL"]}],
    "experiencia": [{"puesto": "Operadora", "empresa": "Empresa X, Sevilla", "fechas": "2021 - 2026", "puntos": ["Resolución de incidencias.", "Control de calidad."]}],
    "formacion": [{"titulo": "ASIR", "centro": "Centro", "fechas": "2026 - 2028"}],
    "cursos": [{"nombre": "Curso de Docker", "terminado": False}], "idiomas": ["Inglés: B1"],
    "respuestas": [{"pregunta": "¿Carnet?", "respuesta": "Sí"}],
}


@pytest.fixture(autouse=True)
def limpio():
    main._avisos.clear()
    for nombre in ("claves.env", "infojobs_token.json"):
        (config.DATOS / nombre).unlink(missing_ok=True)
    with db.conectar() as con:
        con.executescript("DELETE FROM candidaturas; DELETE FROM documentos; DELETE FROM ofertas; DELETE FROM ajustes;")
    perfil.guardar(json.loads(json.dumps(PERFIL)))


@pytest.fixture(autouse=True)
def sin_internet(monkeypatch):
    """Ningún test sale a la red: el que la necesita pone su propia respuesta falsa."""
    def cortada(*a, **x):
        raise httpx.ConnectError("sin red en los tests")
    monkeypatch.setattr(httpx, "request", cortada)


@pytest.fixture
def datos():
    return perfil.leer()


@pytest.fixture
def web():
    return TestClient(main.app, base_url="http://localhost:8765", headers={"Origin": "http://localhost:8765"})


@pytest.fixture
def claves():
    def poner(**valores):
        (config.DATOS / "claves.env").write_text("\n".join(f"{c}={v}" for c, v in valores.items()), encoding="utf-8")
    return poner
