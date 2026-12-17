import unittest

import numpy as np
import pandas as pd

import mercados as MK
import metricas
from prueba_diaria import historical, nombre_seleccion, selections

# Líneas exigidas por la sección 12 del documento maestro
SECCION_12 = {
    'goles': [0.5, 1.5, 2.5, 3.5, 4.5],
    'corners': [7.5, 8.5, 9.5, 10.5, 11.5, 12.5],
    'amarillas': [2.5, 3.5, 4.5, 5.5, 6.5],
    'rojas': [0.5, 1.5],
    'faltas': [18.5, 20.5, 22.5, 24.5, 26.5],
    'tiros': [19.5, 21.5, 23.5, 25.5, 27.5],
    'a_puerta': [5.5, 6.5, 7.5, 8.5, 9.5],
}


class LineasTests(unittest.TestCase):
    def test_lineas_de_la_seccion_12(self):
        self.assertEqual(MK.LINEAS, SECCION_12)
        self.assertEqual(MK.LINEAS_EQUIPO, {'corners': [2.5, 3.5, 4.5, 5.5, 6.5]})

    def test_mas_y_menos_suman_100_y_lineas_coherentes(self):
        mu = np.array([0.3, 1.0, 2.7, 9.8, 24.5])
        for alfa in (0.0, 0.02, 0.3):
            for y, lns in MK.LINEAS.items():
                P = np.column_stack([MK.p_mas_de(mu, ln, alfa) for ln in lns])
                self.assertTrue(((P >= 0) & (P <= 1)).all())
                self.assertTrue((np.diff(P, axis=1) <= 1e-12).all(), f'{y} no es monótono')
                np.testing.assert_allclose(P + (1 - P), 1)

    def test_poisson_y_binomial_negativa(self):
        from scipy.stats import poisson
        self.assertAlmostEqual(float(MK.p_mas_de(2.7, 2.5, 0)), float(poisson.sf(2, 2.7)))
        # más dispersión = colas más pesadas
        self.assertGreater(float(MK.p_mas_de(9.8, 13.5, 0.2)), float(MK.p_mas_de(9.8, 13.5, 0.0)))

    def test_dispersion(self):
        rng = np.random.default_rng(0)
        mu = np.full(20000, 3.0)
        self.assertLess(MK.dispersion(mu, rng.poisson(3.0, 20000)), 0.01)
        r = 1 / 0.25
        nb = rng.negative_binomial(r, r / (r + 3.0), 20000)
        self.assertAlmostEqual(MK.dispersion(mu, nb), 0.25, delta=0.03)

    def test_estado_validacion(self):
        self.assertEqual(MK.estado_validacion(0.60, 0.65, 1000), 'validado')
        self.assertEqual(MK.estado_validacion(0.649, 0.65, 1000), 'marginal')
        self.assertEqual(MK.estado_validacion(0.66, 0.65, 1000), 'no supera la frecuencia histórica')
        self.assertEqual(MK.estado_validacion(0.60, 0.65, 100), 'sin datos suficientes')

    def test_nombres_en_espanol(self):
        self.assertEqual(MK.nombre('a_puerta'), 'Remates al arco')
        self.assertEqual(MK.nombre('corners', 'visita'), 'Córners del visitante')
        self.assertNotIn('_', ''.join(MK.nombre(y) for y in MK.OBJETIVOS))


class PruebaDiariaTests(unittest.TestCase):
    def test_mercados_nuevos_en_selecciones(self):
        row = {'p_rojas_mas_0.5': .2, 'p_tiros_mas_23.5': .55, 'p_a_puerta_mas_7.5': .6, 'p_corners_local_mas_4.5': .58}
        out = {(m, l, s): v for m, l, s, v in selections(row)}
        self.assertAlmostEqual(out[('rojas', 0.5, 'Menos')], .8)
        self.assertIn(('corners_local', 4.5, 'Más'), out)
        self.assertIn(('a_puerta', 7.5, 'Más'), out)

    def test_nombres(self):
        row = {'local': 'Liverpool', 'visita': 'Bournemouth'}
        self.assertEqual(nombre_seleccion(row, 'corners_visita', 4.5, 'Más'), 'Más de 4.5 córners de Bournemouth (90 min)')
        self.assertIn('remates al arco', nombre_seleccion(row, 'a_puerta', 7.5, 'Menos'))

    def test_historico_por_equipo(self):
        # Local en casa: sus córners (HC). Visitante fuera: los córners que concede (HC de esos partidos).
        h = pd.DataFrame([dict(Date=pd.Timestamp('2024-01-01'), liga='LaLiga', home_key='a', away_key='x', FTHG=1, FTAG=0, HC=6, AC=2),
                          dict(Date=pd.Timestamp('2024-01-02'), liga='LaLiga', home_key='y', away_key='b', FTHG=1, FTAG=0, HC=3, AC=7)])
        r = {'local': 'a', 'visita': 'b', 'liga': 'LaLiga', 'generado_utc': pd.Timestamp('2024-01-10T15:00Z')}
        self.assertEqual(historical(r, h, 4.5, 'Más', 'corners_local'), (1, 1, 0, 1))
        self.assertEqual(historical(r, h, 4.5, 'Más', 'corners_visita'), (0, 1, 1, 1))


class MetricasTests(unittest.TestCase):
    def test_compatible_con_ejecuciones_anteriores(self):
        """Con predicciones de solo 4 mercados, 'eventos' se calcula igual que antes y no falla."""
        arch = pd.DataFrame({'r_goles_local': [2, 0], 'r_goles_visita': [1, 0], 'p_local': [.5, .3], 'p_empate': [.3, .4],
                             'p_visita': [.2, .3], 'p_goles_mas_2.5': [.6, .4], 'r_goles': [3, 0]})
        f = metricas.calcular(arch, None)
        self.assertEqual(f['real_acierto_goles'], 1.0)
        self.assertEqual(f['real_acierto_eventos'], 1.0)
        self.assertNotIn('real_acierto_tiros', f)

    def test_mercados_nuevos_no_cambian_eventos(self):
        arch = pd.DataFrame({'r_goles_local': [2], 'r_goles_visita': [1], 'p_local': [.5], 'p_empate': [.3], 'p_visita': [.2],
                             'p_goles_mas_2.5': [.6], 'p_tiros_mas_23.5': [.9], 'r_tiros': [10]})
        f = metricas.calcular(arch, None)
        self.assertEqual(f['real_acierto_eventos'], 1.0)      # solo los mercados originales
        self.assertEqual(f['real_acierto_tiros'], 0.0)
        self.assertEqual(f['real_acierto_todos'], 0.5)


if __name__ == '__main__':
    unittest.main()
