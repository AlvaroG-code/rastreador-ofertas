"""Base de datos SQLite (un solo archivo en datos/)."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime

from . import config
from .distancia import buscar_municipio
from .texto import normalizar, url_segura

ESTADOS = {
    "nueva": "Nueva", "interesa": "Me interesa", "aplicada": "Aplicada", "entrevista": "Entrevista",
    "aceptada": "Me han cogido", "rechazada": "Rechazada", "descartada": "Descartada",
}
AJUSTES = {
    "base": "Sanlúcar de Barrameda", "base_lat": "", "base_lon": "", "radio": 60,
    "modo": "practicas", "teletrabajo": True, "practicas": True, "modo_prueba": True, "con_foto": True,
    "terminos": ["técnico de sistemas", "soporte informático", "helpdesk", "administrador de sistemas",
                 "técnico informático", "prácticas informática"],
    "pesos": {"puesto": 25, "conocimientos": 25, "experiencia": 20, "distancia": 15, "condiciones": 15},
}
ESQUEMA = """
CREATE TABLE IF NOT EXISTS ofertas (
  id INTEGER PRIMARY KEY, fuente TEXT NOT NULL, externo_id TEXT NOT NULL, clave_dup TEXT,
  titulo TEXT NOT NULL, empresa TEXT DEFAULT '', ubicacion TEXT DEFAULT '', descripcion TEXT DEFAULT '',
  url TEXT DEFAULT '', url_externa TEXT DEFAULT '', email TEXT DEFAULT '', remoto INTEGER DEFAULT 0,
  contrato TEXT DEFAULT '', salario TEXT DEFAULT '', experiencia TEXT DEFAULT '', publicada TEXT DEFAULT '',
  lat REAL, lon REAL, demo INTEGER DEFAULT 0, estado TEXT DEFAULT 'nueva', otras TEXT DEFAULT '[]',
  creada TEXT NOT NULL, UNIQUE(fuente, externo_id));
CREATE INDEX IF NOT EXISTS i_dup ON ofertas(clave_dup);
CREATE TABLE IF NOT EXISTS documentos (
  oferta_id INTEGER PRIMARY KEY REFERENCES ofertas(id) ON DELETE CASCADE,
  cv TEXT NOT NULL, carta TEXT NOT NULL, origen TEXT NOT NULL, actualizado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS candidaturas (
  oferta_id INTEGER PRIMARY KEY REFERENCES ofertas(id) ON DELETE CASCADE,
  metodo TEXT NOT NULL, simulada INTEGER NOT NULL, fecha TEXT NOT NULL, pdf TEXT DEFAULT '',
  carta TEXT DEFAULT '', notas TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
"""
CAMPOS = ("titulo", "empresa", "ubicacion", "descripcion", "url", "url_externa", "email", "remoto",
          "contrato", "salario", "experiencia", "publicada", "lat", "lon", "demo")


@contextmanager
def conectar():
    config.DATOS.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DATOS / "ofertas.db", timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    finally:
        con.close()


def iniciar():
    with conectar() as con:
        con.executescript(ESQUEMA)


def ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------- Ajustes ----------
def leer_ajustes() -> dict:
    with conectar() as con:
        guardados = {f["clave"]: json.loads(f["valor"]) for f in con.execute("SELECT * FROM ajustes")}
    return {**AJUSTES, **guardados}


def guardar_ajustes(cambios: dict):
    with conectar() as con:
        con.executemany("INSERT OR REPLACE INTO ajustes VALUES (?, ?)",
                        [(c, json.dumps(v, ensure_ascii=False)) for c, v in cambios.items()])


# ---------- Ofertas ----------
def clave_dup(o: dict) -> str | None:
    """Misma oferta en varios portales: mismo título, empresa y localidad."""
    if not normalizar(o.get("empresa")):
        return None  # sin empresa no se puede asegurar que sea la misma
    lugar = buscar_municipio(o.get("ubicacion")) or o.get("ubicacion")
    return "|".join(normalizar(x) for x in (o["titulo"], o["empresa"], lugar))


def guardar_oferta(fuente: str, o: dict) -> tuple[str, int | None]:
    """Devuelve ('nueva' | 'duplicada' | 'repetida', id)."""
    o = {**o, "url": url_segura(o.get("url")), "url_externa": url_segura(o.get("url_externa")),
         "titulo": (o.get("titulo") or "").strip()[:200]}
    if not o["titulo"]:
        return "repetida", None
    externo, clave = str(o["externo_id"]), clave_dup(o)
    with conectar() as con:
        previa = con.execute("SELECT * FROM ofertas WHERE fuente=? AND externo_id=?", (fuente, externo)).fetchone()
        resultado = "repetida"
        if not previa and clave:
            previa = con.execute("SELECT * FROM ofertas WHERE clave_dup=? AND demo=?",
                                 (clave, int(bool(o.get("demo"))))).fetchone()
            resultado = "duplicada"
        if previa:
            cambios = {c: o[c] for c in ("salario", "contrato", "experiencia", "email", "url_externa")
                       if o.get(c) and not previa[c]}
            if len(o.get("descripcion") or "") > len(previa["descripcion"]):
                cambios["descripcion"] = o["descripcion"]
            otras = json.loads(previa["otras"])
            if resultado == "duplicada" and fuente not in (previa["fuente"], *(x["fuente"] for x in otras)):
                cambios["otras"] = json.dumps(otras + [{"fuente": fuente, "url": o["url"]}])
            if cambios:
                con.execute(f"UPDATE ofertas SET {', '.join(c + '=?' for c in cambios)} WHERE id=?",
                            (*cambios.values(), previa["id"]))
            return resultado, previa["id"]
        datos = {c: o[c] for c in CAMPOS if o.get(c) is not None}
        datos |= {"fuente": fuente, "externo_id": externo, "clave_dup": clave, "creada": ahora(),
                  "remoto": int(bool(o.get("remoto"))), "demo": int(bool(o.get("demo")))}
        cursor = con.execute(f"INSERT INTO ofertas ({', '.join(datos)}) VALUES ({', '.join('?' * len(datos))})",
                             tuple(datos.values()))
        return "nueva", cursor.lastrowid


def existe(fuente: str, externo_id: str) -> bool:
    with conectar() as con:
        return bool(con.execute("SELECT 1 FROM ofertas WHERE fuente=? AND externo_id=?",
                                (fuente, str(externo_id))).fetchone())


def _fila(f) -> dict:
    return {**dict(f), "otras": json.loads(f["otras"])}


def ofertas() -> list[dict]:
    with conectar() as con:
        return [_fila(f) for f in con.execute("SELECT * FROM ofertas ORDER BY id DESC")]


def oferta(oferta_id: int) -> dict | None:
    with conectar() as con:
        f = con.execute("SELECT * FROM ofertas WHERE id=?", (oferta_id,)).fetchone()
    return _fila(f) if f else None


def cambiar_oferta(oferta_id: int, **cambios):
    if not cambios or not set(cambios) <= {*CAMPOS, "estado"}:
        raise ValueError("Campo no permitido")
    with conectar() as con:
        con.execute(f"UPDATE ofertas SET {', '.join(c + '=?' for c in cambios)} WHERE id=?",
                    (*cambios.values(), oferta_id))


def borrar_demo():
    with conectar() as con:
        con.execute("DELETE FROM ofertas WHERE demo=1")


# ---------- CV y carta ----------
def documento(oferta_id: int) -> dict | None:
    with conectar() as con:
        f = con.execute("SELECT * FROM documentos WHERE oferta_id=?", (oferta_id,)).fetchone()
    return {**dict(f), "cv": json.loads(f["cv"])} if f else None


def guardar_documento(oferta_id: int, cv: dict, carta: str, origen: str):
    with conectar() as con:
        con.execute("INSERT OR REPLACE INTO documentos VALUES (?,?,?,?,?)",
                    (oferta_id, json.dumps(cv, ensure_ascii=False), carta, origen, ahora()))


# ---------- Candidaturas ----------
def guardar_candidatura(oferta_id: int, metodo: str, simulada: bool, pdf: str, carta: str):
    with conectar() as con:
        con.execute("INSERT OR REPLACE INTO candidaturas (oferta_id, metodo, simulada, fecha, pdf, carta) "
                    "VALUES (?,?,?,?,?,?)", (oferta_id, metodo, int(simulada), ahora(), pdf, carta))
        con.execute("UPDATE ofertas SET estado='aplicada' WHERE id=?", (oferta_id,))


def restaurar_candidatura(oferta_id: int, c: dict):
    """Recupera una candidatura de una copia. El PDF enviado no va en la copia."""
    fecha = datetime.fromisoformat(str(c.get("fecha"))).isoformat(timespec="seconds")
    with conectar() as con:
        con.execute("INSERT INTO candidaturas (oferta_id, metodo, simulada, fecha, carta, notas) VALUES (?,?,?,?,?,?)",
                    (oferta_id, str(c.get("metodo") or "asistido"), int(bool(c.get("simulada"))), fecha,
                     str(c.get("carta") or ""), str(c.get("notas") or "")))


def candidatura(oferta_id: int) -> dict | None:
    with conectar() as con:
        f = con.execute("SELECT * FROM candidaturas WHERE oferta_id=?", (oferta_id,)).fetchone()
    return dict(f) if f else None


def candidaturas() -> list[dict]:
    with conectar() as con:
        filas = con.execute("SELECT c.*, o.titulo, o.empresa, o.fuente, o.estado, o.demo FROM candidaturas c "
                            "JOIN ofertas o ON o.id=c.oferta_id ORDER BY c.fecha DESC").fetchall()
    salida = []
    for f in filas:
        dias = (date.today() - date.fromisoformat(f["fecha"][:10])).days
        salida.append({**dict(f), "dias": dias,
                       "insistir": f["estado"] == "aplicada" and dias >= 7 and not f["simulada"]})
    return salida


def guardar_notas(oferta_id: int, notas: str):
    with conectar() as con:
        con.execute("UPDATE candidaturas SET notas=? WHERE oferta_id=?", (notas, oferta_id))


def borrar_candidatura(oferta_id: int):
    with conectar() as con:
        con.execute("DELETE FROM candidaturas WHERE oferta_id=?", (oferta_id,))
        con.execute("UPDATE ofertas SET estado='interesa' WHERE id=?", (oferta_id,))
