import unittest
import numpy as np
import pandas as pd
from cuotas import equipo,emparejar,mercado_seleccion,parse_odds,resumen,borrador,vigentes

NOW=pd.Timestamp("2025-01-01T12:00:00Z")
ROW={"event_id":"esp1","liga":"Premier League","local":"Manchester City","visita":"Brighton & Hove Albion",
     "fecha_utc":NOW+pd.Timedelta(days=1),"generado_utc":NOW-pd.Timedelta(hours=1),
     "p_local":.6,"p_empate":.25,"p_visita":.15,"p_goles_mas_2.5":.65}
FIX={"fixture":{"id":1,"date":str(ROW["fecha_utc"]),"status":{"short":"NS"}},"league":{"id":39},
     "teams":{"home":{"name":"Man City"},"away":{"name":"Brighton"}}}
ENTRY={"fixture":{"id":1},"update":str(NOW-pd.Timedelta(minutes=20)),
    "bookmakers":[{"id":8,"name":"Ejemplo","bets":[{"name":"Match Winner","values":[
       {"value":"Home","odd":"1.80"},{"value":"Draw","odd":"3.80"},{"value":"Away","odd":"5.50"}]},
       {"name":"Goals Over/Under","values":[{"value":"Over 2.5","odd":"1.90"},{"value":"Under 2.5","odd":"1.90"}]}]}]}

class CuotasTests(unittest.TestCase):
    def test_coincidencia_estricta(self):
        self.assertEqual(emparejar(ROW,[FIX]),FIX)
        self.assertIsNone(emparejar(ROW,[FIX,FIX]))
        self.assertIsNone(emparejar(dict(ROW,local="Otro"),[FIX]))
    def test_no_mercados_ambiguos(self):
        self.assertIsNone(mercado_seleccion("Cards Over/Under","Over 4.5"))
        self.assertIsNone(mercado_seleccion("Goals Over/Under","Over 2.0"))
        self.assertEqual(mercado_seleccion("Corners Over Under","Under 9.5"),("corners",9.5,"Menos"))
    def test_parse(self):
        d=parse_odds(ROW,FIX,[ENTRY],NOW)
        self.assertEqual(len(d),5)
        self.assertAlmostEqual(d[d.mercado=="1X2"].prob_mercado_sin_margen.sum(),1)
        self.assertAlmostEqual(d[(d.mercado=="goles")&(d.lado=="Menos")].prob_modelo.iloc[0],.35)
        self.assertEqual(len(vigentes(d,NOW)),5)
        self.assertTrue(vigentes(d,NOW+pd.Timedelta(hours=5)).empty)
    def test_boleto(self):
        d=parse_odds(ROW,FIX,[ENTRY],NOW)
        self.assertEqual(len(borrador(d,"8",3,.5)),1)
        one=d.iloc[[0]].copy();two=one.copy();two["event_id"]="esp2"
        self.assertAlmostEqual(resumen(pd.concat([one,two]))["cuota_teorica"],1.8**2)
        with self.assertRaises(ValueError): resumen(pd.concat([one,one]))
        two["casa_id"]="9"
        with self.assertRaises(ValueError): resumen(pd.concat([one,two]))
if __name__=="__main__":unittest.main()
