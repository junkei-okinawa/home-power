# 認証の手順は rabits/ha-ef-ble の eflib/connection.py を MicroPython 向けに書き直したもの。
#
# 元のコード: https://github.com/rabits/ha-ef-ble (commit f5455a4)
#   Apache License 2.0 (../LICENSE-APACHE)。移植した範囲と変更点は ../THIRD_PARTY.md を参照。
"""River 3 Plus に BLE で接続して認証する (MicroPython 専用、aioble が要る)。

C6 の中に置くファイル: /keydata.bin /ecoflow_user_id /river_config.json
"""
import asyncio
import hashlib
import time
from collections import deque

import aioble
import bluetooth
import ecdh160
import efproto as ep

EF_MFR = 46517
UUIDS = (  # (write, notify)
    (bluetooth.UUID("6e400002-b5a3-f393-e0a9-e50e24dcca9e"),
     bluetooth.UUID("6e400003-b5a3-f393-e0a9-e50e24dcca9e")),
    (bluetooth.UUID("00000002-0000-1000-8000-00805f9b34fb"),
     bluetooth.UUID("00000003-0000-1000-8000-00805f9b34fb")),
    # River 3 Plus は 16 ビットの短い形で公開している (MicroPython では 128 ビット形と一致しない)
    (bluetooth.UUID(0x0002), bluetooth.UUID(0x0003)),
)


def log(*a):
    print("%7d" % time.ticks_ms(), *a)


async def _find_device(serial):
    async with aioble.scan(20000, interval_us=30000, window_us=30000, active=True) as sc:
        async for r in sc:
            for mid, data in r.manufacturer():
                if mid == EF_MFR and bytes(data[1:17]).decode() == serial:
                    return r.device, bytes(data)
    return None, None


async def _find_chars(conn):
    # aioble は探索を同時に 1 つしかできないので、サービスを全部集めてから特性を探す
    svcs = []
    async for svc in conn.services():
        svcs.append(svc)
    chars = {}
    for svc in svcs:
        async for ch in svc.characteristics():
            chars[ch.uuid] = ch
    for w, n in UUIDS:
        if w in chars and n in chars:
            return chars[w], chars[n]
    raise RuntimeError("EcoFlow の GATT が見つからない")


class Session:
    def __init__(self, serial):
        self.serial = serial
        self.conn = None
        self.reader = ep.FrameReader()
        self.pending = []
        self.start = time.ticks_ms()

    def now_ms(self):
        return time.ticks_diff(time.ticks_ms(), self.start)

    async def _frame(self, timeout_ms):
        deadline = time.ticks_add(time.ticks_ms(), timeout_ms)
        while True:
            left = time.ticks_diff(deadline, time.ticks_ms())
            if left <= 0:
                raise asyncio.TimeoutError()
            if self.pending:
                return self.pending.pop(0)
            self.pending += self.reader.feed(await self.nch.notified(timeout_ms=left))

    async def _send(self, data):
        await self.wch.write(data, response=True, timeout_ms=3000)

    async def _simple_reply(self, expected_type, min_len):
        deadline = time.ticks_add(time.ticks_ms(), 10000)
        while True:
            ft, body = await self._frame(time.ticks_diff(deadline, time.ticks_ms()))
            if ft == ep.FRAME_COMMAND and body[:1] == bytes([expected_type]) and len(body) >= min_len:
                return body

    async def _packet(self, timeout_ms):
        """timeout_ms の間に読めるパケットがなければ TimeoutError (読み飛ばす分も含めた期限)"""
        deadline = time.ticks_add(time.ticks_ms(), timeout_ms)
        while True:
            ft, body = await self._frame(time.ticks_diff(deadline, time.ticks_ms()))
            if ft == ep.FRAME_COMMAND:
                continue  # 平文の再送 (ハンドシェイクの複製) は捨てる
            p = ep.parse_packet(ep.aes_decrypt(self.key, self.iv, body))
            if p is not None:
                return p

    async def _send_raw(self, raw):
        await self._send(ep.enc_frame(ep.FRAME_PROTOCOL, raw, self.key, self.iv))

    async def _send_auth(self, cmd_id, payload=b""):
        await self._send_raw(ep.packet_bytes(0x21, 0x35, 0x35, cmd_id, payload))

    async def open(self):
        with open("/ecoflow_user_id") as f:
            user_id = f.read().strip()
        dev, mfr = await _find_device(self.serial)
        if dev is None:
            raise RuntimeError("…%s が見つからない" % self.serial[-4:])
        if ep.encrypt_type_from_adv(mfr) != 7:
            raise RuntimeError("encrypt_type 7 以外は未対応")
        bluetooth.BLE().config(mtu=247)
        self.conn = await dev.connect(timeout_ms=15000)
        try:
            await self.conn.exchange_mtu(247)
        except Exception as e:
            # C6 では OSError(120) になる。原因は未調査 (通信はできた)
            log("MTU 交換: %r" % e)
            await asyncio.sleep_ms(300)
        self.wch, self.nch = await _find_chars(self.conn)
        await self.nch.subscribe(notify=True)
        self.nch._notify_queue = deque((), 64)  # aioble の既定 (1 件) では通知を取りこぼす

        # A. ECDH (SECP160r1)
        d = ecdh160.gen_private()
        await self._send(ep.enc_frame(ep.FRAME_COMMAND, b"\x01\x00" + ecdh160.public_bytes(d)))
        r = await self._simple_reply(0x01, 43)
        size = {1: 52, 2: 56, 3: 64, 4: 64}.get(r[2], 40)
        shared = ecdh160.shared_secret(d, r[3:3 + size])
        self.key, self.iv = shared[:16], hashlib.md5(shared).digest()

        # B. セッション鍵
        await self._send(ep.enc_frame(ep.FRAME_COMMAND, b"\x02"))
        r = await self._simple_reply(0x02, 33)
        info = ep.aes_decrypt(self.key, self.iv, r[1:])
        with open("/keydata.bin", "rb") as kd:
            def kd16(pos):
                kd.seek(pos)
                return kd.read(16)

            self.key = ep.session_key(kd16, info[16:18], info[:16])

        # C. 認証状態
        await self._send_auth(0x89)
        end = self.now_ms() + 10000
        while True:
            p = await self._packet(end - self.now_ms())
            if p[0] == 0x35 and p[2] == 0x35:
                break

        # D. ログイン (MD5(UserID + SN))
        await self._send_auth(0x86, ep.auth_payload(user_id, self.serial))
        end = self.now_ms() + 15000
        while self.now_ms() < end:
            src, _dst, cs, ci, pl = await self._packet(10000)
            if src == 0x35 and cs == 0x35 and ci == 0x86:
                if pl != b"\x00":
                    raise RuntimeError("認証に失敗: %s" % ep.AUTH_ERRORS.get(pl[0] if len(pl) == 1 else -1, "Unknown"))
                return
            if src == 0x02 and cs == 0xFE and ci == 0x15:
                return
        raise RuntimeError("認証の応答がない")

    async def next_values(self, timeout_ms):
        try:
            src, _dst, cs, ci, pl = await self._packet(timeout_ms)
        except asyncio.TimeoutError:
            return {}
        if src == 0x02 and cs == 0xFE and ci == 0x15:
            return ep.parse_display(pl)
        return {}  # 時刻の問い合わせなどには応答しない

    async def send_reserve(self, soc):
        await self._send_raw(ep.reserve_packet(soc))

    async def close(self):
        if self.conn is not None:
            await self.conn.disconnect()
