"""Porcentaje de acierto de cada ejecucion, para comparar una con otra.

Lo usan el cuaderno 8 (guarda una fila por ejecucion) y la aplicacion (muestra la evolucion).
Archivo: predicciones/historial_metricas.csv
"""
import os
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd

import mercados as MK

# Para que las ejecuciones se puedan comparar en el tiempo, los cuatro mercados originales se miden
# siempre con sus lineas originales (y 'eventos' es el total de esas lineas). Los mercados nuevos de la
# seccion 12 (rojas, remates, remates al arco, corners por equipo) se miden con todas sus lineas, y
# 'todos' es el total de todo lo que tenga prediccion y resultado.
LINEAS_ORIGINALES = {'goles': [1.5, 2.5, 3.5], 'corners': [8.5, 9.5, 10.5, 11.5], 'amarillas': [3.5, 4.5, 5.5],
                     'faltas': [20.5, 22.5, 24.5, 26.5]}
LINEAS = {**{y: MK.LINEAS[y] for y in MK.OBJETIVOS}, **LINEAS_ORIGINALES,
          **{f'{y}_{lado}': lns for y, lns in MK.LINEAS_EQUIPO.items() for lado in ('local', 'visita')}}
MERCADOS = list(LINEAS)
PRINCIPAL = MK.LINEA_PRINCIPAL
COL_TZ = timezone(timedelta(hours=-5))


def _aciertos(p, real, ln):
    ok = p.notna() & real.notna()
    return ((p[ok] >= .5) == (real[ok] > ln)).astype(float)


def _ll(p, y):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))


def calcular(arch=None, bt=None):
    """arch: una fila por partido con p_*_mas_*, r_* y p_local/empate/visita. bt: backtest_eventos.csv."""
    f = {}
    if arch is not None and len(arch):
        jug = arch[arch['r_goles_local'].notna() & arch['r_goles_visita'].notna()].copy()
        f['partidos_evaluados'] = len(jug)
        if len(jug):
            jug['r_goles'] = jug['r_goles_local'] + jug['r_goles_visita']
            fav = jug[['p_local', 'p_empate', 'p_visita']].idxmax(axis=1).str[2:]
            real = np.select([jug['r_goles_local'] > jug['r_goles_visita'], jug['r_goles_local'] == jug['r_goles_visita']], ['local', 'empate'], 'visita')
            f['real_acierto_1x2'] = float((fav == real).mean())
            originales, todos = [], []
            for y in MERCADOS:
                if f'r_{y}' not in jug: continue
                acc = [_aciertos(jug[f'p_{y}_mas_{ln}'], jug[f'r_{y}'], ln) for ln in LINEAS[y] if f'p_{y}_mas_{ln}' in jug]
                acc = pd.concat(acc) if acc else pd.Series(dtype=float)
                if not len(acc): continue
                f[f'real_acierto_{y}'] = float(acc.mean())
                todos.append(acc)
                if y in LINEAS_ORIGINALES: originales.append(acc)
                col = f'p_{y}_mas_{PRINCIPAL.get(y)}'
                if col in jug:
                    a = _aciertos(jug[col], jug[f'r_{y}'], PRINCIPAL[y])
                    f[f'real_acierto_{y}_principal'] = float(a.mean()) if len(a) else np.nan
            if originales: f['real_acierto_eventos'] = float(pd.concat(originales).mean())
            if todos: f['real_acierto_todos'] = float(pd.concat(todos).mean())
    if bt is not None and len(bt):
        f['bt_partidos'] = int(bt['id_partido'].nunique()) if 'id_partido' in bt else len(bt)
        originales, todos = [], []
        for y in MERCADOS:
            acc, mej = [], []
            for ln in LINEAS[y]:
                c, s_ = f'final_p_{y}_mas_{ln}', f'simple_p_{y}_mas_{ln}'
                if c not in bt or f'real_{y}_total' not in bt: continue
                d = bt.dropna(subset=[c, f'real_{y}_total'])
                acc.append(_aciertos(d[c], d[f'real_{y}_total'], ln))
                if s_ in d:
                    d = d.dropna(subset=[s_]); yy = (d[f'real_{y}_total'] > ln).astype(int)
                    mej.append((_ll(d[s_], yy) - _ll(d[c], yy)) / _ll(d[s_], yy))
            if not acc: continue
            acc = pd.concat(acc)
            f[f'bt_acierto_{y}'] = float(acc.mean())
            f[f'bt_mejora_vs_simple_{y}'] = float(np.mean(mej)) if mej else np.nan
            todos.append(acc)
            if y in LINEAS_ORIGINALES: originales.append(acc)
        if originales: f['bt_acierto_eventos'] = float(pd.concat(originales).mean())
        if todos: f['bt_acierto_todos'] = float(pd.concat(todos).mean())
    return f


def registrar(ruta, fila, tipo='seguimiento'):
    """Agrega una fila al historial de metricas (si cambian las columnas, reescribe el archivo completo)."""
    fila = {'fecha': datetime.now(COL_TZ).strftime('%Y-%m-%d %H:%M'), 'tipo': tipo, **fila}
    nuevo = pd.DataFrame([fila])
    if os.path.exists(ruta):
        nuevo = pd.concat([pd.read_csv(ruta), nuevo], ignore_index=True)
    nuevo.to_csv(ruta, index=False)
    return nuevo


def comparar(df, i, j):
    """Diferencia en puntos porcentuales entre la ejecucion i y la j (por posicion)."""
    cols = [c for c in df.columns if 'acierto' in c or 'mejora' in c]
    return (df.iloc[i][cols].astype(float) - df.iloc[j][cols].astype(float)) * 100
