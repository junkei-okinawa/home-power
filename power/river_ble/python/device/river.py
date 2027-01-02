"""C6 で実行する入口。使い方は ../README.md"""
import asyncio
import json

import reserve
from session import Session, log


def load_config():
    with open("/river_config.json") as f:
        return json.load(f)


def target(config, name):
    serial = config["serial"].get(name)
    if not serial:
        raise ValueError("river_config.json に %r がない" % name)
    return serial


async def _with_session(serial, body):
    session = Session(serial)
    try:
        await session.open()
        log("認証 OK: …%s" % serial[-4:])
        return await body(session)
    finally:
        await session.close()
        log("切断")


def read(name, seconds=20):
    async def body(session):
        values = {}
        end = session.now_ms() + seconds * 1000
        shown = 0
        while session.now_ms() < end:
            values.update(await session.next_values(3000))
            if values and session.now_ms() - shown > 5000:
                shown = session.now_ms()
                log(" ".join("%s=%s" % kv for kv in sorted(values.items())))

    asyncio.run(_with_session(target(load_config(), name), body))


def set_reserve(name, value, allow_charge=False):
    """設定値の変更を許した 1 台 (config の writable) のバックアップリザーブを 1 回だけ変更する"""
    config = load_config()
    if name != config.get("writable"):
        log("設定値を変更しなかった: %r は変更を許した 1 台でない" % name)
        return "refused"
    result = asyncio.run(_with_session(
        target(config, name), lambda s: reserve.change(s, value, allow_charge, log)))
    log("結果: %s" % result)
    return result
