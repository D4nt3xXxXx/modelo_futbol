import unittest
import pandas as pd
from fuentes_libres import parse_csv,fecha_publicada,SOURCE
class FuentesLibresTests(unittest.TestCase):
    def test_csv(self):
        now=pd.Timestamp("2025-01-01T12:00:00Z")
        p=pd.DataFrame([{"event_id":"1","liga":"Premier League","local":"Manchester City","visita":"Brighton & Hove Albion","fecha_utc":now+pd.Timedelta(days=1),"generado_utc":now-pd.Timedelta(hours=1),"p_local":.6,"p_empate":.25,"p_visita":.15,"p_goles_mas_2.5":.65}])
        f=pd.DataFrame([{"Div":"E0","Date":"02/01/25","Time":"12:00","HomeTeam":"Man City","AwayTeam":"Brighton","B365H":1.8,"B365D":3.8,"B365A":5.5,"B365>2.5":1.9,"B365<2.5":1.9}])
        d,_,_=parse_csv(p,f,now-pd.Timedelta(days=1),now)
        self.assertEqual(len(d),5)
        self.assertTrue(d.fuente.eq(SOURCE).all())
        f["Time"]="15:00"
        self.assertTrue(parse_csv(p,f,now-pd.Timedelta(days=1),now)[0].empty)
    def test_publicacion(self):
        self.assertEqual(fecha_publicada("Latest fixtures uploaded: 15/12/26 11:42 UK time"),pd.Timestamp("2026-12-15T11:42Z"))
if __name__=="__main__":unittest.main()
