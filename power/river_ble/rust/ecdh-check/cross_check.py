"""tc_fp_custom と Python 版を大量の入力で突き合わせる。版を上げるときに実行する (数分)"""
import pathlib
import subprocess
import sys

import cases

HERE = pathlib.Path(__file__).resolve().parent


def main():
    rows = list(cases.valid(3000))
    bad = cases.invalid()
    stdin = "".join("%s %s\n" % (k.hex(), p.hex()) for k, p, _ in rows)
    stdin += "".join("%s %s\n" % ((5).to_bytes(21, "big").hex(), p.hex()) for p in bad)
    out = subprocess.run(["cargo", "run", "-q", "--release", "--locked"], cwd=HERE, input=stdin,
                         capture_output=True, text=True, check=True).stdout.split()
    want = [r.hex() for _, _, r in rows] + ["none"] * len(bad)
    ng = sum(a != b for a, b in zip(out, want)) + abs(len(out) - len(want))
    print("cases %d mismatch %d" % (len(want), ng))
    return 1 if ng else 0


if __name__ == "__main__":
    sys.exit(main())
