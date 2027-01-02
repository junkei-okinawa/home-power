"""rust/ecdh-check の固定の値と、今の ecdh160.py が一致するかを確かめる"""
import pathlib
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "rust" / "ecdh-check"))
import cases  # noqa: E402  (device/ も読み込めるようにする)
import ecdh160  # noqa: E402
import gen_vectors  # noqa: E402


class Vectors(unittest.TestCase):
    def test_vectors_are_up_to_date(self):
        self.assertTrue(gen_vectors.OUT.read_text() == gen_vectors.render(),
                        "tests/vectors.rs が古い。gen_vectors.py で作り直す")

    def test_python_refuses_points_off_the_curve(self):
        for point in cases.invalid():
            with self.assertRaises(ValueError):
                ecdh160.shared_secret(5, point)


if __name__ == "__main__":
    unittest.main()
