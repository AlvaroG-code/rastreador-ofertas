"""Ofertas inventadas para probar la app. Se marcan siempre como ejemplo."""
from datetime import date, timedelta

NOMBRE = "Ejemplo"


def ofertas() -> list[dict]:
    def hace(dias):
        return (date.today() - timedelta(days=dias)).isoformat()

    base = [
        dict(titulo="Técnico/a de soporte informático en prácticas", empresa="Ejemplo Bahía IT", ubicacion="Jerez de la Frontera, Cádiz",
             contrato="Prácticas", salario="500 €/mes", publicada=hace(2), email="empleo@example.com",
             descripcion="Buscamos estudiante de ASIR o SMR para prácticas con convenio con tu centro (FCT o FP Dual). Ayudarás con la gestión de "
                         "incidencias y tickets, el montaje de equipos, la instalación de Windows y Linux y el mantenimiento de las redes de "
                         "clientes. No es necesaria experiencia. Horario de mañana."),
        dict(titulo="Helpdesk junior N1", empresa="Ejemplo Servicios Cádiz", ubicacion="El Puerto de Santa María, Cádiz", contrato="Indefinido",
             salario="18.000 € brutos/año", publicada=hace(4),
             descripcion="Atención a usuarios y resolución de incidencias por teléfono y herramienta de ticketing. Se valora Windows, Active Directory "
                         "y Microsoft 365. Pedimos al menos 1 año de experiencia en soporte. Contrato indefinido y formación a cargo de la empresa."),
        dict(titulo="Técnico de soporte remoto", empresa="Ejemplo Cloud", ubicacion="España (remoto)", remoto=True, contrato="Indefinido",
             salario="20.000 € brutos/año", publicada=hace(1),
             descripcion="Puesto 100% remoto desde cualquier lugar de España. Soporte técnico a clientes sobre servidores Linux, DNS, correo y bases "
                         "de datos MySQL. Buscamos perfil junior con ganas de aprender, capacidad de documentar incidencias y buena atención."),
        dict(titulo="Administrador de sistemas sénior", empresa="Ejemplo Banca", ubicacion="Madrid", contrato="Indefinido",
             salario="45.000 € brutos/año", publicada=hace(3),
             descripcion="Responsable de la plataforma VMware, Kubernetes y Terraform sobre AWS. Imprescindible un mínimo de 5 años de experiencia "
                         "administrando entornos críticos, inglés alto y disponibilidad para guardias. Trabajo presencial en Madrid."),
        dict(titulo="Técnico de redes", empresa="Ejemplo Telecom", ubicacion="Huelva", contrato="Temporal", publicada=hace(6),
             descripcion="Instalación y mantenimiento de redes LAN y equipos Cisco en oficinas de la provincia. Se necesita carnet de conducir. "
                         "Se valora un ciclo formativo de informática o telecomunicaciones. Jornada completa."),
        dict(titulo="Curso de ciberseguridad con bolsa de empleo", empresa="Ejemplo Academia", ubicacion="Sevilla", publicada=hace(5),
             descripcion="Fórmate con nosotros y accede a nuestra bolsa de empleo. El coste del curso se puede pagar a plazos. Al terminar tendrás "
                         "prácticas garantizadas en empresas del sector de la ciberseguridad. Plazas limitadas."),
        dict(titulo="Programador web PHP", empresa="Ejemplo Web", ubicacion="Cádiz", contrato="Indefinido", publicada=hace(12),
             descripcion="Desarrollo y mantenimiento de páginas web con PHP, JavaScript, HTML, CSS y MySQL. Control de versiones con Git. Pedimos "
                         "2 años de experiencia como programador. Trabajo híbrido, dos días de teletrabajo a la semana."),
        dict(titulo="Camarero/a fines de semana", empresa="Ejemplo Bar", ubicacion="Sanlúcar de Barrameda, Cádiz", contrato="Temporal",
             publicada=hace(1), descripcion="Buscamos camarero o camarera para los fines de semana en restaurante del centro. Sin experiencia. "
             "Se ofrece contrato temporal a media jornada, con posibilidad de ampliar en temporada alta. Turnos de tarde y noche."),
    ]
    return [{**o, "externo_id": f"demo-{i}", "demo": True} for i, o in enumerate(base, 1)]
