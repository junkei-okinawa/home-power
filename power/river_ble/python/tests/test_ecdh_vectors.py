"""Rust のテストの固定の値 (../../tests/vectors/mod.rs) と、今の ecdh160.py が一致するかを確かめる"""
import pathlib
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "verify"))
import cases  # device/ も読み込めるようにする
import ecdh160
import gen_vectors


class Vectors(unittest.TestCase):
    def test_vectors_are_up_to_date(self):
        self.assertTrue(gen_vectors.OUT.read_text() == gen_vectors.render(),
                        "tests/vectors/mod.rs が古い。verify/gen_vectors.py で作り直す")

    def test_python_refuses_points_off_the_curve(self):
        for point in cases.invalid():
            with self.assertRaises(ValueError):
                ecdh160.shared_secret(5, point)


if __name__ == "__main__":
    unittest.main()
