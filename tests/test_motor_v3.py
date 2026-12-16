import unittest
import numpy as np
from motor_v3 import calibrar,aplicar,distrib,dispersión
class V3Tests(unittest.TestCase):
    def test_calibration(self):
        p=np.linspace(.1,.9,100);y=(p>.5).astype(int)
        m=calibrar(p,y)
        a=aplicar(m,p)
        self.assertTrue(np.isfinite(a).all())
        self.assertTrue((np.diff(a)>=0).all())
    def test_distrib(self):
        self.assertGreater(distrib(np.array([3.]),.2,1.5)[0],distrib(np.array([3.]),.2,3.5)[0])
