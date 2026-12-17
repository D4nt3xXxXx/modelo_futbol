# Informe de la fase 7: motor estadístico y calidad de datos

Fecha: 17 de diciembre de 2026. Cubre las tareas pendientes de los Bloques 2, 3 y 4 del documento maestro. Para reproducirlo: `modelo evaluar` (o `python evaluacion_motor.py` y `python calidad_datos.py`). Las tablas completas están en `docs/evaluacion_motor/` y `docs/calidad_datos/`.

## Cómo se evaluó

- **Backtest cronológico**: de 2022/23 a 2026/27, con 4.776 partidos. Cada temporada se predice con modelos entrenados solo con temporadas anteriores.
- **Mismos partidos y mismas líneas** para todas las variantes: los 33 totales de la sección 12.
- **Métrica**: log loss medio por línea (menor es mejor).
- **Diferencias**: intervalo de bootstrap pareado por partido al 90 %. Una variante es *mejor* o *peor* solo si el intervalo excluye 0.
- **Regla de adopción**: la del sistema de aprobación (`versiones_modelo.py`). Un cambio de método se adopta solo si mejora el total en **al menos 0,1 %** y ningún mercado empeora más de 0,5 %. Por eso una diferencia "mejor" pero menor que 0,1 % no basta.

## 1. Modelos globales frente a modelos por liga, y XGBoost frente a LightGBM y CatBoost

Mejora en log loss frente a producción (positivo = mejor; total de todas las líneas):

| Variante | Goles | Córners | Amarillas | Rojas | Faltas | Remates | Al arco | **Total** | IC 90 % | Veredicto |
|---|---|---|---|---|---|---|---|---|---|---|
| **Producción** (XGBoost global + simple 50/50) | — | — | — | — | — | — | — | **0,5201** | — | referencia |
| Un modelo por liga | −0,31 % | −0,26 % | −0,55 % | −0,42 % | −0,52 % | −0,45 % | −0,29 % | **−0,40 %** | [+0,0015; +0,0026] | **peor** |
| LightGBM | +0,12 % | −0,05 % | +0,04 % | −0,08 % | +0,12 % | +0,18 % | −0,06 % | **+0,05 %** | [−0,0005; −0,0000] | mejor, pero < 0,1 % |
| CatBoost | −0,09 % | −0,19 % | −0,23 % | −0,28 % | −0,20 % | −0,27 % | −0,06 % | **−0,18 %** | [+0,0006; +0,0013] | **peor** |
| Conjunto XGB + LGBM + CatBoost | +0,07 % | −0,02 % | +0,02 % | −0,01 % | +0,06 % | +0,05 % | +0,02 % | **+0,03 %** | [−0,0003; +0,0000] | igual |

**Conclusiones:**
- **Los modelos por liga son peores en los 7 mercados.** Con un modelo por liga cada uno se entrena con un tercio de los datos, y el modelo global ya distingue la liga con sus variables (`es_laliga`, `es_ligue1`). **Se mantiene el modelo global.**
- **LightGBM** gana muy poco (0,05 %), por debajo del mínimo de 0,1 %. **CatBoost** es peor y el **conjunto** no cambia nada. **Se mantiene XGBoost.**

## 2. Correspondencia entre entrenamiento e inferencia: el árbitro

Al entrenar, el árbitro se conoce en el 100 % de los partidos desde 2022/23. Al predecir casi nunca se conoce: ESPN dejó de publicarlo en octubre de 2026 y en la temporada actual falta en el 40 % de los partidos. Medimos cuánto se pierde por eso:

| Situación | Total | Faltas | Amarillas |
|---|---|---|---|
| Producción **sin árbitro** al predecir | −0,13 % (peor; IC excluye 0) | **−0,76 %** | −0,19 % |
| Entrenado ocultando el árbitro en la mitad de las filas ("robusto"), evaluado sin árbitro | igual que el anterior (+0,02 %) | — | — |

**Conclusiones:**
- No conocer al árbitro **sí cuesta precisión**, sobre todo en faltas y amarillas. Entrenar el modelo para que se las arregle sin árbitro no lo compensa.
- La solución es **tener el árbitro antes del partido**. Eso refuerza la tarea pendiente de usar API-Football con la clave como variable de entorno.
- Mientras tanto, la diferencia es pequeña (−0,13 %) y el modelo sigue validado.

## 3. Calibración y mezcla

| Variante (evaluada desde 2023/24, 3.636 partidos) | Total | Veredicto |
|---|---|---|
| Recalibración Platt por línea (ajustada con temporadas anteriores) | −0,09 % | **peor** |
| Peso XGBoost/simple aprendido por mercado con temporadas anteriores | +0,09 % | mejor, pero < 0,1 % |

**Conclusiones:**
- Las probabilidades ya están bien calibradas (ECE 0,004), y recalibrarlas empeora. **No se agrega recalibración.**
- El peso aprendido es estable entre temporadas:
  - faltas 0,8 XGBoost;
  - amarillas y rojas 0,6–0,7;
  - goles 0,5–0,6;
  - córners y remates 0,2–0,4.

  Mejora rojas (+0,41 %), faltas (+0,33 %) y amarillas (+0,13 %), pero el total (+0,09 %) **no llega al mínimo de 0,1 %**. Queda como **candidato para reevaluar** cuando termine la temporada 2026/27: `modelo evaluar` lo vuelve a medir con datos nuevos.

## 4. Información insuficiente (Bloque 4)

Comparamos el modelo con la frecuencia histórica según cuántos partidos previos tiene en la base el equipo con menos historia:

| Partidos previos | Partidos | Mejora del modelo frente a la frecuencia |
|---|---|---|
| 0 | 18 | +20,8 % |
| 1–2 | 34 | +3,4 % |
| 3–4 | 36 | +5,1 % |
| 5 o más | 4.688 | +3,8 % |

- **El modelo sigue siendo mejor que la frecuencia aun sin historia del equipo**, porque usa variables del rival, la liga, el Elo y la alineación. No hay evidencia para ocultar sus probabilidades.
- **Lo que sí no es confiable son las frecuencias históricas con muestras pequeñas.** Desde esta fase, **una frecuencia con menos de 5 partidos no se muestra** (`prueba_diaria.MIN_MUESTRA`). Las de 5 a 9 partidos se muestran con aviso ⚠️.
- Los partidos con un equipo que no está en la base no se predicen: aparecen en *Partidos sin predicción* del Centro de control. Así no se generan probabilidades sin información.

## 5. Calidad del dataset (Bloque 2)

| Revisión | Resultado |
|---|---|
| **Cobertura** | Todas las temporadas completas: 380 partidos, o 306 en la Ligue 1 desde 2023/24. Excepción: la Ligue 1 2019/20 tiene 279 porque se suspendió por la pandemia. Football-Data y ESPN coinciden en el 99,6 % de los partidos: faltan 5 de LaLiga 2022/23 y 1 de la Ligue 1 2025/26. |
| **Estadísticas completas de ESPN** | Entre el 92 % y el 100 % por temporada; la Premier 2022/23 tiene 77 %. Las faltantes se marcan como faltantes y se reconstruyen desde los jugadores o desde Football-Data. **No se reemplazan por ceros.** |
| **Árbitro** | 100 % desde 2022/23 (salvo LaLiga 2022/23, con 98,7 %, y Ligue 1 2025/26, con 99,7 %). Antes, entre 0 % y 28 % en LaLiga y la Ligue 1. En 2026/27: Premier 100 %, LaLiga 43 %, Ligue 1 36 %. |
| **Equivalencias de nombres** | 90 equipos. Cada nombre de Football-Data corresponde a un solo equipo de ESPN, sin ambigüedades. |
| **Identificadores y duplicados** | 0 duplicados en todas las tablas. Cada partido tiene exactamente 2 equipos. |
| **Football-Data frente a ESPN** | Goles 100 % iguales; córners 98,9 %; rojas 99,6 %; faltas 98,1 %; remates al arco 97,9 %; remates 95,8 %; **amarillas 94,5 %** (diferencias de más de 1 en el 3 % de los casos, probablemente por la doble amarilla o por tarjetas al banco). |
| **Estadísticas individuales** | Siempre hay 11 titulares. Los goles de los jugadores más los autogoles del rival coinciden con el marcador en el 99,98 %. Las amarillas de los jugadores coinciden con las del equipo en el 97,6 %. En faltas (74 %) y remates (78 %) los jugadores no suman lo mismo que el equipo: ESPN no asigna todas las acciones a un jugador. Por eso el modelo usa los totales del equipo. |
| **Valores imposibles** | No hay negativos ni partidos con todo en cero. Hay 1 dato de córners mayor que 25 para un equipo. |
| **xG** | **El dataset no tiene xG.** No hay nada que validar. Agregarlo requeriría una fuente nueva con licencia; queda como posible mejora futura. |

## 6. Decisión

**El motor de producción no cambia.** Ninguna alternativa cumple el criterio objetivo de aprobación: los modelos por liga y CatBoost son peores, y LightGBM, el conjunto y el peso aprendido mejoran menos del 0,1 % exigido.

Cambios de esta fase:
- frecuencias con muestra menor a 5 ocultas;
- herramientas reproducibles de evaluación y de calidad de datos (`modelo evaluar`);
- revisión de licencias (`docs/FUENTES_Y_LICENCIAS.md`).

Próximos pasos con evidencia a favor:
1. Árbitro antes del partido (API-Football): faltas −0,76 % sin él.
2. Reevaluar el peso aprendido y LightGBM al cierre de 2026/27.
