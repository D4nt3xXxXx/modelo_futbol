# Laboratorio de validación predictiva — auditoría temporal

## Configuración solicitada
- Entrenamiento inicial: 01/01/2016–31/12/2018. Evaluación: año calendario 2019.
- Premier League, LaLiga y Ligue 1; walk-forward diario, ajuste semanal expansivo.
- Internet deshabilitado en el proceso Python. Para aislamiento a nivel de SO, ejecutar en contenedor/VM sin red; no se afirma que el guardia Python sea un firewall.
- No se descargan datos ni se leen los modelos de producción ni sus variables precalculadas.

## Auditoría de la versión original (main, antes de esta implementación)
| Evidencia | Riesgo | Tratamiento en laboratorio |
|---|---|---|
| 01, celda 2: TEMPORADAS comienza en 1920 (2019/20) | No hay entrenamiento 2016-2018 ni 2019 completo | Validación de cobertura por liga/año; abortar si falta histórico |
| 05, celda 9: medias por posición calculadas sobre jug completo | Fuga de información futura en prior de jugador | No usar dichas variables; requerir reconstrucción causal y registros fechados para una réplica completa |
| 05, celdas 12 y 16: equivalencias de árbitros y ciudades calculadas sobre fd completo | Riesgo de disponibilidad temporal de mapeos | Excluir mapeos y árbitros no versionados |
| 05, celda 14: calendario posterior observado | No se garantiza que el calendario final fuera conocido antes del partido | Excluir calendario futuro; usar descanso de partidos revelados |
| 05, celdas 9-10 y 07, celda 3: alineaciones reales/probables | No hay snapshots históricos con hora de publicación | Excluir del benchmark, sin atribuirles validez retrospectiva |
| 06, celda 7: frecuencia base rellena con real.mean() del conjunto de prueba | Referencia contaminada | Usar referencia calculada solo con historial |
| 06, celdas 6 y 10: mezcla fija y modelos finales sobre todos los datos | Posible selección sobre el test; imposible reutilizar modelos actuales en 2019 | Pesos 50/50 prefijados sin optimizar en 2019; entrenar desde cero |
| 07 y 08: procesos de descarga y predicción operativa | Internet y datos contemporáneos | Motor separado, sin ejecutar notebooks de producción |
| 05: promedios con shift(1) y ranking previo | Buena intención temporal; no basta para acreditar todo el pipeline | Estado explícito por día, no revela encuentros del mismo día |

## Qué se valida y qué NO
Es un **benchmark causal reducido**, no una certificación del modelo de producción de 144 variables. Compara un promedio histórico propio/rival, ocho XGBoost (cuatro por equipo y cuatro por total), mezcla 50/50, Dixon-Coles para 1X2 y mezcla de matrices. Usa Elo previo, localía, forma ponderada de 5/20 partidos, estadísticas históricas y descanso dentro de liga. No reproduce alineaciones, árbitros, calendario de copas, viajes ni variables de clasificación de producción. Las ventanas son medias ponderadas finitas, no las EWM exactas de producción. Los eventos se transforman a probabilidades con binomial negativa o Poisson; 1X2 se obtiene sumando la matriz sin ruido Monte Carlo.

Se separa por fecha calendario (todos los encuentros de una fecha se predicen antes de revelar cualquiera), no por hora exacta. Las fechas, equipos y liga del fixture se tratan como conocidos; el archivo retrospectivo no demuestra cuándo se publicó un calendario. El reentrenamiento se realiza en el primer día con partidos de cada semana de evaluación. Los pesos y parámetros están fijados de antemano. No se debe elegir un modelo en 2019 y luego reportar 2019 como prueba independiente.

La cobertura exigida (250 partidos/año/liga, mínimo 100 por semestre, enero y diciembre presentes, goles completos, 90% de pares válidos para otros eventos) detecta archivos incompletos; no garantiza exhaustividad, ausencia de errores de origen ni derechos de uso. Los valores ausentes de estadísticas históricas se conservan como NaN; para el promedio base, si no hay historial, se utilizan constantes declaradas. No se crean resultados artificiales. Se requiere conciliar contra un inventario independiente antes de certificar el histórico.

## Ejecución offline
Colocar un CSV local, con el esquema Football-Data del proyecto (Date ISO o día/mes/año, liga o Div E0/SP1/F1, HomeTeam, AwayTeam, FTHG, FTAG, HC, AC, HY, AY, HF, AF; opcionales HS, AS, HST, AST, HR, AR). El archivo debe contener todo 2016–2019 para las tres ligas. No está incluido. No se necesita importar cuotas ni datos de jugadores para esta prueba reducida.
Instalar previamente las dependencias del proyecto en un entorno Python 3.12. Ejecutar desde la raíz:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_laboratorio.py"
.\.venv\Scripts\python.exe laboratorio.py --datos datos/partidos_2016_2019.csv --solo-auditar
.\.venv\Scripts\python.exe laboratorio.py --datos datos/partidos_2016_2019.csv --inicio 2016 --prueba 2019 --salida laboratorio_resultados/2019_walk
```

Para interfaz: `python -m streamlit run app.py`, seleccionar **Laboratorio predictivo** en la navegación lateral. El CSV se lee localmente. El proceso de laboratorio no ejecuta los notebooks existentes.
El directorio de salida debe ser nuevo para no sobreescribir corridas. Incluye predicciones, resultados, métricas por liga/modelo/línea (accuracy, log loss, Brier, MAE de totales), calibración binaria y manifiesto con hashes y versiones. Los hashes permiten detectar cambios, no garantizan inmutabilidad física. El motor revela cada día después de predecir y guarda un archivo separado al terminar; no es un sistema externo de custodia de resultados.

## Estado
Auditoría estática realizada. La evaluación solicitada está bloqueada por falta de datos 2016–2018 y enero–julio 2019. No hay métricas nuevas ni una prueba real ejecutada. Las pruebas de unidad adjuntas deben ejecutarse en el entorno del proyecto. No se modifican los notebooks, modelos ni resultados de producción.

## Panel visual
La página Laboratorio predictivo permite seleccionar el experimento disponible 2021–2023 → 2024 o el original 2016–2018 → 2019, sin descarga automática. Muestra cobertura por año/liga, progreso de ejecución, comparación de acierto, Log Loss, Brier y MAE, evolución mensual, calibración, detalle por partido, historial y archivos descargables. Solo se visualizan resultados de corridas completas con manifiesto. El experimento 2024 es una alternativa de diagnóstico, no sustituye la prueba 2019 ni representa una validación independiente definitiva. No se han ejecutado corridas reales de esta versión.

## Aceleración opcional
El laboratorio permite CPU, CUDA obligatoria y detección automática. Verifica CUDA mediante un ajuste sintético local y la configuración efectiva del booster. Registra dispositivo e hilos en el manifiesto. En automático, si la prueba CUDA falla, usa CPU; si CUDA falla durante una corrida, aborta para evitar mezclar dispositivos. Las inferencias pequeñas se hacen en CPU; no se acelera Dixon-Coles, pandas ni el navegador mediante XGBoost. La interfaz solo renderiza la sección visible, reutiliza datos de corridas con caché por fecha de modificación y pagina 100 partidos. No se han medido mejoras ni comprobado la GPU del equipo del usuario. Los modelos de producción no cambian.
