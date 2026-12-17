# Registro de cambios

Formato: versión, fecha (Colombia) y cambios agrupados. Cada cambio viene de un Pull Request revisado antes de fusionarse a `main`.

## [2.1.0] — 2026-12-17 (Pull Request #11, pendiente de aprobación)

### Motor estadístico y datos (fase 7)
- `evaluacion_motor.py`: backtest reproducible que compara en los mismos partidos el modelo de producción con:
  - modelos por liga;
  - LightGBM y CatBoost;
  - un conjunto de modelos;
  - el modelo sin árbitro y una versión entrenada para no depender de él;
  - recalibración Platt y peso aprendido.

  Usa bootstrap pareado. **Ninguna alternativa cumple el criterio de aprobación, así que el motor no cambia.** Los modelos por liga (−0,40 %) y CatBoost (−0,18 %) son peores. LightGBM (+0,05 %) y el peso aprendido (+0,09 %) quedan por debajo del 0,1 % exigido.
- Correspondencia entre entrenamiento e inferencia: no conocer al árbitro cuesta un 0,13 % en total y un 0,76 % en faltas. Esto respalda conseguir el árbitro con API-Football.
- Información insuficiente: el modelo supera a la frecuencia aun sin historia del equipo. Las **frecuencias históricas con menos de 5 partidos ya no se muestran**.
- `calidad_datos.py`: cobertura por temporada, equivalencias de nombres, duplicados, coherencia entre Football-Data y ESPN, estadísticas individuales, valores imposibles y xG (el dataset no lo trae).
- `docs/FUENTES_Y_LICENCIAS.md`: revisión de licencias. Recomienda mantener el repositorio privado y decidir si los datos crudos de terceros se dejan de versionar.
- `modelo evaluar` corre las dos revisiones. Informe completo: `docs/INFORME_MOTOR_FASE7.md`.

## [2.0.0] — 2026-12-16 (Pull Requests #1 a #10, pendientes de aprobación)

Primera versión completa según el documento maestro. Estos cambios no eliminan ninguna funcionalidad anterior.

### Corrección de errores
- **#1** Árbitro principal de ESPN: se toma el oficial con `order == 1`, porque ESPN no envía la posición.
- **#6** Laboratorio V2 y V3: ya no se detienen después de la pausa de verano ("Histórico insuficiente"). Las ventanas se arman por cantidad de partidos cuando faltan fechas.

### Dependencias y GitHub
- **#3** Versiones fijadas de todos los paquetes (`requirements.txt`, `requirements-v2.txt` y `requirements-dev.txt`).
- **#4** GitHub Actions corre en Python 3.12: verifica dependencias (`pip check`) y sintaxis y corre las pruebas en cada Pull Request. No depende de archivos locales.

### Motor predictivo
- **#2** Reentrenamiento con aprobación. El candidato se compara con el modelo activo en los mismos partidos y solo se activa si mejora. Cada versión queda guardada en `modelos_versiones/` y se puede volver a ella. Hay aprobación manual con motivo.
- **#5** Mercados de la sección 12: goles, córners (total y por equipo), amarillas, rojas, faltas, remates y remates al arco, 43 líneas en total (33 del partido y 10 por equipo).
  - Cada línea da la probabilidad de más y menos con una binomial negativa.
  - El modelo de los córners por equipo incluye un ajuste por ser local.
  - Una ampliación de mercados se aprueba sola si las líneas que ya existían no empeoran.
- **#7** Validación:
  - Métricas por línea: acierto, Brier, log loss, ECE y mejora frente al modelo simple y frente a la frecuencia histórica.
  - Calibración y estado de validación por liga.
  - Detección de deterioro con bootstrap pareado.
  - Comparación entre el modelo de producción y el laboratorio.
  - Validación del 1X2 y de ambos marcan.
  - Página **Validación del modelo**.

### Automatización (#8)
- Horarios de la sección 14:
  - predicción cada 3 horas;
  - seguimiento a las 11:00 p. m.;
  - auditoría y respaldo a las 11:40 p. m.;
  - reentrenamiento los lunes a las 3:30 a. m.
- Las tareas corren al encender el computador si se perdió la hora.
- Candado: nunca corren dos tareas a la vez.
- Reintentos ante errores de conexión.
- Historial de predicciones que solo crece. Las escrituras son atómicas y el registro de Excel queda protegido.
- Auditoría diaria de integridad y respaldos diarios verificados (14 diarios y 8 semanales), que se pueden restaurar.

### Interfaz (#9)
- **Centro de control**: actualización, partidos disponibles, procesados y pendientes, fuentes, versiones, cobertura, alertas, tareas y respaldos.
- **Inicio**:
  - tabla compacta con filtros y aviso de información insuficiente;
  - detalle con historial reciente, más y menos de todas las líneas y su validación por liga;
  - estadísticas por mercado del partido;
  - calculadora con todos los mercados.
- **Estadísticas por mercado**: columnas de validación, método y fuente, y filtros por competición, equipo y mercado.
- **Registro virtual** en unidades simuladas, sin dinero real. La cuota teórica aparece rotulada como no real.
- Menú en español. El laboratorio queda como herramienta secundaria.

### Instalación y despliegue (#10)
- `instalar.bat`: Python 3.12, entorno, paquetes, verificación, datos, Git, acceso directo y tareas.
- `iniciar.bat`: comando único de arranque. Abre la aplicación y la primera vez instala lo necesario.
- `modelo.py` / `modelo.bat`: un solo comando para abrir, ver el estado, hacer el diagnóstico, predecir, reentrenar, actualizar, revertir, manejar respaldos, tareas y pruebas.
- `actualizar.bat`: trae solo el código de `main` sin tocar datos ni modelos. Antes respalda y después verifica; si la verificación falla, revierte solo.
- Recuperación del código (`modelo revertir codigo`), del modelo (`modelo revertir modelo`) y de los datos (`modelo revertir datos`).
- Documentación: `docs/MANUAL.md` (manual), `CHANGELOG.md`, `docs/INFORME_PRUEBAS.md` e `docs/INFORME_COMPARATIVO.md`.

### Pendiente
- Fuente de árbitros (API-Football, con la clave como variable de entorno) y escudos de equipos con una fuente que tenga permiso de uso.
- Comparación con los modelos V2 de `research_local/` cuando estén disponibles.

## [1.x] — hasta 2026-12-15 (`main` en aa77f46)
Versión original:
- cuadernos 01 a 09;
- modelos de goles, córners, amarillas y faltas;
- aplicación Streamlit con Prueba diaria, Cuotas y boletos, Centro prepartido y laboratorio V1/V2/V3;
- tareas programadas diaria y semanal.
