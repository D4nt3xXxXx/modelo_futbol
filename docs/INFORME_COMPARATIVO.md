# Informe comparativo de modelos

Fecha: 16 de diciembre de 2026. Modelo de producción: versión `2026-12-16_1820` (ampliación de mercados, aprobada automáticamente).

## Método

- **Backtest cronológico por temporadas** desde 2022/23: 4.776 partidos de Premier League, LaLiga y Ligue 1. Cada jornada se predice solo con información anterior; no se usan datos del futuro.
- **Métrica principal: log loss** (menor es mejor). También se miden acierto, Brier, ECE (calibración) y mejora frente a:
  - la **frecuencia histórica** de la línea en la liga, calculada solo con partidos anteriores;
  - el **modelo simple** (promedio de los últimos 20 partidos de los dos equipos).
- Estado de una línea:
  - **validada**: mejora al menos 1 % frente a la frecuencia histórica, con 300 partidos o más;
  - **marginal**: mejora entre 0 % y 1 %;
  - **no supera la frecuencia histórica**: no mejora.
- Las comparaciones entre modelos se hacen **en los mismos partidos**. Una diferencia se da por real solo si el intervalo de bootstrap pareado al 90 % no incluye 0.

## 1. Modelo de producción frente a la frecuencia histórica (backtest, todas las ligas)

| Mercado | Líneas | Validadas | Log loss modelo | Log loss frecuencia | Mejora | Partidos |
|---|---|---|---|---|---|---|
| Goles | 5 | 5 | 0,4906 | 0,5054 | +2,9 % | 4.774 |
| Córners | 6 | 6 | 0,6100 | 0,6202 | +1,7 % | 4.774 |
| Tarjetas amarillas | 5 | 5 | 0,5445 | 0,5643 | +3,5 % | 4.774 |
| Tarjetas rojas | 2 | 1 | 0,2887 | 0,2904 | +0,6 % | 4.724 |
| Faltas | 5 | 5 | 0,5522 | 0,6009 | +8,1 % | 4.774 |
| Remates totales | 5 | 5 | 0,5798 | 0,6094 | +4,9 % | 4.774 |
| Remates al arco | 5 | 5 | 0,5737 | 0,5948 | +3,5 % | 4.774 |
| Córners del local | 5 | 5 | 0,5746 | 0,6114 | +6,0 % | 4.774 |
| Córners del visitante | 5 | 5 | 0,5761 | 0,6090 | +5,4 % | 4.774 |
| Ambos marcan | 1 | 1 | 0,6851 | 0,6952 | +1,5 % | 4.776 |

Con todas las ligas juntas, **42 de 43 líneas están validadas**. La excepción es tarjetas rojas 0,5, que queda marginal. Ambos marcan también está validado.

**Por liga**, estas líneas no están validadas y la aplicación las marca con ⚠:

| Liga | Línea | Estado |
|---|---|---|
| LaLiga | Rojas 0,5 | No supera la frecuencia histórica |
| Premier League | Rojas 1,5 | No supera la frecuencia histórica |
| Premier League | Rojas 0,5 · Ambos marcan | Marginal |
| Ligue 1 | Córners 10,5 · 11,5 · 12,5 · Rojas 0,5 | Marginal |

## 2. Resultado (1X2)

Backtest de producción frente a la frecuencia histórica de local, empate y visitante:

| Liga | Partidos | Acierto | Log loss modelo | Log loss frecuencia | Mejora |
|---|---|---|---|---|---|
| LaLiga | 1.682 | 53,4 % | 0,9723 | 1,0995 | +11,6 % |
| Ligue 1 | 1.424 | 52,2 % | 0,9951 | 1,1083 | +10,2 % |
| Premier League | 1.670 | 53,0 % | 0,9843 | 1,1039 | +10,8 % |
| **Total** | **4.776** | **52,9 %** | **0,9833** | **1,1037** | **+10,9 %** |

Comparación en los mismos 1.042 partidos de 2024:

| Modelo | Log loss 1X2 |
|---|---|
| Cuotas de cierre de las casas (referencia) | **0,9573** |
| Producción (goles + Dixon-Coles) | 0,9726 |
| Laboratorio V1 (mezcla) | 0,9752 |
| Laboratorio V2 (ensemble) | 0,9986 |

**Las cuotas de cierre siguen siendo más precisas que el modelo.** Por eso no hay que suponer que existe ventaja frente a las casas sin comparar con cuotas reales.

## 3. Producción frente al laboratorio (mercados de conteo)

En los mismos 1.042 partidos de 2024, con goles, córners, amarillas y faltas:

| Modelo | Log loss medio |
|---|---|
| **Producción** | **0,6131** |
| Laboratorio V1 (mezcla) | 0,6195 |
| Laboratorio V3 | 0,6299 |

Producción gana en los 4 mercados, y en todos el intervalo al 90 % excluye 0. **Se mantiene el modelo de producción**, y el laboratorio queda como herramienta secundaria.

## 4. Calibración y seguimiento

- ECE global de las líneas: 0,004. El ECE del 1X2 es 0,015.
- El seguimiento revisa el **deterioro** en cada corrida con datos nuevos que el modelo no usó al entrenar. Solo alerta cuando todo el intervalo al 90 % indica que empeoró y hay al menos 50 partidos.

## 5. Alternativas evaluadas en la fase 7

Modelos por liga, LightGBM, CatBoost, un conjunto, el modelo sin árbitro, la recalibración y el peso aprendido: ver `docs/INFORME_MOTOR_FASE7.md`. Ninguna alternativa cumple el criterio de aprobación y el modelo de producción se mantiene.

## 6. Decisiones y pendientes

- La ampliación de mercados se aprobó automáticamente: las líneas existentes no empeoraron (−0,01 % en total) y agregó 30 líneas nuevas, 29 validadas y 1 marginal.
- Comparar con los modelos V2 de `research_local/` cuando estén disponibles.
- Agregar árbitros (API-Football) como variable y medir si mejora las tarjetas y las faltas.
