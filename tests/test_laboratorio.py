import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from laboratorio import Estado, IDENTIDAD, STATS, preparar_dia, leer_datos, ajustar, matriz, seleccionar_dispositivo

def dia(fecha, goles):
    r=dict(Date=pd.Timestamp(fecha),liga="LaLiga",HomeTeam="A",AwayTeam="B")
    for p in STATS.values():
        for c in p: r[c]=1.
    r["FTHG"]=goles
    return pd.DataFrame([r])

class TemporalTests(unittest.TestCase):
    def test_etiquetas_no_entran(self):
        a,b=dia("2019-01-01",1),dia("2019-01-01",9)
        x=preparar_dia(Estado(),a[IDENTIDAD])
        y=preparar_dia(Estado(),b[IDENTIDAD])
        np.testing.assert_allclose(list(x[0][0][0].values()),list(y[0][0][0].values()),equal_nan=True)
        with self.assertRaises(ValueError): preparar_dia(Estado(),a)
    def test_revelacion_solo_pasado(self):
        e=Estado(); a=dia("2019-01-01",4); e.revelar(a)
        with self.assertRaises(AssertionError): preparar_dia(e,a[IDENTIDAD])
        f=preparar_dia(e,dia("2019-01-02",0)[IDENTIDAD])[0][0][0]
        self.assertEqual(f["goles_5"],4.)
    def test_entrenamiento_fecha_futura(self):
        with self.assertRaises(AssertionError): ajustar([(pd.Timestamp("2019-01-01"),)],pd.Timestamp("2019-01-01"))
    def test_cobertura_insuficiente(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"data.csv";dia("2019-08-01",1).to_csv(path,index=False)
            with self.assertRaisesRegex(ValueError,"PRUEBA BLOQUEADA"): leer_datos(path)
    def test_matriz_normalizada(self):
        self.assertAlmostEqual(matriz(1.8,.9,-.05).sum(),1.)
    def test_cpu_explicita(self):
        self.assertEqual(seleccionar_dispositivo('cpu')[0], 'cpu')
    def test_red_bloqueada(self):
        p=subprocess.run([sys.executable,"-c",
            "from laboratorio import bloquear_red; import socket; bloquear_red(); socket.socket()"],capture_output=True,text=True)
        self.assertNotEqual(p.returncode,0)
        self.assertIn("Laboratorio offline",p.stderr)
if __name__=="__main__":
    unittest.main()
