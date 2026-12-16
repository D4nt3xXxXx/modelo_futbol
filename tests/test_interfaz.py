"""Pruebas de interfaz.py (fase 5): columnas de estadísticas por mercado, centro de control e historial."""
import json
import os
import sys
from datetime import datetime

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import interfaz as I  # noqa: E402
import mercados as MK  # noqa: E402
import prueba_diaria as PD  # noqa: E402

CFG = {'validacion': {'goles': {'2.5': {'estado': 'validado'}}, 'rojas': {'0.5': {'estado': 'marginal'}},
                      'ambos_marcan': {'0.5': {'estado': 'validado'}}},
       'validacion_liga': {'LaLiga': {'rojas': {'0.5': 'no supera la frecuencia histórica'}}}}


def test_validacion_por_liga_y_total():
    assert I.validacion_seleccion(CFG, 'LaLiga', 'rojas', 0.5) == 'No supera la frecuencia histórica'
    assert I.validacion_seleccion(CFG, 'Ligue 1', 'rojas', 0.5) == 'Marginal (mejora < 1 %) (todas las ligas)'
    assert I.validacion_seleccion(CFG, None, 'goles', 2.5) == 'Validado'
    assert I.validacion_seleccion(CFG, 'LaLiga', 'ambos_marcan', None).startswith('Validado')
    assert I.validacion_seleccion(CFG, 'LaLiga', 'tiros', 23.5) == 'Sin validación registrada'
    assert I.validacion_seleccion(CFG, 'LaLiga', '1X2', None, {'LaLiga': 'validado'}) == 'Validado'
    assert I.validacion_seleccion(CFG, 'LaLiga', 'doble_oportunidad', None, {'total': 'marginal'}).endswith('(derivado del 1X2)')
    assert I.validacion_seleccion({}, 'LaLiga', '1X2', None, {}) == 'Sin validación registrada'


def test_validacion_1x2_desde_backtest():
    rng = np.random.default_rng(0)
    n = 900
    real = rng.choice(['H', 'D', 'A'], n, p=[.45, .27, .28])
    pH = np.where(real == 'H', .6, .3)                 # un modelo con información
    bt = pd.DataFrame({'Date': pd.date_range('2023-01-01', periods=n), 'liga': 'LaLiga', 'local': 'a', 'visita': 'b',
                       'final_p_1x2_local': pH, 'final_p_1x2_empate': .25, 'final_p_1x2_visita': 1 - pH - .25, 'real_resultado': real})
    v = I.validacion_1x2(bt)
    assert v['LaLiga'] == 'validado' and v['total'] == 'validado'
    assert I.validacion_1x2(bt.drop(columns='real_resultado')) == {}


def _pred():
    return pd.DataFrame([{'event_id': '1', 'liga': 'LaLiga', 'competicion': 'LaLiga', 'local': 'Real Madrid', 'visita': 'Getafe',
                          'fecha_utc': pd.Timestamp('2026-12-20 20:00', tz='UTC'), 'generado_utc': pd.Timestamp('2026-12-16 12:00', tz='UTC'),
                          'p_local': .7, 'p_empate': .2, 'p_visita': .1, 'p_ambos_marcan': .45, 'p_goles_mas_2.5': .55, 'p_rojas_mas_0.5': .2,
                          'p_corners_local_mas_4.5': .6}])


def _hist(n_casa=12, n_fuera=3):
    filas = [{'Date': pd.Timestamp('2025-01-01') + pd.Timedelta(days=i), 'liga': 'LaLiga', 'HomeTeam': 'Real Madrid', 'AwayTeam': f'x{i}',
              'FTHG': 2, 'FTAG': 1, 'HC': 6, 'AC': 3, 'HR': 0, 'AR': 0} for i in range(n_casa)]
    filas += [{'Date': pd.Timestamp('2025-06-01') + pd.Timedelta(days=i), 'liga': 'LaLiga', 'HomeTeam': f'y{i}', 'AwayTeam': 'Getafe',
               'FTHG': 0, 'FTAG': 0, 'HC': 4, 'AC': 2, 'HR': 1, 'AR': 0} for i in range(n_fuera)]
    h = pd.DataFrame(filas)
    from cuotas import equipo
    h['home_key'], h['away_key'] = h.HomeTeam.map(equipo), h.AwayTeam.map(equipo)
    return h


def test_enriquecer_agrega_columnas_de_la_seccion_11():
    d = PD.all_markets(_pred(), _hist())
    e = I.enriquecer(d, CFG, {'LaLiga': 'validado'}, {'1': 'LaLiga'})
    for c in ('fuente', 'fuente_historico', 'metodo', 'validacion', 'muestra_suficiente', 'historico_local', 'historico_visita', 'n_local', 'n_visita'):
        assert c in e
    rojas = e[(e.mercado == 'rojas') & (e.lado == 'Más')].iloc[0]
    assert rojas.validacion == 'No supera la frecuencia histórica' and 'binomial negativa' in rojas.metodo
    assert e[e.mercado == '1X2'].metodo.iloc[0].startswith('Matriz de marcadores')
    assert e[e.mercado == 'corners_local'].metodo.iloc[0].startswith('XGBoost (Poisson) por equipo')
    assert not e.muestra_suficiente.any()                      # el visitante solo tiene 3 partidos fuera


def test_aviso_de_informacion_insuficiente():
    e = I.enriquecer(PD.all_markets(_pred(), _hist(n_casa=12, n_fuera=3)), CFG)
    aviso = I.sin_informacion(e)
    assert list(aviso) == ['1'] and 'visitante tiene 3 partidos fuera' in aviso['1']
    assert I.sin_informacion(I.enriquecer(PD.all_markets(_pred(), _hist(12, 12)), CFG)) == {}


def test_nombres_sin_terminos_tecnicos():
    for y in MK.OBJETIVOS:
        assert '_' not in MK.nombre(y)
    for v in PD.LABELS.values():
        assert '_' not in v
    d = PD.all_markets(_pred(), _hist())
    for txt in d.seleccion:
        assert '_' not in txt and 'btts' not in txt.lower() and 'result' not in txt.lower()


def test_historial_reciente_y_racha():
    ep = pd.DataFrame({'fecha_utc': pd.to_datetime(['2026-11-01', '2026-11-08', '2026-11-15', '2026-12-30'], utc=True),
                       'local': ['A', 'B', 'A', 'A'], 'visita': ['B', 'A', 'C', 'B'], 'liga': 'LaLiga',
                       'goles_local': [2, 1, 0, np.nan], 'goles_visita': [0, 1, 3, np.nan]})
    h = I.historial_reciente(ep, 'A', pd.Timestamp('2026-12-01', tz='UTC'))
    assert list(h['resultado']) == ['P', 'E', 'G'] and list(h['condicion']) == ['Local', 'Visitante', 'Local']
    assert I.racha(h) == 'P E G' and I.racha(pd.DataFrame()) == '—'


def test_centro_de_control(tmp_path):
    p = tmp_path
    for c in ('datos', 'predicciones', 'modelos', 'logs', 'respaldos'):
        (p / c).mkdir()
    ahora = datetime(2026, 12, 16, 18, 0)
    pd.DataFrame({'event_id': ['1', '2', '3'], 'fecha_utc': ['2026-12-18T15:00Z', '2026-12-19T15:00Z', '2027-01-30T15:00Z'],
                  'liga': 'LaLiga', 'local': ['a', 'c', 'e'], 'visita': ['b', 'd', 'f']}).to_csv(p / 'datos' / 'espn_proximos.csv', index=False)
    pd.DataFrame({'event_id': ['1'], 'generado': ['2026-12-16_1200']}).to_csv(p / 'predicciones' / 'historial_predicciones.csv', index=False)
    (p / 'predicciones' / 'pred_2026-12-16_1200.csv').write_text('x')
    json.dump({'lineas': {'goles': [2.5]}, 'validacion': {'goles': {'2.5': {'estado': 'no supera la frecuencia histórica'}}}},
              open(p / 'modelos' / 'config.json', 'w'))
    (p / 'modelos' / 'xgb_goles.json').write_text('{}')
    pd.DataFrame({'inicio': ['2026-12-16 11:00:00'], 'tarea': ['prediccion'], 'estado': ['error'], 'segundos': [10], 'detalle': ['x']}).to_csv(
        p / 'logs' / 'automatizacion.csv', index=False)
    r = I.centro_control(str(p), ahora)
    assert (r['partidos_disponibles'], r['partidos_procesados'], r['partidos_pendientes']) == (2, 1, 1)
    assert r['modelos_activos'] == 2 and r['mercados'] == 1 and r['lineas'] == 1
    textos = ' '.join(t for _, t in r['alertas'])
    assert 'no superan la frecuencia' in textos and 'prediccion' in textos
    assert set(r['fuentes']['Estado']) >= {'sin datos', 'sin clave'}


def test_fechas_en_espanol():
    assert I.fecha_es(pd.Timestamp('2026-12-16 18:40')) == 'mié 16 dic 6:40 p. m.'
    assert I.fecha_es(pd.Timestamp('2026-12-19'), hora=False) == 'sáb 19 dic'
    assert I.fecha_es(None) == '—'
    assert I.hace(datetime(2026, 12, 16, 15, 0), datetime(2026, 12, 16, 18, 0)) == 'hace 3 h'
    assert I.hace(None) == 'nunca'
