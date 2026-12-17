# Informe de pruebas

Fecha: 16 de diciembre de 2026. Entorno: Python 3.12 con las versiones fijadas de `requirements.txt` (pandas 3.1.2, numpy 2.5.5, xgboost 3.4.1, streamlit 1.68.0, entre otras).

## 1. Pruebas automáticas (`pytest`)

En la rama `feat/instalador`, que acumula los PR #2, #5, #7, #8, #9 y #10, pasan **105 de 105 pruebas** (109 con la fase 7, que agrega `test_evaluacion_motor.py`). Los PR #1, #3, #4 y #6 traen sus propias pruebas, que corren en GitHub Actions.

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `test_versiones_modelo.py` | 19 | Comparación en partidos comunes, aprobación, ampliación de mercados, promoción, vuelta atrás |
| `test_automatizacion.py` | 20 | Escritura atómica (corte simulado), historial que solo crece, candado (huérfano, ilegible, ajeno), reintentos ante un servidor que falla, respaldo y restauración, rotación, auditoría, orquestador |
| `test_validacion.py` | 15 | Métricas, calibración, frecuencia histórica sin datos del futuro, deterioro con bootstrap, comparación de modelos, 1X2 |
| `test_mercados.py` | 11 | Líneas de la sección 12, más y menos complementarios, monotonía, dispersión, estados de validación |
| `test_interfaz.py` | 8 | Columnas de la sección 11, validación por liga, información insuficiente, ausencia de nombres técnicos, historial reciente, centro de control |
| `test_laboratorio.py` | 7 | Laboratorio walk-forward |
| `test_actualizador.py` | 6 | Actualización que trae solo código y deja intactos datos y modelos, cambios locales, finales de línea, vuelta atrás, comando único |
| `test_prueba_diaria.py` | 6 | Prueba diaria y boletos |
| `test_cuotas.py`, `test_fuentes_libres.py`, `test_contexto_prepartido.py`, `test_motor_v2.py`, `test_motor_v3.py` | 13 | Módulos existentes |

## 2. Pruebas estadísticas

Las pruebas estadísticas están en `docs/INFORME_COMPARATIVO.md`:
- backtest cronológico de 4.776 partidos;
- 42 de 43 líneas validadas con todas las ligas juntas;
- comparación con el laboratorio y con las cuotas de cierre en los mismos partidos;
- calibración (ECE 0,004).

## 3. Pruebas de integración

Se hicieron sobre una copia completa del proyecto con datos reales.

| Prueba | Resultado |
|---|---|
| Reentrenamiento completo con aprobación automática de la ampliación | Aprobado: 43 líneas, versión `2026-12-16_1820` |
| Predicción completa (cuaderno 07, sin descargas) con los 7 mercados | 20 partidos predichos. Al cambiar las columnas, el historial se respaldó primero y no perdió filas (65 → 140) |
| Guardado de predicciones dos veces en la misma hora | Se crearon `pred_…csv` y `pred_…_2.csv`; no se sobrescribió nada |
| Tarea con otra en curso | Quedó como "saltada" y no tocó nada |
| Cierre (auditoría + respaldo) | Auditoría correcta; respaldo de 39 MB verificado con `testzip` |
| Aplicación: todas las páginas y vistas en el navegador (Playwright) | Sin excepciones. Guardar en el registro virtual funciona |
| `modelo estado`, `diagnostico`, `respaldos` y `actualizar --revisar` contra GitHub real | Correctos |
| Actualización real cuya verificación falla (se aplicó un `main` anterior a código con pruebas nuevas) | Detectó 1 prueba fallida y **revirtió solo**: el código quedó idéntico y los datos intactos |

## 4. Pendiente de verificar en Windows

Desde el entorno de pruebas no hay Windows ni acceso a ESPN. Falta verificar en el computador del usuario:
1. `instalar.bat` / `instalar.ps1`: Python, `.venv`, acceso directo.
2. `instalar_tareas.ps1`: que se creen las 4 tareas con StartWhenAvailable.
3. Una corrida completa con internet (descargas de ESPN y Football-Data con reintentos).
4. `actualizar.bat` con el inicio de sesión de GitHub en Windows.
