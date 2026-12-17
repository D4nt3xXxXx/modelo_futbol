import json
import os
import tempfile
import unittest

import numpy as np
import pandas as pd

import versiones_modelo as vm

LINEAS = {'goles': [1.5, 2.5, 3.5], 'corners': [8.5, 9.5, 10.5]}


def backtest(n=400, ruido=0.0, semilla=0, quitar=None):
    """Backtest sintético: el modelo 'bueno' conoce la media real; ruido la estropea."""
    rng = np.random.default_rng(semilla)
    fechas = pd.date_range('2024-08-01', periods=n, freq='D')
    d = pd.DataFrame({'id_partido': range(n), 'Date': fechas.strftime('%Y-%m-%d'), 'liga': 'LaLiga',
                      'local': [f'L{i}' for i in range(n)], 'visita': [f'V{i}' for i in range(n)]})
    rng_real = np.random.default_rng(99)               # resultados reales iguales para todos los modelos
    for mercado, ls in LINEAS.items():
        mu = 2.7 if mercado == 'goles' else 9.8
        real = rng_real.poisson(mu, n)
        d[f'real_{mercado}_total'] = real
        for ln in ls:
            from scipy.stats import poisson
            p = poisson.sf(np.floor(ln), mu)
            p = np.clip(p + rng.normal(0, ruido, n), 0.02, 0.98)
            if quitar == (mercado, ln):
                continue
            d[f'final_p_{mercado}_mas_{ln}'] = p
    return d


def proyecto(tmp, bt_activo, bt_cand, cfg_activo=None, cfg_cand=None, version_activo=None):
    r = vm.rutas(tmp)
    for k in ('activo', 'candidato', 'datos'):
        os.makedirs(r[k], exist_ok=True)
    cfg = {'variables': ['a', 'b'], 'params': {'max_depth': 4}, 'lineas': LINEAS, 'alfa': {'goles': 0.0}}
    json.dump(cfg_activo or cfg, open(os.path.join(r['activo'], 'config.json'), 'w'))
    open(os.path.join(r['activo'], 'xgb_goles.json'), 'w').write('modelo activo')
    if version_activo:
        json.dump(version_activo, open(os.path.join(r['activo'], vm.ARCHIVO_VERSION), 'w'))
    bt_activo.to_csv(os.path.join(r['datos'], vm.ARCHIVO_BACKTEST), index=False)
    json.dump(cfg_cand or cfg, open(os.path.join(r['candidato'], 'config.json'), 'w'))
    open(os.path.join(r['candidato'], 'xgb_goles.json'), 'w').write('modelo candidato')
    bt_cand.to_csv(os.path.join(r['candidato'], vm.ARCHIVO_BACKTEST), index=False)
    return r


class DecisionTests(unittest.TestCase):
    def test_mismo_metodo_sin_empeorar_se_aprueba(self):
        ok, motivo, t = vm.decidir(backtest(ruido=.02), backtest(ruido=.02), mismo_metodo=True)
        self.assertTrue(ok, motivo)

    def test_mismo_metodo_que_empeora_se_rechaza(self):
        ok, motivo, _ = vm.decidir(backtest(ruido=0), backtest(ruido=.15), mismo_metodo=True)
        self.assertFalse(ok)
        self.assertIn('empeora', motivo)

    def test_metodo_nuevo_necesita_mejora(self):
        ok, motivo, _ = vm.decidir(backtest(ruido=.02), backtest(ruido=.02), mismo_metodo=False)
        self.assertFalse(ok)
        self.assertIn('no hay mejora', motivo)
        ok, motivo, _ = vm.decidir(backtest(ruido=.12), backtest(ruido=0), mismo_metodo=False)
        self.assertTrue(ok, motivo)

    def test_muestra_insuficiente(self):
        ok, motivo, _ = vm.decidir(backtest(n=100), backtest(n=100), mismo_metodo=True)
        self.assertFalse(ok)
        self.assertIn('Muestra insuficiente', motivo)

    def test_solo_cuenta_partidos_comunes(self):
        a = backtest(n=400)
        c = backtest(n=400).iloc[50:]                   # el candidato no tiene los primeros 50 partidos
        t, n, faltan = vm.comparar(a, c)
        self.assertEqual(n, 350)
        self.assertEqual(faltan, [])

    def test_linea_faltante_se_rechaza(self):
        ok, motivo, _ = vm.decidir(backtest(), backtest(quitar=('corners', 10.5)), mismo_metodo=True)
        self.assertFalse(ok)
        self.assertIn('corners 10.5', motivo)


def validacion(estado='validado', excepto=None):
    v = {m: {str(ln): {'estado': estado} for ln in ls} for m, ls in LINEAS.items()}
    if excepto:
        (m, ln), e = excepto
        v[m][str(ln)] = {'estado': e}
    return v


class AmpliacionTests(unittest.TestCase):
    """Método nuevo que no mejora lo existente pero agrega líneas validadas (p. ej. mercados de la sección 12)."""
    def setUp(self):
        self.activo = backtest(ruido=.02, quitar=('corners', 10.5))   # el activo no tiene corners 10.5
        self.cand = backtest(ruido=.02)                               # el candidato la agrega

    def test_lineas_nuevas(self):
        self.assertEqual(vm.lineas_nuevas(self.activo, self.cand), [('corners', 10.5)])

    def test_ampliacion_validada_se_aprueba(self):
        ok, motivo, _ = vm.decidir(self.activo, self.cand, False, validacion_candidato=validacion())
        self.assertTrue(ok, motivo)
        self.assertIn('Ampliación de mercados', motivo)

    def test_sin_validacion_no_se_aprueba(self):
        ok, motivo, _ = vm.decidir(self.activo, self.cand, False)
        self.assertFalse(ok)
        self.assertIn('no traen validación', motivo)

    def test_linea_nueva_que_no_supera_la_frecuencia(self):
        v = validacion(excepto=(('corners', 10.5), 'no supera la frecuencia histórica'))
        ok, motivo, _ = vm.decidir(self.activo, self.cand, False, validacion_candidato=v)
        self.assertFalse(ok)
        self.assertIn('corners 10.5', motivo)

    def test_solo_marginales_no_basta(self):
        v = validacion(excepto=(('corners', 10.5), 'marginal'))
        ok, motivo, _ = vm.decidir(self.activo, self.cand, False, validacion_candidato=v)
        self.assertFalse(ok)
        self.assertIn('ninguna línea nueva queda validada', motivo)

    def test_si_empeora_lo_existente_se_rechaza_aunque_amplie(self):
        peor = backtest(ruido=.15)
        ok, motivo, _ = vm.decidir(self.activo, peor, False, validacion_candidato=validacion())
        self.assertFalse(ok)
        self.assertIn('empeora', motivo)

    def test_sin_lineas_nuevas_sigue_exigiendo_mejora(self):
        ok, motivo, _ = vm.decidir(self.cand, self.cand, False, validacion_candidato=validacion())
        self.assertFalse(ok)
        self.assertIn('no hay mejora verificable', motivo)


class FlujoTests(unittest.TestCase):
    def test_ampliacion_se_activa_sola(self):
        with tempfile.TemporaryDirectory() as tmp:
            lineas_c = {**LINEAS, 'corners': [8.5, 9.5, 10.5]}
            lineas_a = {**LINEAS, 'corners': [8.5, 9.5]}
            r = proyecto(tmp, backtest(ruido=.02, quitar=('corners', 10.5)), backtest(ruido=.02),
                         cfg_activo={'variables': ['a', 'b'], 'params': {'max_depth': 4}, 'lineas': lineas_a},
                         cfg_cand={'variables': ['a', 'b'], 'params': {'max_depth': 4}, 'lineas': lineas_c,
                                   'validacion': validacion()})
            ok, motivo, _ = vm.evaluar_candidato(tmp)
            self.assertTrue(ok, motivo)
            self.assertEqual(open(os.path.join(r['activo'], 'xgb_goles.json')).read(), 'modelo candidato')
            self.assertIn('Ampliación', vm.leer_version(r['activo'])['motivo'])

    def test_aprobado_activa_y_guarda_el_anterior(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = proyecto(tmp, backtest(ruido=.02), backtest(ruido=.02))
            ok, motivo, _ = vm.evaluar_candidato(tmp)
            self.assertTrue(ok, motivo)
            self.assertEqual(open(os.path.join(r['activo'], 'xgb_goles.json')).read(), 'modelo candidato')
            guardadas = vm.listar(tmp)
            self.assertEqual(len(guardadas), 1)
            self.assertEqual(open(os.path.join(r['versiones'], guardadas[0], 'xgb_goles.json')).read(), 'modelo activo')
            self.assertTrue(os.path.exists(os.path.join(r['versiones'], guardadas[0], vm.ARCHIVO_BACKTEST)))
            v = vm.leer_version(r['activo'])
            self.assertTrue(v['mismo_metodo'])
            self.assertIn('metodo', v)
            reg = pd.read_csv(os.path.join(r['versiones'], 'registro.csv'))
            self.assertEqual(reg['decision'].tolist(), ['aprobado'])

    def test_rechazado_no_toca_el_activo(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = proyecto(tmp, backtest(ruido=0), backtest(ruido=.15))
            bt_antes = open(os.path.join(r['datos'], vm.ARCHIVO_BACKTEST)).read()
            ok, _, _ = vm.evaluar_candidato(tmp)
            self.assertFalse(ok)
            self.assertEqual(open(os.path.join(r['activo'], 'xgb_goles.json')).read(), 'modelo activo')
            self.assertEqual(open(os.path.join(r['datos'], vm.ARCHIVO_BACKTEST)).read(), bt_antes)
            self.assertEqual(vm.listar(tmp), [])
            reg = pd.read_csv(os.path.join(r['versiones'], 'registro.csv'))
            self.assertEqual(reg['decision'].tolist(), ['rechazado'])

    def test_cambio_de_variables_exige_mejora(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_nuevo = {'variables': ['a', 'b', 'c'], 'params': {'max_depth': 4}, 'lineas': LINEAS}
            proyecto(tmp, backtest(ruido=.02), backtest(ruido=.02), cfg_cand=cfg_nuevo)
            ok, motivo, _ = vm.evaluar_candidato(tmp)
            self.assertFalse(ok)
            self.assertIn('Cambió el método', motivo)

    def test_revertir(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = proyecto(tmp, backtest(ruido=.02), backtest(ruido=.02))
            vm.evaluar_candidato(tmp)
            anterior = vm.listar(tmp)[0]
            vm.revertir(tmp, anterior)
            self.assertEqual(open(os.path.join(r['activo'], 'xgb_goles.json')).read(), 'modelo activo')
            self.assertEqual(len(vm.listar(tmp)), 2)       # el que estaba activo también quedó guardado
            with self.assertRaises(FileNotFoundError):
                vm.revertir(tmp, 'no_existe')

    def test_aprobacion_manual_exige_motivo_y_queda_registrada(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_nuevo = {'variables': ['a', 'b', 'c'], 'params': {'max_depth': 4}, 'lineas': LINEAS}
            r = proyecto(tmp, backtest(ruido=.02), backtest(ruido=.02), cfg_cand=cfg_nuevo)
            self.assertFalse(vm.evaluar_candidato(tmp)[0])
            with self.assertRaises(ValueError):
                vm.aprobar_manual(tmp, '  ')
            vm.aprobar_manual(tmp, 'Corrige una fuga de información')
            self.assertEqual(open(os.path.join(r['activo'], 'xgb_goles.json')).read(), 'modelo candidato')
            reg = pd.read_csv(os.path.join(r['versiones'], 'registro.csv'))
            self.assertEqual(reg['decision'].tolist(), ['rechazado', 'aprobado_manual'])


if __name__ == '__main__':
    unittest.main()
