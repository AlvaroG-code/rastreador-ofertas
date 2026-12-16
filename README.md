# Rastreador de ofertas

Busca ofertas de informática cerca de ti, les pone nota según tu perfil, crea un CV y una carta para cada una y lleva el seguimiento.

**Pruébala en el navegador:** <https://alvarog-code.github.io/rastreador-ofertas/>

| | Versión web | App para PC (Windows) |
|---|---|---|
| Nota, CV, carta, seguimiento y estadísticas | Sí | Sí |
| Añadir ofertas a mano o pegando resultados | Sí | Sí |
| Buscar sola en Tecnoempleo, Infoempleo y Ticjob | No | Sí |
| Leer alertas de Gmail e IA opcional | No | Sí |
| Dónde se guardan tus datos | En tu navegador | En tu PC |

Para pasar tus datos de una a otra: **Mi perfil > Exportar mis datos** y, en la otra, **Importar**. Al repetirlo solo se añaden las ofertas nuevas.

## Abrir la app para PC

Descarga el proyecto (**Code > Download ZIP**), descomprímelo en una carpeta con la ruta corta y haz doble clic en `iniciar.bat`. La primera vez tarda un par de minutos. La app se abre en <http://localhost:8765> y se apaga al cerrar la ventana negra.

Necesita Python 3.12 y Chrome. Las librerías se instalan en `C:\Users\<tú>\.rastreador-ofertas`; si borras la app, borra también esa carpeta.

## Primeros pasos

1. Revisa **Mi perfil**: de ahí salen todos los CV.
2. En **Ajustes** elige el municipio, los km y si buscas prácticas o empleo.
3. Prueba con las ofertas de ejemplo o pega una oferta real.
4. Cuando te fíes de la app, quita el **modo prueba** en Ajustes.

## De dónde salen las ofertas

| Portal | Cómo llegan | Qué necesitas |
|---|---|---|
| Tecnoempleo, Infoempleo, Ticjob | La app lee sus listados al pulsar «Buscar ofertas» | Nada |
| InfoJobs, LinkedIn, Indeed | Copias tú la página de resultados y la pegas en la app (en LinkedIn puede fallar) | Nada |
| InfoJobs, LinkedIn, Indeed | Alertas por email que la app lee de tu Gmail | Gmail (gratis) |

La app respeta el `robots.txt` de cada web y hace una pausa entre páginas. Si una web la bloquea, avisa y no insiste.

### Alertas por email

1. Crea una alerta de empleo en cada portal.
2. En Gmail, crea un filtro con De: `linkedin.com OR indeed.com OR infojobs.net` y aplícale la etiqueta `Ofertas`.
3. Activa la verificación en dos pasos y crea una contraseña de aplicación en <https://myaccount.google.com/apppasswords>.
4. En `.env`, rellena `GMAIL_USUARIO` y `GMAIL_CLAVE_APP`. No compartas ese archivo.

Las API de InfoJobs, Adzuna y Jooble siguen disponibles si algún día tienes clave: se activan al ponerla en `.env`. La IA también es opcional y se paga por uso.

## Qué hace y qué no hace

- Prepara el CV y la carta y te abre la oferta. Solo con la clave de la API de InfoJobs puede inscribirte allí por ti.
- Por email deja un borrador en tu Gmail. No lo envía.
- En los portales y webs de empresa el último clic es tuyo.
- La nota es una orientación, no la probabilidad de que te contraten. Los km son aproximados.

## Tus datos

Todo está en `datos/` y en `.env`, solo en tu PC, y Git los ignora. Haz una copia de `datos/` de vez en cuando.

## Para cambiar el código

- Cada portal es un archivo en `app/fuentes/`.
- La nota está en `app/puntuacion.py` y los municipios en `app/distancia.py`.
- La versión web usa el mismo código con [Pyodide](https://pyodide.org). Se prepara con `python web/construir.py` y se publica sola al subir cambios a `main`.
- Pruebas: `%USERPROFILE%\.rastreador-ofertas\venv\Scripts\python -m pytest`
