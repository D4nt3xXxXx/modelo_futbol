# Fuentes de datos y licencias (Bloque 2: verificar licencias de las fuentes)

Revisión del 17 de diciembre de 2026. **Esto no es asesoría legal.** Resume lo que cada fuente publica sobre el uso de sus datos y deja recomendaciones prácticas para el proyecto.

| Fuente | Qué aporta | Acceso | Qué se sabe del uso permitido | Riesgo para el proyecto |
|---|---|---|---|---|
| **Football-Data.co.uk** | Resultados, estadísticas básicas (córners, tarjetas, faltas, remates) y cuotas de cierre desde 2019/20 | CSV públicos y gratuitos, sin registro | Publica los datos gratis para descargar. El sitio reclama los derechos de autor de los CSV originales: otros proyectos los usan pero no los redistribuyen. | **Medio** si el repositorio se hiciera público, porque hoy guarda `datos/partidos_cuotas.csv`. **Bajo** mientras siga privado y para uso personal. |
| **ESPN** (`site.api.espn.com`) | Calendario, alineaciones, estadísticas de equipo y de jugadores, árbitros | API **no oficial ni documentada**, sin clave | No tiene licencia pública. ESPN puede cambiarla o cerrarla sin aviso, y el contenido es de ESPN. Lo prudente es usarla para fines personales, con pocas consultas, y no como fuente de un producto comercial. | **Medio**: puede dejar de funcionar (desde octubre de 2026 ya no publica árbitros). Redistribuir sus datos crudos no está autorizado. |
| **API-Football** (opcional) | Árbitros, lesiones, alineaciones y escudos | Clave personal (variable de entorno `API_FOOTBALL_KEY`) | Licencia comercial con términos de uso. La cuenta puede bloquearse si se incumplen sus reglas de uso de datos. | **Bajo** si la clave nunca se sube y los datos solo se usan dentro del proyecto. Es la vía recomendada para árbitros, lesiones y escudos. |
| **The Odds API** (opcional) | Cuotas en vivo | Clave personal (`ODDS_API_KEY`) | Licencia con términos de uso y cuota de consultas. | Bajo, con el mismo cuidado de la clave. |
| Datos de ligas (Premier League / Football DataCo, LaLiga, LFP) | Calendarios y datos oficiales | — | Las ligas protegen comercialmente los calendarios y datos oficiales, en especial para uso en apuestas. | El uso personal y de análisis es distinto del comercial. **No se debe vender ni ofrecer el servicio a terceros sin licencias.** |

## Situación actual del repositorio

El repositorio (privado) **guarda datos crudos y derivados**:
- `datos/partidos_cuotas.csv` (Football-Data);
- `datos/espn_*.csv` (ESPN);
- `datos/variables_eventos.csv.gz`;
- los modelos y las predicciones.

El documento maestro pide *"mantener datos restringidos fuera de GitHub"*.

**Recomendación** (requiere la decisión de los dos; no se aplicó porque sacar archivos del repositorio cuenta como eliminar algo existente):
1. **Mantener el repositorio privado** siempre. Esto es indispensable mientras guarde datos.
2. Dejar de versionar los datos crudos de terceros (`datos/espn_*.csv`, `datos/partidos_cuotas.csv`), con `git rm --cached`. Esto **no** borra los archivos de ningún computador. Los datos se moverían con el mecanismo autorizado que ya existe: un respaldo `respaldo_*.zip` y `modelo revertir datos ARCHIVO`, o se descargarían con `reconstruir_todo.bat`.
3. Los modelos (`modelos/`) y las predicciones son producción propia y pueden seguir en el repositorio privado si se quiere, aunque el actualizador nunca los sobrescribe.
4. Si algún día el proyecto se ofrece a terceros o se vuelve comercial, hay que reemplazar ESPN y Football-Data por una fuente con licencia (por ejemplo API-Football u otro proveedor).

## Buenas prácticas que ya cumple el proyecto
- Las claves solo se leen de variables de entorno. No están en el código, en GitHub ni en la interfaz.
- Las consultas a ESPN son pocas: cada 3 horas, con reintentos espaciados y caché local.
- La interfaz indica la fuente de cada estadística (columna *Fuente*).
- Los datos desconocidos no se reemplazan por ceros: los partidos con estadísticas vacías de ESPN se marcan como faltantes y se reconstruyen desde los jugadores o desde Football-Data (`stats_completas`).

Referencias: términos de API-Football (https://www.api-football.com/terms); notas de Football-Data.co.uk (https://www.football-data.co.uk/notes.txt); sobre la API no oficial de ESPN (https://zuplo.com/learning-center/espn-hidden-api-guide).
