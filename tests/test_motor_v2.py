import unittest
import numpy as np
import pandas as pd
from motor_v2 import temperatura,pesos,estado_mejorado
from laboratorio import Estado,IDENTIDAD,STATS,preparar_dia
from api_football import fila

class V2Tests(unittest.TestCase):
    def test_probabilidades(self):
        p=np.array([[.6,.3,.1],[.2,.5,.3]])
        np.testing.assert_allclose(temperatura(p,1).sum(1),1)
        np.testing.assert_allclose(temperatura(p,1),p)
        w=pesos(np.stack([p,p[:,::-1]]),np.array([0,1]))
        self.assertAlmostEqual(w.sum(),1)
        self.assertTrue((w>=0).all())
    def test_xg_solo_pasado(self):
        state=estado_mejorado(Estado)
        row=dict(Date=pd.Timestamp("2023-01-01"),liga="LaLiga",HomeTeam="A",AwayTeam="B",HxG=2.5,AxG=.7)
        for p in STATS.values():
            for c in p: row[c]=1.
        d=pd.DataFrame([row])
        fs=preparar_dia(state,d[IDENTIDAD])
        self.assertTrue(np.isnan(fs[0][0][0]["xg_5"]))
        state.revelar(d)
        d["Date"]=pd.Timestamp("2023-01-02");d["HxG"]=99.
        f=preparar_dia(state,d[IDENTIDAD])[0][0][0]
        self.assertEqual(f["xg_5"],2.5)
    def test_stats_api_faltantes(self):
        f={"fixture":{"id":1,"date":"2024-01-01T12:00:00+00:00"},"league":{"id":39,"season":2023},
           "teams":{"home":{"id":1,"name":"A"},"away":{"id":2,"name":"B"}},"goals":{"home":0,"away":0}}
        d=fila(f,None)
        self.assertIsNone(d["HC"])
        self.assertEqual(d["FTHG"],0)

if __name__=="__main__": unittest.main()
