"""shapes are made in several threads at once"""
import threading

from saber import *

done = {}


def work(thread):
    for i in range(3):
        done[thread, i] = soften(Cube(5 + i) - Disc(1) * Line(z=20), .7) + Cube(1) * (0, 0, 4)


threads = [threading.Thread(target=work, args=(t,)) for t in range(4)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
export(done[t, i] * (20 * i, 20 * t, 0) for t in range(4) for i in range(3))
