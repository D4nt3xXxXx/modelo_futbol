"""Porcentaje de acierto de cada ejecucion, para comparar una con otra.

Lo usan el cuaderno 8 (guarda una fila por ejecucion) y la aplicacion (muestra la evolucion).
Archivo: predicciones/historial_metricas.csv
"""
import os
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd

MERCADOS = ['goles', 'corners', 'amarillas', 'faltas']
LINEAS = {'goles': [1.5, 2.5, 3.5], 'corners': [8.5, 9.5, 10.5, 11.5], 'amarillas': [3.5, 4.5, 5.5], 'faltas': [20.5, 22.5, 24.5, 26.5]}
PRINCIPAL = {'goles': 2.5, 'corners': 9.5, 'amarillas': 4.5, 'faltas': 22.5}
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
            todos = []
            for y in MERCADOS:
                acc = [_aciertos(jug[f'p_{y}_mas_{ln}'], jug[f'r_{y}'], ln) for ln in LINEAS[y] if f'p_{y}_mas_{ln}' in jug]
                acc = pd.concat(acc) if acc else pd.Series(dtype=float)
                f[f'real_acierto_{y}'] = float(acc.mean()) if len(acc) else np.nan
                todos.append(acc)
                col = f'p_{y}_mas_{PRINCIPAL[y]}'
                if col in jug:
                    a = _aciertos(jug[col], jug[f'r_{y}'], PRINCIPAL[y])
                    f[f'real_acierto_{y}_principal'] = float(a.mean()) if len(a) else np.nan
            todos = pd.concat(todos)
            f['real_acierto_eventos'] = float(todos.mean()) if len(todos) else np.nan
    if bt is not None and len(bt):
        f['bt_partidos'] = int(bt['id_partido'].nunique()) if 'id_partido' in bt else len(bt)
        todos = []
        for y in MERCADOS:
            acc, mej = [], []
            for ln in LINEAS[y]:
                c, s = f'final_p_{y}_mas_{ln}', f'simple_p_{y}_mas_{ln}'
                if c not in bt: continue
                d = bt.dropna(subset=[c, f'real_{y}_total'])
                acc.append(_aciertos(d[c], d[f'real_{y}_total'], ln))
                if s in d:
                    d = d.dropna(subset=[s]); yy = (d[f'real_{y}_total'] > ln).astype(int)
                    mej.append((_ll(d[s], yy) - _ll(d[c], yy)) / _ll(d[s], yy))
            acc = pd.concat(acc) if acc else pd.Series(dtype=float)
            f[f'bt_acierto_{y}'] = float(acc.mean()) if len(acc) else np.nan
            f[f'bt_mejora_vs_simple_{y}'] = float(np.mean(mej)) if mej else np.nan
            todos.append(acc)
        todos = pd.concat(todos)
        f['bt_acierto_eventos'] = float(todos.mean()) if len(todos) else np.nan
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
