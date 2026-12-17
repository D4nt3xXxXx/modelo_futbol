import os
import tempfile
import unittest

import numpy as np
import pandas as pd
from scipy.stats import poisson

import validacion as V


def largo(n=600, ruido=0.0, semilla=0, modelo='final', lineas=(1.5, 2.5, 3.5), mu=2.7):
    """Formato largo sintético: el modelo perfecto conoce mu; el ruido lo estropea."""
    rng = np.random.default_rng(semilla)
    real = np.random.default_rng(7).poisson(mu, n)        # mismos resultados para todos los modelos
    fechas = pd.date_range('2024-08-01', periods=n, freq='D')
    filas = []
    for ln in lineas:
        p = np.clip(poisson.sf(np.floor(ln), mu) + rng.normal(0, ruido, n), .01, .99)
        filas.append(pd.DataFrame({'fecha': fechas, 'liga': np.where(np.arange(n) % 2, 'LaLiga', 'Ligue 1'),
                                   'local': [f'L{i}' for i in range(n)], 'visita': [f'V{i}' for i in range(n)],
                                   'mercado': 'goles', 'linea': ln, 'p': p, 'real': real, 'modelo': modelo}))
    return pd.concat(filas, ignore_index=True)


class MetricasTests(unittest.TestCase):
    def test_log_loss_brier_y_acierto(self):
        d = pd.DataFrame({'fecha': pd.to_datetime(['2024-01-01', '2024-01-02']), 'liga': 'X', 'local': ['a', 'b'],
                          'visita': ['c', 'd'], 'mercado': 'goles', 'linea': 2.5, 'p': [.8, .3], 'real': [3, 3]})
        m = V.metricas(d).iloc[0]
        self.assertAlmostEqual(m['log_loss'], -(np.log(.8) + np.log(.3)) / 2)
        self.assertAlmostEqual(m['brier'], (.2 ** 2 + .7 ** 2) / 2)
        self.assertEqual(m['acierto'], .5)
        self.assertEqual(m['partidos'], 2)

    def test_frecuencia_historica_no_mira_el_futuro(self):
        d = pd.DataFrame({'fecha': pd.to_datetime(['2024-01-03', '2024-01-01', '2024-01-02']), 'liga': 'X',
                          'mercado': 'goles', 'linea': 2.5, 'real': [0, 5, 5]})
        f = V.frecuencia_historica(d)
        # orden original: 03/01 ve los dos anteriores (ambos MÁS); 01/01 no tiene historia; 02/01 ve uno
        self.assertEqual(f.tolist(), [1.0, 0.5, 1.0])

    def test_modelo_calibrado_supera_frecuencia_y_tiene_ece_bajo(self):
        m = V.metricas(largo(4000), por=('mercado', 'linea'))
        self.assertTrue((m['ece'] < .03).all())
        self.assertTrue((m['estado'] != 'no supera la frecuencia histórica').all())

    def test_mejora_vs_simple(self):
        m = V.metricas(largo(2000), por=('mercado',), d_simple=largo(2000, ruido=.15, modelo='simple'))
        self.assertGreater(m.iloc[0]['mejora_vs_simple'], 0)

    def test_calibracion_por_tramos(self):
        t = V.calibracion(largo(3000))
        self.assertEqual(t['partidos'].sum(), 9000)
        self.assertTrue(((t['frecuencia_min'] <= t['frecuencia_real']) & (t['frecuencia_real'] <= t['frecuencia_max'])).all())


class DeterioroTests(unittest.TestCase):
    def test_en_linea_con_el_backtest(self):
        r = V.deterioro(largo(300, semilla=3), largo(3000))
        self.assertIn(r['estado'], ('en línea con el backtest', 'mejor que el backtest'))

    def test_detecta_deterioro(self):
        r = V.deterioro(largo(300, ruido=.25, semilla=3), largo(3000))
        self.assertEqual(r['estado'], 'deterioro')
        self.assertGreater(r['intervalo'][0], 0)

    def test_muestra_pequena(self):
        self.assertEqual(V.deterioro(largo(20, ruido=.25), largo(3000))['estado'], 'muestra insuficiente')
        self.assertEqual(V.deterioro(None, largo(100))['estado'], 'sin datos')


class ConversionTests(unittest.TestCase):
    def test_largo_backtest(self):
        bt = pd.DataFrame({'Date': ['2024-01-01'], 'liga': ['X'], 'temporada': ['2023/24'], 'local': ['a'], 'visita': ['b'],
                           'real_goles_total': [3], 'final_goles_total': [2.6], 'final_p_goles_mas_2.5': [.5],
                           'final_p_goles_mas_1.5': [.7], 'real_corners_local_total': [4], 'final_p_corners_local_mas_4.5': [.4]})
        d = V.largo_backtest(bt)
        self.assertEqual(sorted(zip(d.mercado, d.linea)), [('corners_local', 4.5), ('goles', 1.5), ('goles', 2.5)])
        self.assertEqual(d.loc[d.mercado == 'goles', 'esperado'].tolist(), [2.6, 2.6])

    def test_largo_predicciones(self):
        arch = pd.DataFrame({'event_id': ['1', '2'], 'fecha_utc': ['2026-12-20 15:00:00+00:00', '2026-12-21 15:00:00+00:00'],
                             'liga': 'X', 'local': ['a', 'c'], 'visita': ['b', 'd'], 'p_goles_mas_2.5': [.6, .4],
                             'goles_total': [2.8, 2.2], 'r_goles': [3, np.nan], 'p_tiros_mas_23.5': [.5, .5]})
        d = V.largo_predicciones(arch)
        self.assertEqual(len(d), 1)      # el segundo no se ha jugado; tiros no tiene resultado
        self.assertEqual(d.iloc[0]['esperado'], 2.8)

    def test_largo_laboratorio(self):
        with tempfile.TemporaryDirectory() as tmp:
            pd.DataFrame({'fecha': ['2024-01-01'], 'liga': 'X', 'local': 'a', 'visita': 'b', 'mercados_v3_goles_2.5': [.55],
                          'mercados_v3_goles_media': [2.7], 'mezcla_goles_2.5': [.5]}).to_csv(os.path.join(tmp, 'predicciones_congeladas.csv'), index=False)
            pd.DataFrame({'fecha': ['2024-01-01'], 'liga': 'X', 'local': 'a', 'visita': 'b', 'real_goles': [3]}).to_csv(
                os.path.join(tmp, 'resultados_reales.csv'), index=False)
            d = V.largo_laboratorio(tmp, 'mercados_v3')
            self.assertEqual(d[['mercado', 'linea', 'p', 'real']].values.tolist(), [['goles', 2.5, .55, 3]])


class ComparacionTests(unittest.TestCase):
    def test_compara_solo_partidos_comunes(self):
        a = largo(600)
        b = largo(600, ruido=.1, modelo='otro')
        b = b[b['local'].isin([f'L{i}' for i in range(100, 600)])]
        t, n = V.comparar_modelos({'a': a, 'b': b})
        self.assertEqual(n, 500)
        self.assertEqual(set(t['partidos']), {1500})
        self.assertLess(t.set_index('modelo').loc['a', 'log_loss'], t.set_index('modelo').loc['b', 'log_loss'])


def largo_1x2(n=900, ruido=0.0, semilla=0, modelo='final'):
    rng = np.random.default_rng(semilla)
    P = np.tile([.46, .27, .27], (n, 1))
    real = np.random.default_rng(5).choice(['H', 'D', 'A'], size=n, p=[.46, .27, .27])
    P = np.clip(P + rng.normal(0, ruido, P.shape), .02, None)
    P = P / P.sum(1, keepdims=True)
    return pd.DataFrame({'fecha': pd.date_range('2024-01-01', periods=n, freq='D'), 'liga': 'X',
                         'local': [f'L{i}' for i in range(n)], 'visita': [f'V{i}' for i in range(n)],
                         'pH': P[:, 0], 'pD': P[:, 1], 'pA': P[:, 2], 'real': real, 'modelo': modelo})


class Resultado1X2Tests(unittest.TestCase):
    def test_metricas_a_mano(self):
        d = pd.DataFrame({'fecha': pd.to_datetime(['2024-01-01', '2024-01-02']), 'liga': 'X', 'local': ['a', 'b'], 'visita': ['c', 'd'],
                          'pH': [.5, .2], 'pD': [.3, .3], 'pA': [.2, .5], 'real': ['H', 'H']})
        m = V.metricas_1x2(d).iloc[0]
        self.assertEqual(m['acierto'], .5)
        self.assertAlmostEqual(m['log_loss'], -(np.log(.5) + np.log(.2)) / 2)
        self.assertAlmostEqual(m['brier'], ((.5 ** 2 + .3 ** 2 + .2 ** 2) + (.8 ** 2 + .3 ** 2 + .5 ** 2)) / 2)

    def test_ruido_empeora_y_comparacion_en_comunes(self):
        t, n = V.comparar_1x2({'bueno': largo_1x2(), 'ruido': largo_1x2(ruido=.15, modelo='ruido').iloc[100:]})
        self.assertEqual(n, 800)
        ll = t.set_index('modelo')['log_loss']
        self.assertLess(ll['bueno'], ll['ruido'])

    def test_desde_backtest_y_laboratorio(self):
        bt = pd.DataFrame({'Date': ['2024-01-01'], 'liga': ['X'], 'local': ['a'], 'visita': ['b'], 'final_p_1x2_local': [.5],
                           'final_p_1x2_empate': [.3], 'final_p_1x2_visita': [.2], 'real_resultado': ['D']})
        self.assertEqual(V.largo_1x2_backtest(bt)['real'].tolist(), ['D'])
        self.assertTrue(V.largo_1x2_backtest(bt.drop(columns='real_resultado')).empty)
        with tempfile.TemporaryDirectory() as tmp:
            pd.DataFrame({'fecha': ['2024-01-01'], 'liga': 'X', 'local': 'a', 'visita': 'b', 'ensemble_v2_H': [.4],
                          'ensemble_v2_D': [.3], 'ensemble_v2_A': [.3]}).to_csv(os.path.join(tmp, 'predicciones_congeladas.csv'), index=False)
            pd.DataFrame({'fecha': ['2024-01-01'], 'liga': 'X', 'local': 'a', 'visita': 'b', 'real_HDA': ['A']}).to_csv(
                os.path.join(tmp, 'resultados_reales.csv'), index=False)
            d = V.largo_1x2_laboratorio(tmp, 'ensemble_v2')
            self.assertEqual(d[['pH', 'real']].values.tolist(), [[.4, 'A']])


if __name__ == '__main__':
    unittest.main()
