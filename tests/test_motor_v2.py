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
    def test_calibracion_despues_del_verano(self):
        # Temporada que termina el 26 de mayo y corte el 15 de agosto: las ventanas de 90 dias quedan vacias.
        # Antes se caia con "Historico insuficiente"; ahora usa los ultimos partidos por cantidad.
        try:
            import catboost, lightgbm  # noqa: F401
        except ImportError:
            self.skipTest("requiere requirements-v2.txt")
        from motor_v2 import ajustar_clasificadores
        rng=np.random.default_rng(0)
        fechas=list(pd.date_range("2022-08-10","2023-05-26",freq="12h"))+list(pd.date_range("2023-08-11","2024-05-26",freq="12h"))
        muestras=[(f,{"a":rng.normal(),"b":rng.normal()},int(rng.integers(0,3)),"LaLiga") for f in fechas]
        r=ajustar_clasificadores(muestras,pd.Timestamp("2024-08-15"),"cpu",1,lambda m:"cpu")
        self.assertIsNotNone(r)
    def test_ventanas_en_orden_y_antes_del_corte(self):
        from motor_v2 import ventanas_cronologicas
        f=pd.DatetimeIndex(list(pd.date_range("2023-08-11","2024-05-26",freq="12h")))
        tr,cal,val=ventanas_cronologicas(f,pd.Timestamp("2024-08-15"))
        self.assertTrue(min(tr.sum(),cal.sum(),val.sum())>=60)
        self.assertLess(f[tr].max(),f[cal].min());self.assertLess(f[cal].max(),f[val].min())
        self.assertEqual(tr.sum()+cal.sum()+val.sum(),len(f))
        # con ventanas por fecha suficientes, se mantienen las de siempre (180 y 90 dias)
        f2=pd.DatetimeIndex(pd.date_range("2023-01-01","2024-03-01",freq="12h"))
        tr,cal,val=ventanas_cronologicas(f2,pd.Timestamp("2024-03-02"))
        self.assertEqual(f2[val].min(),pd.Timestamp("2023-12-03"))
    def test_v3_despues_del_verano(self):
        try:
            import lightgbm  # noqa: F401
        except ImportError:
            self.skipTest("requiere requirements-v2.txt")
        import motor_v3
        rng=np.random.default_rng(0)
        fechas=list(pd.date_range("2022-08-10","2023-05-26",freq="12h"))+list(pd.date_range("2023-08-11","2024-05-26",freq="12h"))
        ms=[(f,{"local":1,"a":rng.normal()},None,None,{"goles":float(rng.poisson(2.6))}) for f in fechas]
        self.assertIsNotNone(motor_v3.ajustar(ms,pd.Timestamp("2024-08-15"),"cpu",1,lambda m:"cpu",{"goles":[2.5]}))

if __name__=="__main__": unittest.main()
