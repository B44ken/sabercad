"""python3 tests: every sentence of the spec, solids that touch, and whole models"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import models, order, spec, speed, touching

bad = [spec.run(), touching.run(), order.run(), models.run()]
speed.run()
sys.exit(any(bad))
