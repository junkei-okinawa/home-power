"""検証用の入力と、Python 版 (device/ecdh160.py) の答えを作る。実機の鍵は使わない"""
import pathlib
import random
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "device"))
import ecdh160 as e  # noqa: E402

G = e._i2b(e.GX, 20) + e._i2b(e.GY, 20)
SPECIAL = [1, 2, 3, 15, 16, e.N - 1, e.N - 2, 2**159, 2**160]


def answer(k, point):
    x, y = e.mul(k, e._b2i(point[:20]), e._b2i(point[20:]))
    return e._i2b(x, 20) + e._i2b(y, 20)


def valid(count):
    """(k, 点, 答え) の列。点は、3 件に 1 件が基点、ほかは検証用の公開鍵"""
    rng = random.Random(1)
    for i in range(count):
        k = SPECIAL[i] if i < len(SPECIAL) else rng.randrange(1, e.N)
        point = G if i % 3 == 0 else e.public_bytes(rng.randrange(1, e.N))
        yield k.to_bytes(21, "big"), point, answer(k, point)


def invalid():
    """受け付けてはいけない点"""
    off = bytearray(G)
    off[-1] ^= 1
    return [bytes(off), bytes(40), b"\xff" * 40]
