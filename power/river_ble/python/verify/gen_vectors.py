"""固定の入力と答え (../../tests/vectors/mod.rs) を作る。--check は、今の Python 版と一致するかだけを確かめる"""
import pathlib
import sys

import cases

OUT = pathlib.Path(__file__).resolve().parents[2] / "tests" / "vectors" / "mod.rs"


def render():
    lines = ["// gen_vectors.py が作る。手で直さない。値はすべて検証用 (実機の鍵ではない)",
             "pub const VALID: &[(&str, &str, &str)] = &["]
    lines += [f'    ("{k.hex()}", "{p.hex()}", "{r.hex()}"),' for k, p, r in cases.valid(100)]
    lines += ["];", "pub const INVALID: &[&str] = &["]
    lines += [f'    "{p.hex()}",' for p in cases.invalid()]
    return "\n".join(lines + ["];", ""])


def main(argv):
    if "--check" not in argv:
        OUT.write_text(render())
        return 0
    if OUT.read_text() != render():
        print("tests/vectors/mod.rs が今の ecdh160.py と一致しない")
        return 1
    print("tests/vectors/mod.rs は今の ecdh160.py と一致する")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
