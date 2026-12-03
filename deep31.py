import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import *
V=build()
d={"openapi":"3.1.0","info":{"title":"t","version":"1"},"components":{"schemas":{"X":{"type":"bogus","minimum":"x"}}}}
for k in("3.1","3.1base"): print(k, [e.validator for e in V[k].iter_errors(d)][:3])
