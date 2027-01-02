"""バックアップリザーブの設定値を変更してよいかの判断と、変更の手順 (BLE に依存しない)。

session には次の 3 つが要る:
  now_ms()                       単調に増える時刻 (ミリ秒)
  await next_values(timeout_ms)  届いたデータを 1 つ読んで dict で返す。なければ空の dict
  await send_reserve(soc)        設定値の変更を 1 回送る
"""

MIN_SOC = 20  # これより残量が少ないときは設定値を変更しない
MIN_RESERVE = 5  # アプリのリザーブ画面の下限
NEEDED = ("backup_en", "backup_soc", "soc", "min_dsg_soc", "max_chg_soc")


def refusal(values, value, allow_charge):
    """設定値を変更しない理由を返す。変更してよければ None"""
    if not isinstance(value, int) or isinstance(value, bool):
        return "指定値が整数でない"
    missing = [k for k in NEEDED if k not in values]
    if missing:
        return "今の値がそろわない: %s" % " ".join(missing)
    if not values["backup_en"]:
        return "バックアップリザーブが無効 (変更すると有効になるので、アプリで確かめる)"
    if values["soc"] < MIN_SOC:
        return "残量が %d%% 未満" % MIN_SOC
    low = max(values["min_dsg_soc"], MIN_RESERVE)
    if not low <= value <= values["max_chg_soc"]:
        return "指定値が %d〜%d%% の外" % (low, values["max_chg_soc"])
    if value > values["soc"] and not allow_charge:
        return "指定値が残量より上 (AC 充電が始まる)。allow_charge=True が要る"
    return None


async def _read_until(session, done, timeout_ms):
    values = {}
    end = session.now_ms() + timeout_ms
    while session.now_ms() < end:
        values.update(await session.next_values(3000))
        if done(values):
            break
    return values


async def change(session, value, allow_charge, log):
    """次のどれかを返す。やり直さない。

    "written"     設定値を変更して、読み直した値が変わった
    "unverified"  今と同じ値を指定した。読み直しは一致するが、機器が受け付けたかは分からない
    "refused"     設定値を変更しなかった
    "failed"      読み直せなかった、または途中で失敗した
    """
    before = await _read_until(session, lambda v: all(k in v for k in NEEDED), 20000)
    reason = refusal(before, value, allow_charge)
    if reason:
        log("設定値を変更しなかった: %s" % reason)
        return "refused"
    log("変更前: backup_soc=%d soc=%s。%d に変更する" % (before["backup_soc"], before["soc"], value))

    def applied(v):
        return v.get("backup_soc") == value and v.get("backup_en") is True

    try:
        await session.send_reserve(value)
        after = await _read_until(session, applied, 20000)
    except Exception as e:
        log("失敗: %r。変更できたかは分からない。アプリで確かめる" % e)
        return "failed"
    if not applied(after):
        log("失敗: 読み直しが一致しない (backup_soc=%s)。アプリで確かめる" % after.get("backup_soc"))
        return "failed"
    if before["backup_soc"] == value:
        log("値が変わらないので、反映は確認できない: backup_soc=%d" % value)
        return "unverified"
    log("読み直し OK: backup_soc=%d" % value)
    return "written"
