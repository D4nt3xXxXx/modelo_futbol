import unittest
import pandas as pd
import numpy as np
from contexto_prepartido import perfil_arbitro,perfil_jugadores,arbitro_principal
class ContextTests(unittest.TestCase):
    def test_ref_missing_excluded(self):
        p=pd.DataFrame([{"event_id":"1","fecha_utc":pd.Timestamp("2024-01-01",tz="UTC"),"liga":"LaLiga","arbitro":"A B"}])
        eq=pd.DataFrame([{"event_id":"1","team_id":"1","stats_completas":1,"yellowCards":3},
                         {"event_id":"1","team_id":"2","stats_completas":1,"yellowCards":2}])
        t=perfil_arbitro(p,eq,"A B","LaLiga")
        self.assertEqual(t[t.Indicador=="Amarillas"]["Promedio árbitro"].iloc[0],5)
        self.assertEqual(t[t.Indicador=="Faltas"].Partidos.iloc[0],0)
    def test_player_minutes(self):
        p=pd.DataFrame([{"event_id":str(i),"fecha_utc":pd.Timestamp("2024-01-01",tz="UTC")+pd.Timedelta(days=i)} for i in range(2)])
        j=pd.DataFrame([{"event_id":str(i),"jugador_id":"7","minutos":90,"totalGoals":1} for i in range(2)])
        d=perfil_jugadores(p,j,[{"id":"7","nombre":"A"}],pd.Timestamp("2024-01-10",tz="UTC"))
        self.assertEqual(d["Goles/90"].iloc[0],1)
        self.assertEqual(d["Minutos últimos 14 días"].iloc[0],180)
        self.assertTrue(np.isnan(d["Faltas/90"].iloc[0]))
    def test_arbitro_principal_formato_espn(self):
        # Formato real de ESPN (LaLiga, abril 2026): sin 'position', con order
        o=[{"fullName":"José Luis Munuera Montero","displayName":"José Luis Munuera Montero","order":1}]
        self.assertEqual(arbitro_principal(o),"José Luis Munuera Montero")
        o=[{"displayName":"Asistente","order":2},{"displayName":"Principal","order":1}]
        self.assertEqual(arbitro_principal(o),"Principal")
    def test_arbitro_principal_explicito_y_ambiguo(self):
        o=[{"displayName":"A","order":1,"position":{"name":"Assistant Referee"}},{"displayName":"B","order":2,"position":{"name":"Referee"}}]
        self.assertEqual(arbitro_principal(o),"B")
        self.assertIsNone(arbitro_principal([{"displayName":"A","order":1},{"displayName":"B","order":1}]))
        self.assertIsNone(arbitro_principal([{"displayName":"A"}]))
        self.assertIsNone(arbitro_principal([]))
        self.assertIsNone(arbitro_principal(None))
