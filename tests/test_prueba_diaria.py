import unittest
import pandas as pd
import numpy as np
from prueba_diaria import tickets,historical,selections,all_markets,candidates,nombre_seleccion

class DailyTests(unittest.TestCase):
    def test_tickets_cap_and_one_per_event(self):
        d=pd.DataFrame([dict(event_id="a",casa="ref",cuota=1.3,score=.72,prob_modelo=.78),
            dict(event_id="a",casa="ref",cuota=1.4,score=.70,prob_modelo=.75),
            dict(event_id="b",casa="ref",cuota=1.2,score=.74,prob_modelo=.8)])
        self.assertEqual(len(tickets(d,1.5,3,.65)),1)
        t=tickets(d,40,3,.65)
        self.assertEqual(len(t),2)
        self.assertEqual(len({x["event_id"] for x in t[1]["legs"]}),2)
    def test_objetivo_no_descarta_cuotas_altas(self):
        d=pd.DataFrame([dict(event_id="a",casa="ref",cuota=2.,score=.8,prob_modelo=.8),
            dict(event_id="a",casa="ref",cuota=5.,score=.3,prob_modelo=.3),
            dict(event_id="b",casa="ref",cuota=8.,score=.12,prob_modelo=.12)])
        t=tickets(d,40,2,.1,objetivo=True)
        self.assertAlmostEqual(t[-1]["cuota"],40.)
        self.assertEqual(len({x["event_id"] for x in t[-1]["legs"]}),2)
        self.assertLessEqual(max(x["cuota"] for x in tickets(d,39,2,.1,objetivo=True)),39.)
        self.assertTrue(all(x["cuota"]<=40 for x in tickets(d,40,2,.65,objetivo=True)))
    def test_nombres_claros(self):
        row={"local":"Liverpool","visita":"Bournemouth"}
        self.assertIn("Liverpool",nombre_seleccion(row,"1X2",None,"Local"))
        self.assertIn("Más de 9.5 córners",nombre_seleccion(row,"corners",9.5,"Más"))
        self.assertIn("faltas cometidas",nombre_seleccion(row,"faltas",20.5,"Menos"))
    def test_all_markets_complements(self):
        row={"p_local":.5,"p_empate":.3,"p_visita":.2,"p_ambos_marcan":.6,
             "p_goles_mas_2.5":.65,"p_corners_mas_9.5":.7,"p_amarillas_mas_3.5":.8,
             "p_faltas_mas_20.5":.9,"p_faltas_mas_22.5":np.nan}
        out=list(selections(row))
        self.assertEqual(len(out),16)
        self.assertAlmostEqual(next(v for m,l,s,v in out if m=="doble_oportunidad" and s=="1X"),.8)
        self.assertAlmostEqual(next(v for m,l,s,v in out if m=="faltas" and s=="Menos"),.1)
    def test_history_missing_and_future(self):
        h=pd.DataFrame([dict(Date=pd.Timestamp("2024-01-01"),liga="LaLiga",home_key="a",away_key="b",FTHG=1,FTAG=0,HC=5,AC=5),
                        dict(Date=pd.Timestamp("2024-01-02"),liga="LaLiga",home_key="a",away_key="b",FTHG=0,FTAG=0,HC=np.nan,AC=1),
                        dict(Date=pd.Timestamp("2024-02-01"),liga="LaLiga",home_key="a",away_key="b",FTHG=9,FTAG=9,HC=99,AC=99)])
        r={"local":"a","visita":"b","liga":"LaLiga","generado_utc":pd.Timestamp("2024-01-10T15:00Z")}
        self.assertEqual(historical(r,h,9.5,"Más","corners"),(1,1,1,1))
        self.assertEqual(historical(r,h,None,"Local","1X2"),(1,2,1,2))
    def test_virtual_prices(self):
        pred=pd.DataFrame([dict(event_id="a",local="a",visita="b",liga="LaLiga",competicion="LaLiga",
            fecha_utc=pd.Timestamp("2024-02-01T20:00Z"),generado_utc=pd.Timestamp("2024-01-31T20:00Z"),
            **{"p_corners_mas_9.5":.8})])
        hist=pd.DataFrame([dict(Date=pd.Timestamp("2024-01-01"),liga="LaLiga",home_key="a",away_key="b",FTHG=1,FTAG=0,HC=5,AC=5)]*20)
        d=candidates(pred,hist)
        self.assertAlmostEqual(d[d.lado=="Más"].cuota.iloc[0],1.25)
        self.assertEqual(len(tickets(d,40,3,.65)),1)

if __name__=="__main__":unittest.main()
