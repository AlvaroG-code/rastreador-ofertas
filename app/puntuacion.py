"""Nota de 0 a 100 de cada oferta, siempre con sus motivos."""
import re
from datetime import date

from .distancia import km_oferta
from .texto import normalizar

# Conocimiento: expresión que lo detecta (sobre texto sin tildes y en minúsculas).
CATALOGO = {
    "Linux": r"\blinux\b|\bdebian\b|\bubuntu\b|\bred ?hat\b|\bcentos\b",
    "Windows": r"\bwindows\b(?! server)", "Windows Server": r"\bwindows server\b",
    "Active Directory": r"\bactive directory\b|\bdirectorio activo\b",
    "Virtualización": r"\bvirtualiza\w*|\bmaquinas virtuales\b|\bvirtualbox\b",
    "VMware": r"\bvmware\b|\bvsphere\b|\besxi\b", "Hyper-V": r"\bhyper-?v\b", "Proxmox": r"\bproxmox\b",
    "Redes": r"\bredes\b(?! sociales)|\btcp/?ip\b|\blan\b|\bnetworking\b",
    "Cisco": r"\bcisco\b|\bccna\b", "Firewall": r"\bfirewalls?\b|\bcortafuegos\b|\bfortinet\b|\bfortigate\b",
    "VPN": r"\bvpn\b", "DNS y DHCP": r"\bdns\b|\bdhcp\b",
    "Hardware": r"\bhardware\b|\bmicroinformatic\w*|\b(?:montaje|reparacion) de (?:equipos informaticos|ordenadores)\b",
    "Gestión de incidencias": r"\bincidencias\b|\btickets?\b|\bticketing\b|\bhelp ?desk\b|\bservice ?desk\b",
    "Microsoft 365": r"\b(?:microsoft|office) ?365\b|\bo365\b|\bm365\b", "Intune": r"\bintune\b",
    "Azure": r"\bazure\b|\bentra id\b", "AWS": r"\baws\b|\bamazon web services\b",
    "Google Cloud": r"\bgcp\b|\bgoogle cloud\b", "Docker": r"\bdocker\b", "Kubernetes": r"\bkubernetes\b|\bk8s\b",
    "Ansible": r"\bansible\b", "Terraform": r"\bterraform\b", "PowerShell": r"\bpowershell\b",
    "Bash": r"\bbash\b|\bshell script\w*", "Python": r"\bpython\b",
    "SQL": r"\bsql\b(?! server)|\bmysql\b|\bmariadb\b|\bpostgres\w*", "MySQL": r"\bmysql\b|\bmariadb\b",
    "SQL Server": r"\bsql server\b", "HTML": r"\bhtml5?\b", "CSS": r"\bcss3?\b",
    "JavaScript": r"\bjavascript\b", "TypeScript": r"\btypescript\b", "PHP": r"\bphp\b", "Java": r"\bjava\b",
    "Git": r"\bgit\b|\bgithub\b|\bgitlab\b", "Copias de seguridad": r"\bbackups?\b|\bcopias de seguridad\b|\bveeam\b",
    "Monitorización": r"\bzabbix\b|\bnagios\b|\bgrafana\b|\bmonitorizacion\b", "ITIL": r"\bitil\b",
    "Ciberseguridad": r"\bciberseguridad\b|\bsiem\b|\bsoc\b", "ERP": r"\berp\b|\bsap\b|\bodoo\b",
}
PUESTO_IDEAL = (r"\bsysops\b|tecnic\S* (?:de |en )?soporte|soporte (?:tecnico|informatic|it\b|n1|n2|a usuarios|de sistemas)|help ?desk|service ?desk|\bcau\b|"
                r"microinform|sysadmin|systems? admin|it support|\bnoc\b|\basir\b|"
                r"(?:tecnic|administrador|operador|auxiliar|ayudante|practicas|beca).{0,40}(?:sistemas|informatic|\bredes\b|\bit\b)|"
                r"(?:sistemas|informatica|\bredes\b|\bit\b).{0,25}(?:practicas|beca|junior|trainee)")
PUESTO_CERCANO = r"soporte|middleware|kubernetes|openshift|infrastructure|\bazure\b|\bnube\b|ciberseguridad|\bsoc\b|cloud|devops|infraestructura|telecomunic"
PUESTO_OTRO_IT = r"programador|desarrollador|developer|software|\bweb\b|\bdatos\b|\bdata\b|\bqa\b|informatic"
PRACTICAS = r"\bpracticas\b|\bbecas?\b|\bbecari\w+|\bfct\b|\bfp dual\b|\bformacion dual\b|\btrainee\b|\binternship\b"
SENIOR = r"\bsenior\b|\bsr\b|\bjefe\b|\bresponsable\b|\bdirector\b|\blead\b|\barquitecto\b|\bmanager\b"
JUNIOR = r"\bjunior\b|\bjr\b|\bsin experiencia\b|\brecien titulad\w+"
NUMEROS = {"un": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5}
VEREDICTOS = {"buena": "Buena para ti", "dudosa": "Dudosa", "mala": "No te conviene"}


def texto_oferta(o: dict) -> str:
    return normalizar(f"{o['titulo']} . {o.get('experiencia') or ''} . {o.get('descripcion') or ''}")


def detectar(texto: str) -> list[str]:
    t = normalizar(texto)
    return [nombre for nombre, patron in CATALOGO.items() if re.search(patron, t)]


def conocimientos_perfil(perfil: dict) -> set[str]:
    partes = [x for g in perfil["conocimientos"] if g["items"] for x in (g["grupo"], *g["items"])]
    partes += [punto for e in perfil["experiencia"] for punto in e["puntos"]]
    partes += [c["nombre"] for c in perfil["cursos"] if c["terminado"]]
    # El separador evita que dos elementos seguidos formen un término que no existe.
    return set(detectar(" . ".join(partes)))


def anos_pedidos(t: str) -> int | None:
    """Años de experiencia que exige la oferta (None si no lo dice)."""
    if re.search(r"sin experiencia|no (?:es |se )?(?:necesaria|requerida|requiere) (?:\w+ )?experiencia|"
                 r"experiencia (?:previa )?no (?:es )?(?:necesaria|requerida)|^[^.]*\. no requerida", t):
        return 0
    n = r"(\d{1,2}|un|uno|dos|tres|cuatro|cinco)"
    rango = r"(?: ?(?:-|a|o|/) ?\d{1,2})? ?\+? "
    hallados = []
    for patron in (rf"\b{n}{rango}anos?(?: \w+){{0,3}} experiencia",
                   rf"experiencia(?: [\w:,]+){{0,6}}? {n}{rango}anos?",
                   rf"(?:al menos|minimo(?: de)?|mas de) {n} anos?"):
        for m in re.finditer(patron, t):
            antes = t[max(0, m.start() - 45):m.start()]
            if re.search(r"empresa|llevamos|contamos con|somos|compania|mercado", antes):
                continue  # habla de la empresa, no de lo que te piden
            valor = NUMEROS.get(m.group(1)) or int(m.group(1))
            if valor <= 10:
                hallados.append(valor)
    return max(hallados) if hallados else None


def es_practicas(o: dict) -> bool:
    return bool(re.search(PRACTICAS, normalizar(f"{o['titulo']} {o.get('contrato') or ''}"))
                or re.search(r"convenio (?:de practicas|con (?:el|tu) centro)|contrato (?:de|en) practicas|"
                             r"formacion dual|\bfct\b", normalizar(o.get("descripcion"))))


def es_remota(o: dict) -> bool:
    t = texto_oferta(o) + " . " + normalizar(o.get("ubicacion"))
    return bool(o.get("remoto")) or bool(re.search(
        r"100 ?% (?:en )?(?:remoto|teletrabajo)|(?:solo|totalmente|completamente) (?:en )?(?:remoto|teletrabajo)|"
        r"(?:remoto|teletrabajo) (?:al )?(?:100|total|completo)|full ?remote|^[^.]*\((?:en )?remoto\)", t))


def alertas_de(o: dict, anos: int | None) -> list[dict]:
    """Avisos. `grave` significa que probablemente no sea un empleo de verdad."""
    t, titulo, salida = texto_oferta(o), normalizar(o["titulo"]), []

    def avisar(si, mensaje, grave=False):
        if si:
            salida.append({"texto": mensaje, "grave": grave})

    avisar(re.search(r"(?:pago|abonar|ingresar|transferencia)(?: \w+){0,4} (?:por adelantado|inicial|previ[oa]|matricula)|"
                     r"coste (?:del|de la) (?:curso|formacion|matricula)|inversion inicial|"
                     r"financia(?:cion|mos) (?:del curso|de la formacion|tu curso)", t),
           "Te pide dinero o pagar un curso. No parece un empleo.", True)
    avisar(re.search(r"^(?:curso|master|bootcamp)\b", titulo)
           or re.search(r"(?:curso|master|bootcamp)(?: \w+){0,12} (?:bolsa de empleo|practicas garantizadas|empleo garantizado)", t),
           "Parece un curso disfrazado de oferta.", True)
    avisar(re.search(r"telegram|whatsapp", t) and re.search(r"ganar? (?:hasta )?\d|dinero facil", t),
           "Promete dinero fácil y contacto por mensajería: típico de estafa.", True)
    avisar(re.search(JUNIOR, t) and (anos or 0) >= 3, f"Dice «junior» pero pide {anos} años de experiencia.")
    avisar(re.search(r"\b(?:como|regimen de|ser) autonomos?\b|\bfreelance\b", t), "Puede que sea como autónomo, no con contrato.")
    avisar(re.search(r"ingles (?:nivel )?(?:alto|fluido|avanzado|c1|c2|b2)|(?:c1|c2|b2)(?: de| en)? ingles|"
                     r"fluent english|nivel (?:alto|avanzado) de ingles", t), "Puede pedir un nivel de inglés alto.")
    avisar(re.search(r"(?:grado universitario|ingenieri[ao]).{0,30}(?:imprescindible|obligatori)|"
                     r"imprescindible.{0,40}(?:grado universitario|ingenieri[ao])", t), "Exige título universitario.")
    avisar(re.search(r"(?:carnet|carne|permiso) de conducir|vehiculo propio|coche propio", t), "Pide carnet o coche propio.")
    return salida


def puntuar(o: dict, perfil: dict, ajustes: dict) -> dict:
    t, titulo, pesos = texto_oferta(o), normalizar(o["titulo"]), ajustes["pesos"]
    practicas, remota, partes = es_practicas(o), es_remota(o), []

    def parte(clave, nombre, fraccion, motivo):
        partes.append({"nombre": nombre, "puntos": round(pesos[clave] * fraccion, 1), "maximo": pesos[clave], "motivo": motivo})

    # 1. Puesto
    if re.search(PUESTO_IDEAL, titulo):
        puesto, motivo = 1.0, "El puesto es de sistemas, redes o soporte: lo tuyo."
    elif re.search(PUESTO_CERCANO, titulo):
        puesto, motivo = 0.7, "Está cerca de ASIR, aunque suele pedir más nivel."
    elif re.search(PUESTO_OTRO_IT, titulo):
        puesto, motivo = 0.35, "Es informática, pero más de programación o datos."
    elif re.search(PUESTO_IDEAL, t):
        puesto, motivo = 0.4, "El título no lo dice, pero la descripción habla de sistemas o soporte."
    else:
        puesto, motivo = 0.0, "No parece un puesto de informática."
    parte("puesto", "Puesto", puesto, motivo)

    # 2. Conocimientos
    pedidos, tengo = detectar(t), conocimientos_perfil(perfil)
    coinciden, faltan = [c for c in pedidos if c in tengo], [c for c in pedidos if c not in tengo]
    if pedidos:
        # Nadie cumple el 100 %: con un 70 % ya se da la puntuación completa.
        parte("conocimientos", "Conocimientos", min(1, len(coinciden) / len(pedidos) / 0.7),
              f"Cumples {len(coinciden)} de {len(pedidos)}.")
    else:
        parte("conocimientos", "Conocimientos", 0.4, "La oferta no concreta qué conocimientos pide.")

    # 3. Experiencia
    anos = anos_pedidos(t)
    if re.search(SENIOR, titulo):
        exp, motivo = 0.0, "Es un puesto sénior o de responsable."
    elif anos is not None:
        exp = {0: 1.0, 1: 0.65, 2: 0.3}.get(anos, 0.0)
        motivo = f"Pide {anos} año{'s' if anos > 1 else ''} de experiencia." if anos else "No pide experiencia."
    elif practicas:
        exp, motivo = 1.0, "Son prácticas: no suelen pedir experiencia."
    elif re.search(JUNIOR, t):
        exp, motivo = 1.0, "Es un puesto junior."
    else:
        exp, motivo = 0.6, "No dice cuánta experiencia pide."
    parte("experiencia", "Experiencia", exp, motivo)

    # 4. Distancia
    km, radio, fuera = km_oferta(o, ajustes), max(1, int(ajustes["radio"])), False
    if remota:
        dist, motivo, fuera = 1.0, "Es 100 % teletrabajo.", not ajustes["teletrabajo"]
    elif km is None:
        dist, motivo = 0.4, "No se sabe el municipio exacto."
    elif km > radio:
        dist, motivo, fuera = 0.0, f"Está a unos {km} km, fuera de tu radio de {radio}.", True
    else:
        dist, motivo = 1 - 0.6 * km / radio, f"Está a unos {km} km."
    parte("distancia", "Distancia", dist, motivo)

    # 5. Condiciones: contrato (35 %), sueldo (25 %) y fecha (40 %)
    contrato = normalizar(f"{o.get('contrato') or ''} {o.get('descripcion') or ''}")
    if "indefinido" in contrato:
        puntos, trozos = 0.35, ["contrato indefinido"]
    elif practicas:
        puntos, trozos = 0.35 if ajustes["modo"] == "practicas" else 0.15, ["prácticas"]
    else:
        puntos, trozos = 0.15, []
    puntos += 0.25 if o.get("salario") else 0.05
    trozos.append("dice el sueldo" if o.get("salario") else "no dice el sueldo")
    try:
        dias = (date.today() - date.fromisoformat((o.get("publicada") or "")[:10])).days
    except ValueError:
        dias = None
    puntos += 0.15 if dias is None else 0.4 if dias <= 7 else 0.25 if dias <= 15 else 0.1 if dias <= 30 else 0
    trozos.append("fecha desconocida" if dias is None else "publicada hoy" if dias <= 0
                  else f"publicada hace {dias} día{'s' if dias != 1 else ''}")
    motivo = ", ".join(trozos)
    parte("condiciones", "Condiciones", puntos, motivo[0].upper() + motivo[1:] + ".")

    total = sum(p["puntos"] for p in partes) * 100 / max(1, sum(pesos.values()))
    avisos, correcciones = alertas_de(o, anos), []
    if ajustes["modo"] == "practicas" and not practicas:
        total -= 10
        correcciones.append("−10: ahora buscas prácticas y esto es un empleo normal. Mira si encaja con las clases.")
    if ajustes["modo"] == "empleo" and practicas:
        total -= 30
        correcciones.append("−30: son prácticas y ahora buscas empleo.")
    if puesto == 0 and total > 35:
        total = 35
        correcciones.append("Máximo 35: no es de informática.")
    if any(a["grave"] for a in avisos) and total > 20:
        total = 20
        correcciones.append("Máximo 20: tiene señales de no ser un empleo real.")
    nota = max(0, min(100, round(total)))
    return {"nota": nota, "veredicto": "buena" if nota >= 70 else "dudosa" if nota >= 45 else "mala",
            "partes": partes, "correcciones": correcciones, "alertas": avisos, "coinciden": coinciden, "faltan": faltan,
            "km": km, "remota": remota, "practicas": practicas, "puesto": puesto,
            "fuera": fuera or (practicas and not ajustes["practicas"]),
            "incompleta": len(o.get("descripcion") or "") < 160}
