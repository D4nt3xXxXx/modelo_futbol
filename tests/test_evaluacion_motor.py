"""Pruebas de evaluacion_motor.py y calidad_datos.py (fase 7)."""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import calidad_datos as CD  # noqa: E402
import evaluacion_motor as E  # noqa: E402
import mercados as MK  # noqa: E402


def _bt(n=400, sesgo=0.0, semilla=0):
    rng = np.random.default_rng(semilla)
    d = {'Date': pd.date_range('2022-08-01', periods=n), 'liga': 'LaLiga', 'local': 'a', 'visita': 'b',
         'temporada': np.repeat(['2022/23', '2023/24'], n // 2), 'id_partido': np.arange(n), 'previos_min': rng.integers(0, 60, n)}
    for y in E.OBJETIVOS:
        mu = rng.uniform(2, 20, n)
        d[f'real_{y}_total'] = rng.poisson(mu)
        d[f'final_{y}_total'] = mu * (1 + sesgo)
        for ln in MK.LINEAS[y]:
            d[f'final_p_{y}_mas_{ln}'] = MK.p_mas_de(mu * (1 + sesgo), ln, 0.0)
    return pd.DataFrame(d)


def test_comparar_detecta_un_modelo_peor():
    bueno, malo = E.perdida_por_partido(_bt()), E.perdida_por_partido(_bt(sesgo=0.4))
    t, n = E.comparar({'produccion': bueno, 'malo': malo})
    fila = t[(t.variante == 'malo') & (t.mercado == 'todos')].iloc[0]
    assert n == 400 and fila.veredicto == 'peor' and fila['mejora_%'] < 0
    assert t[(t.variante == 'produccion') & (t.mercado == 'todos')].veredicto.iloc[0] == 'igual'


def test_recalibrar_usa_solo_temporadas_anteriores():
    bt = _bt()
    r = E.recalibrar(bt)
    assert set(r['temporada']) == {'2023/24'}            # la primera temporada no tiene pasado para calibrar
    col = f'final_p_goles_mas_{MK.LINEAS["goles"][0]}'
    assert r[col].between(0, 1).all()


def test_por_historia_y_frecuencia():
    bt = _bt()
    t = E.por_historia(bt, E.perdida_por_partido(bt), E.frecuencia_historica(bt), cortes=(0, 10, 10_000))
    assert list(t['tramo']) == ['0-9', '10+'] and t['partidos'].sum() == 400
    assert (t['mejora_vs_frecuencia_%'] > 0).all()       # el modelo con la media verdadera gana a la frecuencia


def test_calidad_duplicados_y_esperados():
    fd = pd.DataFrame({'Date': ['2024-01-01', '2024-01-01'], 'HomeTeam': ['A', 'A']})
    ep = pd.DataFrame({'event_id': ['1', '1'], 'fecha_utc': ['x', 'y'], 'local': ['A', 'B'], 'visita': ['B', 'A']})
    eq = pd.DataFrame({'event_id': ['1', '1', '1'], 'team_id': ['1', '2', '2']})
    ju = pd.DataFrame({'event_id': ['1'], 'jugador_id': ['9']})
    d = CD.duplicados(fd, ep, eq, ju)
    assert d['football_data (fecha, local)'] == 1 and d['espn_partidos (event_id)'] == 1
    assert d['espn_equipos (event_id, team_id)'] == 1 and d['equipos por partido distinto de 2'] == 1
    assert CD.esperados('Ligue 1', '2023/24') == 306 and CD.esperados('Ligue 1', '2022/23') == 380
    assert CD.esperados('LaLiga', '2025/26') == 380
