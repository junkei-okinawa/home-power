"""テスト用の仮想機器でのテスト。実機の動きは確かめていない。

uv run python -m unittest discover -s power/river_ble/python/tests
"""
import asyncio
import pathlib
import sys
import types
import unittest

DEVICE = pathlib.Path(__file__).resolve().parent.parent / "device"
sys.path.insert(0, str(DEVICE))

# CPython には cryptolib がなく、efproto は pycryptodome を探す。ここで試す関数は暗号を使わない
sys.modules.setdefault("cryptolib", types.SimpleNamespace(aes=None))

import efproto as ep
import reserve

GOOD = {"backup_en": True, "backup_soc": 30, "soc": 40.0, "min_dsg_soc": 0, "max_chg_soc": 100}


class Fake:
    def __init__(self, values=GOOD, mode="apply"):
        self.values = dict(values)
        self.mode = mode
        self.sent = []
        self.t = 0

    def now_ms(self):
        return self.t

    async def next_values(self, timeout_ms):
        self.t += 1000
        return dict(self.values)

    async def send_reserve(self, soc):
        self.sent.append(soc)
        if self.mode == "raise":
            raise OSError("link down")
        if self.mode == "apply":
            self.values["backup_soc"] = soc


def change(fake, value, allow_charge=False):
    logs = []
    return asyncio.run(reserve.change(fake, value, allow_charge, logs.append)), logs


class Refuse(unittest.TestCase):
    def assert_refused(self, values, value, allow_charge=False):
        fake = Fake(values)
        self.assertEqual(change(fake, value, allow_charge)[0], "refused")
        self.assertEqual(fake.sent, [])

    def test_missing_value(self):
        for key in reserve.NEEDED:
            self.assert_refused({k: v for k, v in GOOD.items() if k != key}, 25)

    def test_low_battery(self):
        self.assert_refused(dict(GOOD, soc=19.0), 10)

    def test_reserve_disabled(self):
        self.assert_refused(dict(GOOD, backup_en=False), 25)

    def test_out_of_range(self):
        for values, value in ((GOOD, 4), (GOOD, 101), (dict(GOOD, min_dsg_soc=20), 19),
                              (dict(GOOD, max_chg_soc=80), 81)):
            self.assert_refused(values, value, allow_charge=True)

    def test_not_int(self):
        for value in (25.5, "25", True, None):
            self.assert_refused(GOOD, value)

    def test_charge_needs_permission(self):
        self.assert_refused(GOOD, 41)


class Write(unittest.TestCase):
    def test_written_once(self):
        for value, allow in ((25, False), (40, False), (45, True)):
            fake = Fake()
            self.assertEqual(change(fake, value, allow)[0], "written")
            self.assertEqual(fake.sent, [value])

    def test_same_value_is_unverified(self):
        # 設定値の変更が無視されても読み直しは一致するので、成功にしない
        for mode in ("apply", "ignore"):
            fake = Fake(mode=mode)
            self.assertEqual(change(fake, 30)[0], "unverified")
            self.assertEqual(fake.sent, [30])

    def test_mismatch_fails_without_retry(self):
        fake = Fake(mode="ignore")
        self.assertEqual(change(fake, 25)[0], "failed")
        self.assertEqual(fake.sent, [25])

    def test_disconnect_fails_without_retry(self):
        fake = Fake(mode="raise")
        self.assertEqual(change(fake, 25)[0], "failed")
        self.assertEqual(fake.sent, [25])


class Bytes(unittest.TestCase):
    def test_payload(self):
        # ha-ef-ble との突き合わせは host/verify_efproto.py
        self.assertEqual(ep.reserve_payload(30), bytes.fromhex("da02040801101e"))

    def test_truncated_float(self):
        # 項目 242 (bms_soc, float) が 2 バイトで切れている
        self.assertEqual(ep.parse_display(b"\x95\x0f\x00\x00"), {"_truncated": True})

    def test_payload_range(self):
        for soc in (0, 101):
            with self.assertRaises(ValueError):
                ep.reserve_payload(soc)


class Entry(unittest.TestCase):
    """river.set_reserve が、許した 1 台でないときは接続しない"""

    def test_other_target(self):
        opened = []
        fake_session = types.SimpleNamespace(Session=opened.append, log=lambda *a: None)
        sys.modules["session"] = fake_session
        try:
            import river
            river.load_config = lambda: {"serial": {"A": "x", "B": "y"}, "writable": "B"}
            self.assertEqual(river.set_reserve("A", 30), "refused")
        finally:
            del sys.modules["session"]
        self.assertEqual(opened, [])


class Deadline(unittest.TestCase):
    """読み飛ばすデータが届き続けても、期限で戻る (BLE はテスト用の仮想機器)"""

    def test_packet_times_out(self):
        clock = [0]
        fake_time = types.SimpleNamespace(
            ticks_ms=lambda: clock[0], ticks_add=lambda a, b: a + b, ticks_diff=lambda a, b: a - b)
        uuid = types.SimpleNamespace(UUID=lambda u: u)
        saved = {n: sys.modules.get(n) for n in ("aioble", "bluetooth", "session")}
        sys.modules.update(aioble=types.SimpleNamespace(), bluetooth=uuid)
        sys.modules.pop("session", None)
        try:
            import session
        finally:
            for name, module in saved.items():
                if module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = module
        session.time = fake_time

        class Notify:
            async def notified(self, timeout_ms):
                clock[0] += 500
                return ep.enc_frame(ep.FRAME_COMMAND, b"\x00") * 3

        s = session.Session("x")
        s.nch = Notify()
        with self.assertRaises(asyncio.TimeoutError):
            asyncio.run(s._packet(3000))
        self.assertLessEqual(clock[0], 3500)


if __name__ == "__main__":
    unittest.main()
