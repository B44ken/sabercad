"""python3 tests: every sentence of the spec, solids that touch, and whole models"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import models, spec, touching

sys.exit(any([spec.run(), touching.run(), models.run()]))
