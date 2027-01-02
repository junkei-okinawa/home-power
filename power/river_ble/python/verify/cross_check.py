"""tc_fp_custom と Python 版を大量の入力で突き合わせる。版を上げるときに実行する (数分)"""
import pathlib
import subprocess
import sys

import cases

CRATE = pathlib.Path(__file__).resolve().parents[2]


def main():
    rows = list(cases.valid(3000))
    bad = cases.invalid()
    stdin = "".join(f"{k.hex()} {p.hex()}\n" for k, p, _ in rows)
    five = (5).to_bytes(21, "big").hex()
    stdin += "".join(f"{five} {p.hex()}\n" for p in bad)
    out = subprocess.run(["cargo", "run", "-q", "--release", "--locked", "--example", "cross_check"],
                         cwd=CRATE, input=stdin, stdout=subprocess.PIPE, text=True, check=True).stdout.split()
    want = [r.hex() for _, _, r in rows] + ["none"] * len(bad)
    ng = sum(a != b for a, b in zip(out, want)) + abs(len(out) - len(want))
    print(f"cases {len(want)} mismatch {ng}")
    return 1 if ng else 0


if __name__ == "__main__":
    sys.exit(main())
