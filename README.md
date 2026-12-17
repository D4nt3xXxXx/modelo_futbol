# Modelo de fútbol

Proyecto de análisis y predicción de partidos de fútbol mediante Python, notebooks Jupyter, XGBoost y una aplicación Streamlit. Incluye modelos para goles, córners, tarjetas amarillas y faltas, además de datos procesados e historial de predicciones.

## Instalación y arranque en Windows

1. Doble clic en **`instalar.bat`**: busca o instala Python 3.12, crea `.venv`, instala los paquetes con las versiones fijadas, verifica, y ofrece Git, el acceso directo y las tareas automáticas.
2. Doble clic en **`iniciar.bat`** (comando único de arranque; la primera vez instala lo que falte) y se abre http://localhost:8501.
3. `modelo diagnostico` revisa que todo esté bien; `modelo ayuda` lista todos los comandos.

Actualizar el código: **`actualizar.bat`** (solo código de `main`; no toca datos ni modelos; respalda, verifica y revierte solo si algo falla). Deshacer: `modelo revertir codigo`.

Manual completo: [`docs/MANUAL.md`](docs/MANUAL.md) · cambios: [`CHANGELOG.md`](CHANGELOG.md) · pruebas: [`docs/INFORME_PRUEBAS.md`](docs/INFORME_PRUEBAS.md) · comparación de modelos: [`docs/INFORME_COMPARATIVO.md`](docs/INFORME_COMPARATIVO.md).

Instalación manual (alternativa):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe modelo.py abrir
```

Las versiones están fijadas y son las del entorno de Windows del proyecto:

| Archivo | Qué instala |
|---|---|
| `requirements.txt` | Producción: cuadernos y aplicación |
| `requirements-v2.txt` | Lo anterior, más catboost y lightgbm para el laboratorio V2/V3 |
| `requirements-dev.txt` | Lo anterior, más pytest para las pruebas |

La instalación desde cero con Python 3.12 y las pruebas se verificaron con estas versiones. Para cambiar una versión: actualízala en el archivo, corre las pruebas y reentrena antes de aprobar el modelo.

## Actualizar datos y modelos

```powershell
.\.venv\Scripts\python.exe correr.py 07_prediccion_jornada.ipynb 08_seguimiento.ipynb
```

Los notebooks numerados 01–09 cubren la adquisición de datos, Dixon-Coles, Elo y XGBoost, descarga de ESPN, variables, modelos de eventos, predicción, seguimiento y comparación con cuotas. Los scripts `.bat` originales permiten ejecutar diferentes tareas. Las descargas y actualizaciones dependen de servicios externos y conexión a Internet.

## Mercados y líneas

Los mercados y sus líneas (sección 12 del documento maestro) están en `mercados.py`, y de ahí los toman los cuadernos 06, 07 y 08, `metricas.py` y la Prueba diaria.

| Mercado | Líneas |
|---|---|
| Goles totales | 0,5 · 1,5 · 2,5 · 3,5 · 4,5 |
| Córners totales | 7,5 · 8,5 · 9,5 · 10,5 · 11,5 · 12,5 |
| Córners del local y del visitante | 2,5 · 3,5 · 4,5 · 5,5 · 6,5 |
| Tarjetas amarillas | 2,5 · 3,5 · 4,5 · 5,5 · 6,5 |
| Tarjetas rojas | 0,5 · 1,5 |
| Faltas totales | 18,5 · 20,5 · 22,5 · 24,5 · 26,5 |
| Remates totales | 19,5 · 21,5 · 23,5 · 25,5 · 27,5 |
| Remates al arco | 5,5 · 6,5 · 7,5 · 8,5 · 9,5 |

Cada línea se valida en el backtest contra la frecuencia histórica de la línea. El estado de cada una queda en `modelos/config.json` → `validacion`:
- **validado:** mejora al menos 1 %.
- **marginal:** mejora, pero menos de 1 %.
- **no supera la frecuencia histórica.**
- **sin datos suficientes.**

## Validación

Todo se mide con probabilidades congeladas antes de conocer el resultado. Lo calcula `validacion.py`, y la página **Validación del modelo** lo muestra:

- **Por liga, mercado y línea:** partidos, frecuencia real, acierto, Brier, log loss, calibración (ECE), mejora frente al modelo simple y frente a la frecuencia histórica, y estado de validación. También el error medio y el sesgo de las cantidades esperadas.
- **Calibración:** gráfica de probabilidad dicha contra frecuencia real, con intervalo de 90 %.
- **Evolución:** el backtest temporada por temporada.
- **Deterioro:** compara las predicciones reales hechas antes de cada partido con lo que el backtest obtuvo en las mismas líneas. Avisa solo si el intervalo de 90 % queda entero por encima de cero y hay al menos 50 partidos. El cuaderno 08 lo revisa en cada seguimiento y lo anota en `historial_metricas.csv`.
- **Comparación de modelos:** el activo, las versiones guardadas y las corridas del laboratorio (V1/V2/V3), siempre en los mismos partidos, mercados y líneas.

El cuaderno 06 guarda `validacion_lineas.csv` junto a cada modelo, así que cada versión lleva su propia validación.

## Versiones del modelo y aprobación

Reentrenar (cuaderno 06, `reentrenar_semanal.bat` o el botón de la aplicación) ya no reemplaza el modelo activo de forma directa:

1. El cuaderno 06 entrena un **candidato** en `modelos_candidato/`.
2. `versiones_modelo.py` compara el backtest del candidato con el del modelo activo, en los mismos partidos, con el log loss de todas las líneas de cada mercado.
3. El candidato se activa solo si cumple el criterio. Si no lo cumple, el modelo activo sigue igual.
   - **Si cambió el método** (variables, parámetros, líneas o el código de 05/06): debe mejorar el total al menos 0,1 % y ningún mercado puede empeorar más de 0,5 %.
   - **Si el método es el mismo y solo hay datos nuevos:** el total no puede empeorar más de 0,1 % ni ningún mercado más de 0,5 %.
   - **Ampliación de mercados:** si cambió el método sin mejorar lo que ya había, pero tampoco lo empeora, y el candidato agrega mercados o líneas nuevas, se aprueba solo. Cada línea nueva tiene que quedar "validado" o "marginal" en su propio backtest contra la frecuencia histórica, y al menos una "validado". Esto lo calcula el cuaderno 06 en `config.json` → `validacion`.
   - **Siempre se rechaza** con menos de 300 partidos en común, o si al candidato le falta alguna línea que el activo sí tiene.
4. El modelo que deja de estar activo se guarda en `modelos_versiones/`. Cada decisión queda en `modelos_versiones/registro.csv`, y el modelo activo lleva su `version.json`.

```powershell
.\.venv\Scripts\python.exe versiones_modelo.py --listar
.\.venv\Scripts\python.exe versiones_modelo.py --revertir previo_2026-12-16_1400
.\.venv\Scripts\python.exe versiones_modelo.py --aprobar-candidato "motivo de la aprobación manual"
```

## Interfaz

`abrir_app.bat` abre la aplicación en el navegador. Menú (en español, `navegacion.py`):

- **Inicio · próximos partidos**: tabla compacta (1/X/2 y cantidades esperadas) con filtros por competición, día y equipo; ⚠️ marca partidos con poca información histórica. El detalle de cada partido muestra el historial reciente de los dos equipos, las probabilidades de más y menos de todas las líneas (⚠ = línea no validada en esa liga), las estadísticas por mercado con frecuencias de localía y la calculadora. También: predicciones y resultados, seguimiento, el modelo (backtest por línea con estado de validación) y el **registro virtual** (seguimiento simulado en unidades, sin dinero real).
- **Centro de control**: última actualización, partidos disponibles/procesados/pendientes, fuentes, modelos activos, versión del motor y del dataset, cobertura, alertas, tareas automáticas, auditoría y respaldos.
- **Estadísticas por mercado y prueba diaria**: por selección, probabilidad estimada, frecuencia del local en casa y del visitante fuera con su muestra, estado de validación, método y fuente; filtros por competición, equipo y mercado; boletos de prueba con cuotas teóricas (no son cuotas reales).
- **Cuotas y boletos**, **Centro prepartido**, **Validación del modelo** y, como herramienta secundaria, el **laboratorio manual**.

Las tablas se pueden descargar en CSV o Excel. Los escudos de equipos quedan pendientes hasta tener una fuente con permiso de uso.

## Automatización

`instalar_tareas.bat` crea las tareas programadas de Windows (carpeta *ModeloFutbol* del Programador de tareas) y reemplaza las anteriores; `quitar_tareas.bat` las borra.

| Tarea | Horario | Qué hace |
|---|---|---|
| Prediccion | 02:00, 05:00, 08:00, 11:00, 14:00, 17:00, 20:00 | Actualiza datos y predice (07) |
| Seguimiento | 23:00 | Predice y cruza con resultados (07 y 08) |
| Cierre diario | 23:40 | Auditoría de integridad y respaldo |
| Reentrenar semanal | lunes 03:30 | Reentrena; el modelo nuevo solo reemplaza al actual si mejora |

Si el computador estaba apagado o dormido a la hora, la tarea corre apenas se encienda. Todas pasan por `automatizacion.py`, que anota cada ejecución en `logs/automatizacion.csv` (`python automatizacion.py --estado` muestra las últimas).

Protecciones:
- **Una ejecución a la vez**: `correr.py` usa un candado (`logs/.corriendo.lock`); si otra tarea sigue trabajando, la nueva se salta. Un candado de una corrida que murió se libera solo.
- **Reintentos**: las descargas (ESPN, Football-Data, APIs) reintentan 3 veces ante cortes o errores temporales del servidor (`red.py`).
- **Historial que solo crece**: las predicciones nunca se sobrescriben; cada corrida crea su propio `pred_*.csv` y se agrega al historial. Si cambian las columnas, antes se guarda una copia en `respaldos/` (`almacen.py`). El registro de apuestas se escribe de forma atómica: si algo falla, el Excel anterior queda intacto.
- **Auditoría diaria** (`auditoria_integridad.py`): archivos completos y sin pérdida de filas, predicciones repetidas o hechas después del pitazo, probabilidades imposibles, modelo activo completo y actualidad de la última predicción. Informe en `logs/auditoria_*.json`.
- **Respaldo diario** (`respaldo.py`): zip verificado de datos, predicciones y modelos en `respaldos/`; conserva 14 diarios y 8 semanales. `python respaldo.py --listar` y `python respaldo.py --restaurar ARCHIVO` (antes de restaurar respalda el estado actual).

## Repositorio y datos

Se recomienda un repositorio privado. Se conservan los archivos de datos y modelos entrenados en el ZIP; `.gitignore` evita publicar el entorno virtual, los logs, las cachés de ESPN y predicción, y el registro personal de apuestas. Las cachés se pueden regenerar mediante los notebooks. No se ha verificado el permiso de redistribución de los datos de terceros: revisar las condiciones de ESPN y Football-Data antes de compartir los datos con otras personas o hacer público el repositorio.

La ruta local de los notebooks usa ahora el directorio de ejecución o la variable `MODELO_PROY` en lugar de exigir una carpeta fija en el perfil de Windows. Ejecutar los comandos desde la raíz del proyecto. El modo Google Colab original se conserva.

## Subir a GitHub

Con Git y GitHub CLI (`gh`) instalados, ejecutar `powershell -ExecutionPolicy Bypass -File .\SUBIR_GITHUB.ps1`. El script crea un repositorio privado nuevo llamado `modelo_futbol` si no existe y realiza el primer push. No sobrescribe un repositorio existente. Puede consultar el contenido que se publicará antes de continuar.

## Laboratorio offline de validación predictiva

Prueba walk-forward 2016–2018 → 2019. Consulta [auditoría, cobertura y comandos](docs/AUDITORIA_LABORATORIO.md). Es un benchmark causal reducido, no el modelo completo de producción. Requiere histórico local adicional; no realiza descargas.
