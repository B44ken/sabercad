"""random numbers just as CPython makes them, so that a script with a seed gives the same part everywhere"""
from math import cos, log, pi, sin, sqrt


class Random:
    def __init__(self, seed=None):
        self.seed(seed)

    def seed(self, seed=None):
        if seed is None:
            import js
            seed = int(js.Math.random() * 2 ** 53)
        if not isinstance(seed, int):
            raise TypeError('here a seed has to be a whole number')
        seed, key = abs(seed), []
        while seed or not key:
            key.append(seed & 0xffffffff)
            seed >>= 32
        state = [19650218]
        for i in range(1, 624):
            state.append((1812433253 * (state[-1] ^ state[-1] >> 30) + i) & 0xffffffff)
        i, k = 1, 0
        for left in range(max(624, len(key)) + 623, 0, -1):
            last = state[i - 1] ^ state[i - 1] >> 30
            if left > 623:
                state[i] = ((state[i] ^ last * 1664525) + key[k] + k) & 0xffffffff
                k = (k + 1) % len(key)
            else:
                state[i] = ((state[i] ^ last * 1566083941) - i) & 0xffffffff
            i += 1
            if i == 624:
                state[0], i = state[623], 1
        state[0] = 0x80000000
        self.state, self.at, self.spare = state, 624, None

    def word(self):
        if self.at == 624:
            state = self.state
            for i in range(624):
                y = state[i] & 0x80000000 | state[(i + 1) % 624] & 0x7fffffff
                state[i] = state[(i + 397) % 624] ^ y >> 1 ^ (0x9908b0df if y & 1 else 0)
            self.at = 0
        y = self.state[self.at]
        self.at += 1
        y ^= y >> 11
        y ^= y << 7 & 0x9d2c5680
        y ^= y << 15 & 0xefc60000
        return y ^ y >> 18

    def random(self):
        return ((self.word() >> 5) * 67108864 + (self.word() >> 6)) / 9007199254740992

    def getrandbits(self, count):
        out = 0
        for at in range(0, count, 32):
            out |= self.word() >> max(0, 32 - (count - at)) << at
        return out

    def below(self, n):
        bits, left = 0, n
        while left:
            bits, left = bits + 1, left >> 1
        out = self.getrandbits(bits)
        while out >= n:
            out = self.getrandbits(bits)
        return out

    def randrange(self, start, stop=None, step=1):
        all = range(start) if stop is None else range(start, stop, step)
        if not len(all):
            raise ValueError('empty range for randrange()')
        return all[self.below(len(all))]

    def randint(self, a, b):
        return self.randrange(a, b + 1)

    def uniform(self, a, b):
        return a + (b - a) * self.random()

    def choice(self, items):
        if not len(items):
            raise IndexError('Cannot choose from an empty sequence')
        return items[self.below(len(items))]

    def choices(self, items, *, k=1):
        return [items[int(self.random() * len(items))] for _ in range(k)]

    def shuffle(self, items):
        for i in range(len(items) - 1, 0, -1):
            k = self.below(i + 1)
            items[i], items[k] = items[k], items[i]

    def sample(self, items, k):
        n, size = len(items), 21
        if not 0 <= k <= n:
            raise ValueError('Sample larger than population or is negative')
        if k > 5:
            power = 1
            while power < 3 * k:
                power *= 4
            size += power
        if n <= size:
            pool, out = list(items), []
            for i in range(k):
                at = self.below(n - i)
                out.append(pool[at])
                pool[at] = pool[n - i - 1]
            return out
        seen = []
        while len(seen) < k:
            at = self.below(n)
            if at not in seen:
                seen.append(at)
        return [items[at] for at in seen]

    def gauss(self, mu=0.0, sigma=1.0):
        z, self.spare = self.spare, None
        if z is None:
            angle, far = self.random() * 2 * pi, sqrt(-2 * log(1 - self.random()))
            z, self.spare = cos(angle) * far, sin(angle) * far
        return mu + z * sigma


_one = Random()
seed, random, getrandbits, randrange, randint, uniform = _one.seed, _one.random, _one.getrandbits, _one.randrange, _one.randint, _one.uniform
choice, choices, shuffle, sample, gauss = _one.choice, _one.choices, _one.shuffle, _one.sample, _one.gauss
