"""Validación del modelo (documento maestro, Bloque 8).

Todas las métricas salen de probabilidades congeladas antes de conocer el resultado: el backtest
cronológico del cuaderno 06 (una temporada se predice con modelos entrenados solo con las anteriores)
y las predicciones reales guardadas antes de cada partido.

Formato "largo": una fila por partido × mercado × línea con columnas
    fecha, liga, local, visita, mercado, linea, p (probabilidad de MÁS), real (cantidad), modelo
Con ese formato se calculan, por liga, mercado y línea:
    partidos, frecuencia real, probabilidad media, acierto, Brier, log loss, ECE (calibración),
    mejora frente al modelo simple y frente a la frecuencia histórica, y el estado de validación.
Además: error absoluto medio de las cantidades, evolución por temporada, detección de deterioro
con datos nuevos y comparación de modelos o versiones sobre los mismos partidos.
"""
import os

import numpy as np
import pandas as pd

import mercados as MK

EPS = 1e-4
CLAVE = ['fecha', 'liga', 'local', 'visita', 'mercado', 'linea']


# ---------------------------------------------------------------- conversión a formato largo
def largo_backtest(bt, modelo='final'):
    """Backtest del cuaderno 06 (columnas {modelo}_p_{mercado}_mas_{linea}) a formato largo."""
    pref = f'{modelo}_p_'
    partes = []
    base = pd.DataFrame({'fecha': pd.to_datetime(bt['Date']).dt.normalize(), 'liga': bt['liga'].values,
                         'local': bt['local'].values, 'visita': bt['visita'].values,
                         'temporada': bt['temporada'].values if 'temporada' in bt else np.nan})
    for c in bt.columns:
        if not (c.startswith(pref) and '_mas_' in c):
            continue
        mercado, linea = c[len(pref):].split('_mas_')
        real = f'real_{mercado}_total'
        if real not in bt:
            continue
        d = base.copy()
        d['mercado'], d['linea'], d['p'], d['real'] = mercado, float(linea), bt[c].values, bt[real].values
        esp = f'{modelo}_{mercado}_total'
        d['esperado'] = bt[esp].values if esp in bt else np.nan
        partes.append(d)
    if not partes:
        return pd.DataFrame(columns=CLAVE + ['p', 'real', 'esperado', 'modelo'])
    out = pd.concat(partes, ignore_index=True)
    out['modelo'] = modelo
    return out.dropna(subset=['p', 'real'])


def largo_predicciones(arch):
    """Predicciones reales (archivo de seguimiento: p_{mercado}_mas_{linea} y r_{mercado}) a formato largo."""
    a = arch.reset_index() if 'event_id' not in arch.columns else arch.copy()
    partes = []
    for c in a.columns:
        if not (c.startswith('p_') and '_mas_' in c):
            continue
        mercado, linea = c[2:].split('_mas_')
        if f'r_{mercado}' not in a:
            continue
        esp = f'{mercado}_total' if f'{mercado}_total' in a else (mercado if mercado in a else None)
        d = pd.DataFrame({'fecha': pd.to_datetime(a['fecha_utc'], utc=True, format='mixed').dt.tz_convert(None).dt.normalize(),
                          'liga': a['liga'], 'local': a['local'], 'visita': a['visita'], 'mercado': mercado,
                          'linea': float(linea), 'p': pd.to_numeric(a[c], errors='coerce'),
                          'real': pd.to_numeric(a[f'r_{mercado}'], errors='coerce'),
                          'esperado': pd.to_numeric(a[esp], errors='coerce') if esp else np.nan,
                          'event_id': a['event_id'] if 'event_id' in a else np.nan})
        partes.append(d)
    if not partes:
        return pd.DataFrame(columns=CLAVE + ['p', 'real', 'esperado', 'modelo'])
    out = pd.concat(partes, ignore_index=True).dropna(subset=['p', 'real'])
    out['modelo'] = 'produccion'
    return out


# ---------------------------------------------------------------- métricas
def _ll(p, y):
    p = np.clip(np.asarray(p, float), EPS, 1 - EPS)
    y = np.asarray(y, float)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def ece(p, y, bins=10):
    """Error de calibración esperado: diferencia media (ponderada) entre probabilidad y frecuencia por tramo."""
    p, y = np.asarray(p, float), np.asarray(y, float)
    if len(p) == 0:
        return np.nan
    tramo = np.minimum((p * bins).astype(int), bins - 1)
    total = 0.0
    for b in np.unique(tramo):
        m = tramo == b
        total += m.sum() * abs(p[m].mean() - y[m].mean())
    return float(total / len(p))


def frecuencia_historica(d):
    """Probabilidad de la frecuencia histórica de la línea: lo que pasó antes en esa liga (sin mirar el futuro)."""
    orden = d.sort_values('fecha', kind='stable')
    y = (orden['real'] > orden['linea']).astype(float)
    base = y.groupby([orden['liga'], orden['mercado'], orden['linea']]).transform(lambda s: s.expanding().mean().shift(1))
    return base.fillna(0.5).reindex(d.index)   # mismo orden que d


def metricas(d, por=('mercado', 'linea'), d_simple=None):
    """Tabla de métricas agrupada. d: formato largo de UN modelo. d_simple: el modelo simple, mismo formato."""
    d = d.copy()
    d['y'] = (d['real'] > d['linea']).astype(float)
    d['ll'] = _ll(d['p'], d['y'])
    d['brier'] = (d['p'] - d['y']) ** 2
    d['acierto'] = ((d['p'] >= .5) == (d['y'] == 1)).astype(float)
    d['ll_frecuencia'] = _ll(frecuencia_historica(d).values, d['y'].values)
    if d_simple is not None and len(d_simple):
        s = d_simple[['fecha', 'local', 'visita', 'mercado', 'linea', 'p']].rename(columns={'p': 'p_simple'})
        d = d.merge(s, on=['fecha', 'local', 'visita', 'mercado', 'linea'], how='left')
        d['ll_simple'] = _ll(d['p_simple'].fillna(d['p']), d['y'])
    por = list(por)
    filas = []
    for k, g in (d.groupby(por, sort=True) if por else [((), d)]):
        k = k if isinstance(k, tuple) else (k,)
        f = dict(zip(por, k))
        ll, llf = g['ll'].mean(), g['ll_frecuencia'].mean()
        f.update({'partidos': len(g), 'frecuencia_real': g['y'].mean(), 'prob_media': g['p'].mean(),
                  'acierto': g['acierto'].mean(), 'brier': g['brier'].mean(), 'log_loss': ll,
                  'log_loss_frecuencia': llf, 'mejora_vs_frecuencia': (llf - ll) / llf if llf else np.nan,
                  'ece': ece(g['p'], g['y'])})
        if 'll_simple' in g:
            lls = g['ll_simple'].mean()
            f.update({'log_loss_simple': lls, 'mejora_vs_simple': (lls - ll) / lls if lls else np.nan})
        f['estado'] = MK.estado_validacion(ll, llf, len(g)) if 'linea' in por else ''
        filas.append(f)
    return pd.DataFrame(filas)


def error_cantidades(bt, por=('mercado',)):
    """Error absoluto medio (y sesgo) de la cantidad esperada frente a la real, modelo final y simple."""
    filas = []
    for c in bt.columns:
        if not (c.startswith('real_') and c.endswith('_total')):
            continue
        mercado = c[len('real_'):-len('_total')]
        for modelo in ('final', 'simple', 'pred'):
            esp = f'{modelo}_{mercado}_total'
            if esp not in bt:
                continue
            d = pd.DataFrame({'liga': bt['liga'], 'temporada': bt.get('temporada'), 'mercado': mercado,
                              'modelo': modelo, 'err': bt[esp] - bt[c], 'real': bt[c]}).dropna(subset=['err'])
            filas.append(d)
    if not filas:
        return pd.DataFrame()
    d = pd.concat(filas, ignore_index=True)
    g = d.groupby(list(por) + ['modelo'])
    t = g.agg(partidos=('err', 'size'), mae=('err', lambda e: e.abs().mean()), sesgo=('err', 'mean'), media_real=('real', 'mean'))
    return t.reset_index().pivot_table(index=list(por), columns='modelo', values=['mae', 'sesgo']).round(3)


def calibracion(d, bins=10):
    """Probabilidad media y frecuencia real por tramo de probabilidad (para la gráfica de calibración)."""
    d = d.copy()
    d['y'] = (d['real'] > d['linea']).astype(float)
    d['tramo'] = np.minimum((d['p'] * bins).astype(int), bins - 1)
    t = d.groupby('tramo').agg(prob_media=('p', 'mean'), frecuencia_real=('y', 'mean'), partidos=('y', 'size')).reset_index()
    # intervalo de 90% de la frecuencia (binomial, aproximación normal) para ver si el desvío es ruido
    se = np.sqrt(t['frecuencia_real'] * (1 - t['frecuencia_real']) / t['partidos'].clip(lower=1))
    t['frecuencia_min'], t['frecuencia_max'] = (t['frecuencia_real'] - 1.645 * se).clip(0, 1), (t['frecuencia_real'] + 1.645 * se).clip(0, 1)
    return t


# ---------------------------------------------------------------- deterioro con datos nuevos
def deterioro(d_real, d_backtest, min_partidos=50, n_boot=2000, semilla=0):
    """¿El modelo rinde peor con partidos nuevos que en su backtest?

    Compara el log loss de las predicciones reales (hechas antes del partido) con el log loss que el
    backtest obtuvo en la MISMA línea. Diferencia > 0 = peor que lo esperado. El intervalo de 90% se
    obtiene remuestreando partidos (todas las líneas de un partido juntas). Alerta solo si todo el
    intervalo está por encima de 0 y hay al menos ``min_partidos`` partidos.
    """
    if d_real is None or not len(d_real):
        return {'estado': 'sin datos', 'partidos': 0}
    esperado = metricas(d_backtest, por=('mercado', 'linea'))[['mercado', 'linea', 'log_loss']].rename(columns={'log_loss': 'll_esperado'})
    r = d_real.copy()
    r['y'] = (r['real'] > r['linea']).astype(float)
    r['ll'] = _ll(r['p'], r['y'])
    r = r.merge(esperado, on=['mercado', 'linea'], how='inner')
    if not len(r):
        return {'estado': 'sin datos', 'partidos': 0}
    r['partido'] = r['fecha'].astype(str) + '|' + r['local'].astype(str) + '|' + r['visita'].astype(str)
    r['dif'] = r['ll'] - r['ll_esperado']
    por_partido = r.groupby('partido')['dif'].mean().values
    n = len(por_partido)
    media = float(por_partido.mean())
    rng = np.random.default_rng(semilla)
    boots = rng.choice(por_partido, size=(n_boot, n), replace=True).mean(axis=1) if n > 1 else np.array([media])
    lo, hi = float(np.quantile(boots, .05)), float(np.quantile(boots, .95))
    base = float(r['ll_esperado'].mean())
    if n < min_partidos:
        estado = 'muestra insuficiente'
    elif lo > 0:
        estado = 'deterioro'
    elif hi < 0:
        estado = 'mejor que el backtest'
    else:
        estado = 'en línea con el backtest'
    por_mercado = r.groupby('mercado').agg(partidos=('partido', 'nunique'), log_loss_real=('ll', 'mean'),
                                           log_loss_backtest=('ll_esperado', 'mean')).reset_index()
    por_mercado['diferencia'] = (por_mercado['log_loss_real'] - por_mercado['log_loss_backtest']) / por_mercado['log_loss_backtest']
    return {'estado': estado, 'partidos': n, 'lineas': len(r), 'diferencia': media / base if base else np.nan,
            'intervalo': (lo / base, hi / base) if base else (np.nan, np.nan), 'log_loss_real': float(r['ll'].mean()),
            'log_loss_backtest': base, 'por_mercado': por_mercado}


# ---------------------------------------------------------------- comparación de modelos y versiones
def comparar_modelos(largos, por=('mercado',)):
    """Compara modelos en los MISMOS partidos, mercados y líneas. largos: {nombre: formato largo}."""
    clave = ['fecha', 'local', 'visita', 'mercado', 'linea']
    comunes = None
    for d in largos.values():
        k = d[clave].drop_duplicates()
        comunes = k if comunes is None else comunes.merge(k, on=clave)
    if comunes is None or not len(comunes):
        return pd.DataFrame(), 0
    tablas = []
    for nombre, d in largos.items():
        x = d.merge(comunes, on=clave).drop_duplicates(clave)
        t = metricas(x, por=por)
        t.insert(0, 'modelo', nombre)
        tablas.append(t)
    n = comunes[['fecha', 'local', 'visita']].drop_duplicates().shape[0]
    return pd.concat(tablas, ignore_index=True), n


def largo_laboratorio(carpeta, variante):
    """Resultados del laboratorio (predicciones_congeladas.csv + resultados_reales.csv) a formato largo.

    variante: 'mezcla', 'xgb', 'simple' (V1/V2) o 'mercados_v3' (V3)."""
    pred = pd.read_csv(os.path.join(carpeta, 'predicciones_congeladas.csv'))
    real = pd.read_csv(os.path.join(carpeta, 'resultados_reales.csv'))
    d = pred.merge(real, on=['fecha', 'liga', 'local', 'visita'])
    partes = []
    for c in d.columns:
        if not c.startswith(variante + '_'):
            continue
        resto = c[len(variante) + 1:]
        if '_' not in resto:
            continue
        mercado, linea = resto.rsplit('_', 1)
        try:
            linea = float(linea)
        except ValueError:
            continue
        if f'real_{mercado}' not in d:
            continue
        partes.append(pd.DataFrame({'fecha': pd.to_datetime(d['fecha']).dt.normalize(), 'liga': d['liga'],
                                    'local': d['local'], 'visita': d['visita'], 'mercado': mercado, 'linea': linea,
                                    'p': d[c], 'real': d[f'real_{mercado}']}))
    out = pd.concat(partes, ignore_index=True).dropna(subset=['p', 'real']) if partes else pd.DataFrame()
    if len(out):
        out['modelo'] = variante
    return out


def versiones_guardadas(proy):
    """{nombre: ruta del backtest} del modelo activo y de las versiones guardadas en modelos_versiones/."""
    out = {}
    activo = os.path.join(proy, 'modelos', 'backtest_eventos.csv')
    if not os.path.exists(activo):
        activo = os.path.join(proy, 'datos', 'backtest_eventos.csv')
    if os.path.exists(activo):
        out['activo'] = activo
    carpeta = os.path.join(proy, 'modelos_versiones')
    if os.path.isdir(carpeta):
        for v in sorted(os.listdir(carpeta)):
            ruta = os.path.join(carpeta, v, 'backtest_eventos.csv')
            if os.path.exists(ruta):
                out[v] = ruta
    return out


# ---------------------------------------------------------------- resultado (1X2)
RESULTADOS = (('H', 'local'), ('D', 'empate'), ('A', 'visita'))


def largo_1x2_backtest(bt, modelo='final'):
    """Probabilidades 1X2 del backtest ({modelo}_p_1x2_local/empate/visita) y el resultado real (H/D/A)."""
    cols = [f'{modelo}_p_1x2_{n}' for _, n in RESULTADOS]
    if not set(cols + ['real_resultado']).issubset(bt.columns):
        return pd.DataFrame()
    d = pd.DataFrame({'fecha': pd.to_datetime(bt['Date']).dt.normalize(), 'liga': bt['liga'], 'local': bt['local'],
                      'visita': bt['visita'], 'temporada': bt['temporada'] if 'temporada' in bt else np.nan,
                      'pH': bt[cols[0]], 'pD': bt[cols[1]], 'pA': bt[cols[2]], 'real': bt['real_resultado']})
    d['modelo'] = modelo
    return d.dropna(subset=['pH', 'pD', 'pA', 'real'])


def largo_1x2_laboratorio(carpeta, variante):
    """1X2 del laboratorio: variante 'ensemble_v2' (V2), 'mezcla', 'dc', 'xgb' o 'simple'."""
    pred = pd.read_csv(os.path.join(carpeta, 'predicciones_congeladas.csv'))
    real = pd.read_csv(os.path.join(carpeta, 'resultados_reales.csv'))
    cols = [f'{variante}_{k}' for k, _ in RESULTADOS]
    if not set(cols).issubset(pred.columns) or 'real_HDA' not in real:
        return pd.DataFrame()
    d = pred.merge(real, on=['fecha', 'liga', 'local', 'visita'])
    out = pd.DataFrame({'fecha': pd.to_datetime(d['fecha']).dt.normalize(), 'liga': d['liga'], 'local': d['local'],
                        'visita': d['visita'], 'pH': d[cols[0]], 'pD': d[cols[1]], 'pA': d[cols[2]], 'real': d['real_HDA']})
    out['modelo'] = variante
    return out.dropna(subset=['pH', 'pD', 'pA', 'real'])


def metricas_1x2(d, por=()):
    """Acierto (resultado más probable), log loss, Brier (3 resultados), calibración y mejora vs frecuencia."""
    if d is None or not len(d):
        return pd.DataFrame()
    d = d.sort_values('fecha', kind='stable').copy()
    P = d[['pH', 'pD', 'pA']].to_numpy(float)
    P = P / P.sum(1, keepdims=True)
    Y = np.stack([(d['real'] == k).to_numpy() for k, _ in RESULTADOS], 1).astype(float)
    d['ll'] = -np.log(np.clip((P * Y).sum(1), 1e-12, None))
    d['brier'] = ((P - Y) ** 2).sum(1)
    d['acierto'] = (P.argmax(1) == Y.argmax(1)).astype(float)
    # frecuencia histórica de H/D/A en la liga con los partidos anteriores (sin mirar el futuro)
    F = np.stack([pd.Series(Y[:, j], index=d.index).groupby(d['liga']).transform(lambda s: s.expanding().mean().shift(1))
                  .to_numpy() for j in range(3)], 1)
    F = np.where(np.isnan(F), [[.45, .27, .28]], F)
    F = F / F.sum(1, keepdims=True)
    d['ll_frecuencia'] = -np.log(np.clip((F * Y).sum(1), 1e-12, None))
    for j, (k, _) in enumerate(RESULTADOS):
        d[f'p{k}_n'], d[f'y{k}'] = P[:, j], Y[:, j]
    por = list(por)
    filas = []
    for k, g in (d.groupby(por, sort=True) if por else [((), d)]):
        k = k if isinstance(k, tuple) else (k,)
        f = dict(zip(por, k))
        ll, llf = g['ll'].mean(), g['ll_frecuencia'].mean()
        f.update({'partidos': len(g), 'local_real': g['yH'].mean(), 'empate_real': g['yD'].mean(), 'visita_real': g['yA'].mean(),
                  'acierto': g['acierto'].mean(), 'brier': g['brier'].mean(), 'log_loss': ll, 'log_loss_frecuencia': llf,
                  'mejora_vs_frecuencia': (llf - ll) / llf if llf else np.nan,
                  'ece': float(np.mean([ece(g[f'p{r}_n'], g[f'y{r}']) for r, _ in RESULTADOS]))})
        filas.append(f)
    return pd.DataFrame(filas)


def comparar_1x2(largos, por=()):
    """Compara modelos de 1X2 en los MISMOS partidos. largos: {nombre: largo_1x2_*}."""
    clave = ['fecha', 'local', 'visita']
    comunes = None
    for d in largos.values():
        if d is None or not len(d):
            return pd.DataFrame(), 0
        k = d[clave].drop_duplicates()
        comunes = k if comunes is None else comunes.merge(k, on=clave)
    if comunes is None or not len(comunes):
        return pd.DataFrame(), 0
    tablas = []
    for nombre, d in largos.items():
        t = metricas_1x2(d.merge(comunes, on=clave).drop_duplicates(clave), por=por)
        t.insert(0, 'modelo', nombre)
        tablas.append(t)
    return pd.concat(tablas, ignore_index=True), len(comunes)
