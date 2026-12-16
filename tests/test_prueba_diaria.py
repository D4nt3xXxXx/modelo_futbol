import unittest
import pandas as pd
from prueba_diaria import tickets,historical
class DailyTests(unittest.TestCase):
    def test_tickets_cap_and_one_per_event(self):
        d=pd.DataFrame([dict(event_id="a",casa="ref",cuota=1.3,score=.72,prob_modelo=.78),
            dict(event_id="a",casa="ref",cuota=1.4,score=.70,prob_modelo=.75),
            dict(event_id="b",casa="ref",cuota=1.2,score=.74,prob_modelo=.8)])
        t=tickets(d,1.5,3,.65)
        self.assertEqual(len(t),1)
        t=tickets(d,40,3,.65)
        self.assertEqual(len(t),2)
        self.assertEqual(len({x["event_id"] for x in t[1]["legs"]}),2)
if __name__=="__main__":unittest.main()
