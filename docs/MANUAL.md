# Manual de funcionamiento — Modelo de fútbol

Versión 2.1.0. Este manual sirve para cualquier persona que use o instale el modelo en Windows. Los detalles técnicos están en `README.md` y en los demás documentos de `docs/`.

## 1. Qué hace

Predice partidos de Premier League, LaLiga y Ligue 1, y también de las copas y supercopas de esos países. Para cada partido calcula:

- **Resultado (1X2)**, **doble oportunidad** y **ambos marcan**.
- **Cantidades esperadas** y probabilidad de **más y menos** en cada línea: goles, córners (total y de cada equipo), tarjetas amarillas y rojas, faltas, remates y remates al arco. Son las líneas de la sección 12 del documento maestro.
- **Frecuencias históricas**: cuántas veces pasó cada línea con el local jugando en casa y con el visitante jugando fuera, con el tamaño de la muestra.

Cada línea tiene un **estado de validación**. *Validado* quiere decir que en el backtest mejora al menos un 1 % frente a la simple frecuencia histórica. Las líneas *marginales* o que *no superan la frecuencia* se muestran con ⚠.

> Las probabilidades son estimaciones del modelo, no certezas. La **cuota teórica** (1 ÷ probabilidad) **no es una cuota real** de ninguna casa. El modelo no garantiza aciertos ni ganancias.

## 2. Instalación (una sola vez)

1. Copia la carpeta del proyecto al computador. Puede venir de GitHub (`git clone`) o de un zip.
2. Doble clic en **`instalar.bat`**. El instalador:
   - busca Python 3.12 (si no está, ofrece instalarlo con `winget`);
   - crea el entorno `.venv` e instala los paquetes con las versiones fijadas;
   - verifica la instalación;
   - revisa si hay datos. Si no hay, explica cómo traerlos (punto 7);
   - ofrece instalar Git (necesario para actualizar), crear el acceso directo **"Modelo de futbol"** en el escritorio e instalar las tareas automáticas.
3. Comprueba que todo quedó bien con `modelo diagnostico`.

Puedes correr el instalador las veces que quieras: solo completa lo que falte. No pide contraseñas ni claves.

## 3. Uso diario

**Abrir:** doble clic en **`iniciar.bat`** o en el acceso directo. Se abre el navegador en `http://localhost:8501`. Deja abierta la ventana negra; cerrarla apaga la aplicación. Si la aplicación ya estaba abierta, solo se abre la pestaña.

| Página | Para qué |
|---|---|
| **Inicio · próximos partidos** | Partidos de los próximos 7 días con 1/X/2 y cantidades esperadas, con filtros por competición, día y equipo. En el detalle: historial reciente, más y menos de cada línea, estadísticas por mercado y calculadora de valor. |
| **Centro de control** | Estado general: última actualización, partidos procesados y pendientes, fuentes, versión del modelo, cobertura, alertas, tareas automáticas y respaldos. **Revísalo primero.** |
| **Estadísticas por mercado y prueba diaria** | Todas las selecciones de un día con probabilidad, frecuencias de localía, muestra, validación, método y fuente. También el generador de boletos de prueba. |
| **Cuotas y boletos** | Comparar con cuotas que anotes o descargues (claves opcionales). |
| **Centro prepartido** | Árbitro, alineaciones y contexto del partido. |
| **Validación del modelo** | Calibración, evolución, detección de deterioro y comparación de modelos. |
| Laboratorio manual (en *Herramientas secundarias*) | Pruebas V1/V2/V3 del laboratorio. |

En el Inicio, las vistas **Predicciones y resultados**, **Seguimiento** y **El modelo** muestran cómo le fue a cada predicción y el backtest por línea. El **Registro virtual** sirve para seguir selecciones en **unidades simuladas, sin dinero real**. Todas las tablas se pueden descargar en CSV o Excel.

⚠️ al lado de un partido quiere decir que un equipo tiene poca historia en la base: menos de 10 partidos en casa o fuera, como pasa con los recién ascendidos. Esas estimaciones son menos confiables.

## 4. Automatización

Con las tareas instaladas (`instalar_tareas.bat`), el computador trabaja solo:

| Tarea | Horario (Colombia) | Qué hace |
|---|---|---|
| Predicción | 2, 5, 8 y 11 a. m.; 2, 5 y 8 p. m. | Descarga datos nuevos y predice |
| Seguimiento | 11:00 p. m. | Predice y cruza las predicciones con los resultados |
| Cierre diario | 11:40 p. m. | Auditoría de integridad y respaldo |
| Reentrenamiento | Lunes 3:30 a. m. | Reentrena. El modelo nuevo **solo reemplaza al actual si demuestra que mejora** |

- Si el computador estaba apagado o dormido, la tarea corre al encenderlo.
- Nunca corren dos tareas a la vez.
- Las descargas reintentan solas si internet falla un momento.
- Las predicciones nunca se sobrescriben: el historial solo crece.

Puedes correr cualquier tarea a mano: `modelo predecir`, `modelo seguimiento`, `modelo reentrenar` o `modelo cierre`. También están los botones de la barra lateral de la aplicación.

## 5. Comando único

Abre una terminal en la carpeta del proyecto y escribe `modelo` seguido del comando. `modelo ayuda` muestra la lista completa.

| Comando | Qué hace |
|---|---|
| `modelo abrir` | Abre la aplicación (lo mismo que `iniciar.bat`) |
| `modelo estado` | Versión del código y del modelo, últimas ejecuciones y respaldos |
| `modelo diagnostico` | Revisa Python, paquetes, datos, Git, tareas y la integridad de los datos |
| `modelo actualizar` | Trae el código nuevo de GitHub (punto 6) |
| `modelo revertir …` | Deshace cambios de código, modelo o datos (punto 7) |
| `modelo respaldos` | Lista los respaldos |
| `modelo tareas instalar` / `quitar` | Instala o quita las tareas automáticas |
| `modelo pruebas` | Corre las pruebas automáticas |
| `modelo evaluar` | Compara el motor con alternativas y revisa la calidad de los datos (~15 min; no cambia nada) |

## 6. Actualizar el código

Doble clic en **`actualizar.bat`** (o `modelo actualizar`). Para ver qué cambiaría sin aplicar nada: `modelo actualizar --revisar`.

- Trae **solo el código** de la rama `main` de GitHub, es decir, lo que ya se aprobó en los Pull Requests.
- **No toca** datos, predicciones, modelos, respaldos ni registros, aunque el repositorio tenga copias de ellos.
- **Nunca borra archivos.** Si en GitHub se eliminó alguno, solo lo informa.
- Antes de actualizar guarda un respaldo de los datos y otro del código anterior (`respaldos/codigo_*.zip`).
- Si un archivo de código se cambió a mano en este computador, lo avisa y lo guarda en ese respaldo antes de reemplazarlo.
- Después de actualizar instala los paquetes nuevos (si cambiaron) y **verifica**: revisa la sintaxis y corre las pruebas. **Si algo falla, vuelve solo a la versión anterior.**
- Si cambiaron las tareas automáticas, las reinstala.

Requisitos: Git instalado y un usuario de GitHub con acceso al repositorio privado. La primera vez, Windows abre una ventana para iniciar sesión en GitHub.

## 7. Recuperar (rollback)

| Qué | Comando |
|---|---|
| Código anterior a la última actualización | `modelo revertir codigo` (o `modelo revertir codigo codigo_….zip`) |
| Versión anterior del modelo | `modelo revertir modelo` (lista las versiones) y luego `modelo revertir modelo VERSION` |
| Datos, predicciones y modelos de un día | `modelo revertir datos respaldo_AAAA-MM-DD_HHMM.zip` |

Antes de restaurar datos se respalda el estado actual (`antes_de_restaurar_*.zip`). Se conservan 14 respaldos diarios y 8 semanales.

**Pasar los datos a otro computador:** copia un `respaldo_*.zip` de la carpeta `respaldos` y en el otro computador corre `modelo revertir datos RUTA\DEL\ARCHIVO.zip`. Este es el mecanismo autorizado para mover datos y modelos sin subirlos a lugares públicos.

## 8. Claves y datos privados

- Las claves de API (API-Football, The Odds API) son opcionales. Se definen como **variables de entorno** de Windows (`API_FOOTBALL_KEY`, `ODDS_API_KEY`). Nunca se escriben en el código, en el chat ni en GitHub. El Centro de control solo dice si están configuradas, nunca las muestra.
- El registro virtual (`registro_apuestas*.xlsx`), los resultados anotados a mano, los respaldos y los registros de ejecución no se suben a GitHub (están en `.gitignore`).

## 9. Problemas frecuentes

| Síntoma | Qué hacer |
|---|---|
| El Centro de control dice que la última predicción es vieja | Revisa la tabla *Tareas automáticas*. Si dice "todavía no ha corrido", corre `instalar_tareas.bat`. Si dice "con error", abre el registro de esa ejecución (barra lateral → *Ver registro*). |
| "El Excel del registro está abierto" | Cierra el Excel y vuelve a guardar. |
| Una tarea aparece como "Saltada" | Normal: otra tarea seguía trabajando y la nueva no la interrumpe. |
| La aplicación no abre | Corre `modelo diagnostico`. Si faltan paquetes, `instalar.bat`. |
| Faltan datos o están dañados | `modelo revertir datos` con el último respaldo bueno, o `reconstruir_todo.bat`. |
| La actualización falló | No pasa nada: se revirtió sola. Revisa el mensaje y avísale al desarrollador. |
| Un partido no tiene predicción | Mira *Partidos sin predicción* en el Centro de control. Suele ser un equipo sin historia en nuestras ligas. |

## 10. Para desarrolladores

- **Flujo de trabajo:** rama nueva desde `main` → cambios → `pytest` → Pull Request. Las pruebas corren solas en GitHub Actions. Nada se fusiona sin aprobación.
- **Cambios de modelo:** el candidato se compara en los mismos partidos y solo se activa si mejora (`versiones_modelo.py`). Ampliar mercados se aprueba si no empeora lo existente.
- **Más información:** `CHANGELOG.md` (registro de cambios), `docs/INFORME_PRUEBAS.md`, `docs/INFORME_COMPARATIVO.md`, `docs/INFORME_MOTOR_FASE7.md` y `docs/FUENTES_Y_LICENCIAS.md`.
- **Evaluación periódica:** al cierre de cada temporada corre `modelo evaluar` para comparar el motor con las alternativas usando los datos nuevos.
