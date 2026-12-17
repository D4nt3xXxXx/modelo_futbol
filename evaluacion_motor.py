"""Evaluación del motor predictivo (fase 7, Bloque 3 del documento maestro).

Reproduce el backtest del cuaderno 06 (modelos del TOTAL del partido, temporada por temporada desde
2022/23, sin información futura) y compara alternativas EN LOS MISMOS PARTIDOS:

    produccion   XGBoost global + modelo simple 50/50 (lo que hay hoy)
    por_liga     un XGBoost por liga (modelos especializados) + simple 50/50
    lightgbm     LightGBM Poisson global + simple 50/50
    catboost     CatBoost Poisson global + simple 50/50
    conjunto     promedio XGBoost + LightGBM + CatBoost, + simple 50/50
    sin_arbitro  producción evaluada SIN el árbitro (como pasa en la inferencia cuando no se conoce)
    robusto      producción entrenada ocultando el árbitro en parte de las filas, evaluada sin árbitro
    calibrado    producción + recalibración Platt por línea, ajustada solo con temporadas anteriores
    peso_aprendido  producción con el peso XGBoost/simple elegido con temporadas anteriores

Métrica: log loss medio de todas las líneas de cada mercado (menor es mejor). Una diferencia se
considera real solo si el intervalo de bootstrap pareado por partido al 90 % no incluye 0.

Uso:  python evaluacion_motor.py [--variantes produccion,por_liga,...] [--salida docs/evaluacion_motor]
Tarda ~10-20 minutos con todas las variantes. No cambia ningún modelo.
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

PROY = os.environ.get('MODELO_PROY', os.path.dirname(os.path.abspath(__file__)))
if PROY not in sys.path:
    sys.path.insert(0, PROY)
import mercados as MK  # noqa: E402

OBJETIVOS = MK.OBJETIVOS
NO_SON_VARIABLES = {
    'id_partido', 'event_id', 'Date', 'liga', 'temporada', 'equipo', 'rival', 'team_id', 'rival_id', 'arbitro_nombre',
    'goles', 'goles_c', 'corners', 'corners_c', 'amarillas', 'amarillas_c', 'rojas', 'rojas_c', 'faltas', 'faltas_c',
    'tiros', 'tiros_c', 'a_puerta', 'a_puerta_c', 'posesion', 'centros', 'fueras_lugar', 'entradas', 'intercepciones', 'balones_largos'}
PARAMS_XGB = dict(objective='count:poisson', n_estimators=500, learning_rate=0.03, max_depth=4, min_child_weight=30,
                  subsample=0.8, colsample_bytree=0.6, reg_lambda=5.0, max_delta_step=0.7, n_jobs=2, random_state=0)
PARAMS_LGB = dict(objective='poisson', n_estimators=500, learning_rate=0.03, num_leaves=15, min_child_samples=30,
                  subsample=0.8, subsample_freq=1, colsample_bytree=0.6, reg_lambda=5.0, verbose=-1, n_jobs=2, random_state=0)
PARAMS_CB = dict(loss_function='Poisson', iterations=500, learning_rate=0.05, depth=4, l2_leaf_reg=5.0, verbose=0,
                 thread_count=2, random_seed=0)
PRIMERA_PRUEBA = '2022/23'


# ------------------------------------------------------------------ datos (igual que el cuaderno 06)
def cargar(proy=PROY):
    tp = pd.read_csv(os.path.join(proy, 'datos', 'variables_eventos.csv.gz'), parse_dates=['Date'], low_memory=False)
    variables = [c for c in tp.columns if c not in NO_SON_VARIABLES and pd.api.types.is_numeric_dtype(tp[c])]
    tp = tp.dropna(subset=OBJETIVOS).reset_index(drop=True)
    nuevas = {}
    for y in OBJETIVOS:
        nuevas[f'simple_{y}'] = tp[[c for c in MK.columnas_simple(y) if c]].mean(axis=1)
        nuevas[f'{y}_total'] = tp[y] + tp[f'{y}_c']
    tp = pd.concat([tp, pd.DataFrame(nuevas)], axis=1)
    partido = tp[tp['es_local'] == 1].copy()
    vis = tp[tp['es_local'] == 0].set_index('id_partido')
    for y in OBJETIVOS:
        partido[f'simple_{y}_total'] = partido[f'simple_{y}'].values + partido['id_partido'].map(vis[f'simple_{y}']).values
    partido['previos_min'] = np.minimum(partido['partidos_previos'].values, partido['id_partido'].map(vis['partidos_previos']).values)
    return partido.reset_index(drop=True), variables


def columnas_arbitro(variables):
    return [c for c in variables if c.startswith('arb_')]


# ------------------------------------------------------------------ modelos
def _modelo(tipo):
    if tipo == 'xgb':
        import xgboost as xgb
        return xgb.XGBRegressor(**PARAMS_XGB)
    if tipo == 'lgb':
        import lightgbm as lgb
        return lgb.LGBMRegressor(**PARAMS_LGB)
    if tipo == 'cb':
        import catboost as cb
        return cb.CatBoostRegressor(**PARAMS_CB)
    raise ValueError(tipo)


def walk_forward(partido, variables, tipos=('xgb',), por_liga=False, ocultar_arbitro_prueba=False,
                 enmascarar_arbitro_entreno=0.0, temporadas=None, aviso=print):
    """Predicción del total de cada mercado, temporada por temporada (entrena solo con temporadas anteriores).

    Devuelve DataFrame indexado como ``partido`` con columnas pred_{y}_total para las temporadas de prueba."""
    temporadas = temporadas or sorted(t for t in partido['temporada'].unique() if t >= PRIMERA_PRUEBA)
    arb = columnas_arbitro(variables)
    rng = np.random.default_rng(0)
    salida = pd.DataFrame(index=partido.index)
    for temp in temporadas:
        t0 = time.time()
        grupos = [(None, partido)] if not por_liga else list(partido.groupby('liga'))
        for liga, base in grupos:
            ent = base[base['temporada'] < temp]
            pr = base[base['temporada'] == temp]
            if pr.empty:
                continue
            X_ent, X_pr = ent[variables].copy(), pr[variables].copy()
            if enmascarar_arbitro_entreno:
                ocultar = rng.random(len(X_ent)) < enmascarar_arbitro_entreno
                X_ent.loc[ocultar, arb] = np.nan
            if ocultar_arbitro_prueba:
                X_pr[arb] = np.nan
            for y in OBJETIVOS:
                preds = []
                for tipo in tipos:
                    m = _modelo(tipo)
                    m.fit(X_ent, ent[f'{y}_total'])
                    preds.append(np.asarray(m.predict(X_pr), dtype=float))
                salida.loc[pr.index, f'pred_{y}_total'] = np.mean(preds, axis=0)
        aviso(f'  {temp}: {time.time() - t0:.0f} s')
    return salida


def alfas(partido):
    """Dispersión de cada total (binomial negativa), solo con temporadas anteriores a la primera de prueba."""
    ent0 = partido[partido['temporada'] < PRIMERA_PRUEBA]
    return {y: MK.dispersion(ent0[f'simple_{y}_total'], ent0[f'{y}_total']) for y in OBJETIVOS}


def backtest(partido, pred, alfa, peso=0.5):
    """Formato del cuaderno 06 (final_p_{y}_mas_{ln}) para las filas con predicción. peso: dict o número (peso de XGBoost)."""
    filas = partido.loc[pred.dropna(how='all').index]
    pr = pred.loc[filas.index]
    out = {'Date': filas['Date'].values, 'liga': filas['liga'].values, 'local': filas['equipo'].values, 'visita': filas['rival'].values,
           'temporada': filas['temporada'].values, 'id_partido': filas['id_partido'].values, 'previos_min': filas['previos_min'].values}
    for y in OBJETIVOS:
        w = peso[y] if isinstance(peso, dict) else peso
        w = w if isinstance(w, pd.Series) is False else w.loc[filas.index].values
        mu_x = pr[f'pred_{y}_total'].values.astype(float)
        mu_s = filas[f'simple_{y}_total'].values.astype(float)
        mu = w * mu_x + (1 - w) * np.where(np.isnan(mu_s), mu_x, mu_s)
        out[f'real_{y}_total'] = filas[f'{y}_total'].values
        out[f'final_{y}_total'] = mu
        for ln in MK.LINEAS[y]:
            out[f'final_p_{y}_mas_{ln}'] = MK.p_mas_de(mu, ln, alfa[y])
    return pd.DataFrame(out)


# ------------------------------------------------------------------ comparación
def perdida_por_partido(bt):
    """Log loss medio de las líneas de cada mercado, por partido: DataFrame id_partido x mercado."""
    cols = {}
    for y in OBJETIVOS:
        ll = []
        for ln in MK.LINEAS[y]:
            p = np.clip(bt[f'final_p_{y}_mas_{ln}'].values, 1e-4, 1 - 1e-4)
            r = (bt[f'real_{y}_total'].values > ln).astype(float)
            ll.append(-(r * np.log(p) + (1 - r) * np.log(1 - p)))
        cols[y] = np.mean(ll, axis=0)
    return pd.DataFrame(cols, index=bt['id_partido'].values)


def comparar(perdidas, base='produccion', n_boot=2000, semilla=0):
    """Tabla: log loss por mercado de cada variante y diferencia con la base (IC 90 % por bootstrap pareado)."""
    rng = np.random.default_rng(semilla)
    comunes = None
    for v in perdidas.values():
        comunes = v.index if comunes is None else comunes.intersection(v.index)
    b = perdidas[base].loc[comunes]
    idx = rng.integers(0, len(comunes), size=(n_boot, len(comunes)))
    filas = []
    for nombre, v in perdidas.items():
        v = v.loc[comunes]
        for y in list(OBJETIVOS) + ['todos']:
            a = v.mean(axis=1).values if y == 'todos' else v[y].values
            c = b.mean(axis=1).values if y == 'todos' else b[y].values
            d = a - c
            boots = d[idx].mean(axis=1)
            lo, hi = np.quantile(boots, [.05, .95])
            filas.append({'variante': nombre, 'mercado': y, 'log_loss': a.mean(), 'dif_vs_base': d.mean(),
                          'mejora_%': -d.mean() / c.mean() * 100, 'ic90_bajo': lo, 'ic90_alto': hi,
                          'veredicto': 'mejor' if hi < 0 else ('peor' if lo > 0 else 'igual'), 'partidos': len(d)})
    return pd.DataFrame(filas), len(comunes)


def frecuencia_historica(bt):
    """Pérdida de la frecuencia histórica de cada línea en la liga (partidos anteriores), en el mismo formato."""
    bt = bt.sort_values('Date')
    cols = {}
    for y in OBJETIVOS:
        ll = []
        for ln in MK.LINEAS[y]:
            r = pd.Series((bt[f'real_{y}_total'].values > ln).astype(float), index=bt.index)
            p = r.groupby(bt['liga']).transform(lambda s: s.expanding().mean().shift(1)).fillna(.5).clip(1e-4, 1 - 1e-4)
            ll.append(-(r * np.log(p) + (1 - r) * np.log(1 - p)).values)
        cols[y] = np.mean(ll, axis=0)
    return pd.DataFrame(cols, index=bt['id_partido'].values)


# ------------------------------------------------------------------ calibración y peso aprendidos (solo con el pasado)
def recalibrar(bt):
    """Platt por mercado y línea: para cada temporada se ajusta con las temporadas de prueba anteriores."""
    from sklearn.linear_model import LogisticRegression
    bt = bt.copy()
    temps = sorted(bt['temporada'].unique())
    for y in OBJETIVOS:
        for ln in MK.LINEAS[y]:
            col = f'final_p_{y}_mas_{ln}'
            p = np.clip(bt[col].values, 1e-4, 1 - 1e-4)
            z = np.log(p / (1 - p)).reshape(-1, 1)
            r = (bt[f'real_{y}_total'].values > ln).astype(int)
            nuevo = np.full(len(bt), np.nan)
            for t in temps[1:]:
                ent, pr = (bt['temporada'] < t).values, (bt['temporada'] == t).values
                if len(set(r[ent])) < 2:
                    continue
                lr = LogisticRegression(C=1.0).fit(z[ent], r[ent])
                nuevo[pr] = lr.predict_proba(z[pr])[:, 1]
            bt[col] = nuevo
    return bt.dropna(subset=[f'final_p_{OBJETIVOS[0]}_mas_{MK.LINEAS[OBJETIVOS[0]][0]}'])


def peso_aprendido(partido, pred, alfa, grilla=np.linspace(0, 1, 11)):
    """Peso XGBoost/simple por mercado y temporada, elegido con las temporadas de prueba anteriores."""
    temps = sorted(partido.loc[pred.dropna(how='all').index, 'temporada'].unique())
    pesos = {y: pd.Series(np.nan, index=partido.index) for y in OBJETIVOS}
    pierde = {w: perdida_por_partido(backtest(partido, pred, alfa, peso=w)) for w in grilla}
    temp_partido = partido.set_index('id_partido')['temporada']
    elegidos = {}
    for t in temps[1:]:
        for y in OBJETIVOS:
            ll = {w: pierde[w][y][temp_partido.loc[pierde[w].index].values < t].mean() for w in grilla}
            w = min(ll, key=ll.get)
            elegidos.setdefault(y, {})[t] = float(w)
            pesos[y].loc[partido.index[partido['temporada'] == t]] = w
    return pesos, elegidos


# ------------------------------------------------------------------ información insuficiente
def por_historia(bt, perdida_modelo, perdida_frec, cortes=(0, 5, 10, 20, 40, 10_000)):
    """Log loss del modelo y de la frecuencia según los partidos previos del equipo con menos historia."""
    h = pd.Series(bt['previos_min'].values, index=bt['id_partido'].values)
    tramo = pd.cut(h, cortes, right=False, labels=[f'{a}-{b - 1}' if b < 10_000 else f'{a}+' for a, b in zip(cortes[:-1], cortes[1:])])
    m, f = perdida_modelo.mean(axis=1), perdida_frec.loc[perdida_modelo.index].mean(axis=1)
    t = pd.DataFrame({'tramo': tramo.loc[m.index].values, 'modelo': m.values, 'frecuencia': f.values})
    out = t.groupby('tramo', observed=True).agg(partidos=('modelo', 'size'), log_loss_modelo=('modelo', 'mean'),
                                                log_loss_frecuencia=('frecuencia', 'mean'))
    out['mejora_vs_frecuencia_%'] = (out['log_loss_frecuencia'] - out['log_loss_modelo']) / out['log_loss_frecuencia'] * 100
    return out.reset_index()


# ------------------------------------------------------------------ programa
VARIANTES = ['produccion', 'por_liga', 'lightgbm', 'catboost', 'conjunto', 'sin_arbitro', 'robusto', 'calibrado', 'peso_aprendido']


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--variantes', default=','.join(VARIANTES))
    ap.add_argument('--salida', default=os.path.join(PROY, 'docs', 'evaluacion_motor'))
    ap.add_argument('--cache', default=os.path.join(PROY, 'laboratorio_resultados', 'evaluacion_motor'))
    a = ap.parse_args(argv)
    os.makedirs(a.salida, exist_ok=True); os.makedirs(a.cache, exist_ok=True)
    pedidas = a.variantes.split(',')
    partido, variables = cargar()
    alfa = alfas(partido)
    print(f'{len(partido)} partidos, {len(variables)} variables, {len(columnas_arbitro(variables))} del árbitro')

    def predicciones(nombre, **kw):
        ruta = os.path.join(a.cache, f'pred_{nombre}.csv.gz')
        if os.path.exists(ruta):
            return pd.read_csv(ruta, index_col=0)
        print(f'Entrenando {nombre} ...')
        p = walk_forward(partido, variables, **kw)
        p.to_csv(ruta)
        return p

    preds = {'produccion': predicciones('produccion')}
    if 'por_liga' in pedidas: preds['por_liga'] = predicciones('por_liga', por_liga=True)
    if 'lightgbm' in pedidas or 'conjunto' in pedidas: preds['lightgbm'] = predicciones('lightgbm', tipos=('lgb',))
    if 'catboost' in pedidas or 'conjunto' in pedidas: preds['catboost'] = predicciones('catboost', tipos=('cb',))
    if 'conjunto' in pedidas:
        preds['conjunto'] = (preds['produccion'] + preds['lightgbm'] + preds['catboost']) / 3
    if 'sin_arbitro' in pedidas: preds['sin_arbitro'] = predicciones('sin_arbitro', ocultar_arbitro_prueba=True)
    if 'robusto' in pedidas:
        preds['robusto'] = predicciones('robusto', ocultar_arbitro_prueba=True, enmascarar_arbitro_entreno=0.5)

    bts = {k: backtest(partido, v, alfa) for k, v in preds.items() if k in pedidas or k == 'produccion'}
    perdidas = {k: perdida_por_partido(v) for k, v in bts.items()}
    tabla, n = comparar(perdidas)
    tabla.to_csv(os.path.join(a.salida, 'comparacion_modelos.csv'), index=False)
    print(f'\nComparación en {n} partidos comunes (log loss medio de las líneas; negativo = mejor que producción):')
    print(tabla[tabla['mercado'] == 'todos'][['variante', 'log_loss', 'mejora_%', 'ic90_bajo', 'ic90_alto', 'veredicto']].round(4).to_string(index=False))

    # sin_arbitro vs robusto: los dos evaluados sin árbitro (lo justo es compararlos entre sí)
    if {'sin_arbitro', 'robusto'} <= set(perdidas):
        t2, n2 = comparar({k: perdidas[k] for k in ('sin_arbitro', 'robusto')}, base='sin_arbitro')
        t2.to_csv(os.path.join(a.salida, 'arbitro_desconocido.csv'), index=False)
        print('\nCon árbitro desconocido: robusto frente a producción')
        print(t2[t2.variante == 'robusto'][['mercado', 'log_loss', 'mejora_%', 'ic90_bajo', 'ic90_alto', 'veredicto']].round(4).to_string(index=False))

    # calibración y peso aprendido: se evalúan desde la segunda temporada de prueba
    extra = {}
    if 'calibrado' in pedidas:
        extra['calibrado'] = perdida_por_partido(recalibrar(bts['produccion']))
    if 'peso_aprendido' in pedidas:
        pesos, elegidos = peso_aprendido(partido, preds['produccion'], alfa)
        json.dump(elegidos, open(os.path.join(a.salida, 'pesos_aprendidos.json'), 'w'), indent=1)
        bt_w = backtest(partido, preds['produccion'], alfa, peso=pesos)
        extra['peso_aprendido'] = perdida_por_partido(bt_w.dropna(subset=['final_goles_total']))
    if extra:
        t3, n3 = comparar({'produccion': perdidas['produccion'], **extra})
        t3.to_csv(os.path.join(a.salida, 'calibracion_y_peso.csv'), index=False)
        print(f'\nCalibración y peso aprendido ({n3} partidos desde la segunda temporada de prueba):')
        print(t3[t3.mercado == 'todos'][['variante', 'log_loss', 'mejora_%', 'ic90_bajo', 'ic90_alto', 'veredicto']].round(4).to_string(index=False))

    # información insuficiente
    frec = frecuencia_historica(bts['produccion'])
    h = por_historia(bts['produccion'], perdidas['produccion'], frec)
    h.to_csv(os.path.join(a.salida, 'por_historia.csv'), index=False)
    print('\nSegún la historia del equipo con menos partidos previos en la base:')
    print(h.round(4).to_string(index=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
