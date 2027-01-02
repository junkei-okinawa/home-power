# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client>=2,<3", "google-auth>=2,<3"]
# ///
"""前月のポタ電 A の記録を集計し、当月の「月次見直し」の予定の説明欄へ追記する。

毎月 1 日に systemd タイマーから実行する。同じ月を 2 回追記しない。
  uv run monthly_report.py                      # 前月を集計して追記
  uv run monthly_report.py --month 2026-12 --dry-run   # 表示だけ
"""

import argparse
import calendar
import csv
import gzip
import html
import http.client
import json
import re
import subprocess
import sys
import traceback
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

CONF = Path.home() / ".config" / "farmverse"
CSV_PATH = Path.home() / "river_a_charge_log.csv"
SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
TITLE = "FarmVerse 電源の月次見直し"


class ReportError(RuntimeError):
    """このファイルで文面を決める失敗。秘密の値を含まないので、文面も通知に入れる。"""


def read_rows(csv_path: Path, month: str) -> list[tuple[str, int | None, str]]:
    """ローテーション済み (.gz を含む) のファイルから、その月の行を時刻順に返す。"""
    rows = {}
    for path in csv_path.parent.glob(csv_path.name + "*"):
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt", newline="", errors="replace") as f:
            for row in csv.reader(f):
                if len(row) >= 3 and row[0].startswith(month):
                    charge = int(row[1]) if row[1].isdigit() else None
                    rows[row[0]] = (row[0], charge, row[2])
    return [rows[key] for key in sorted(rows)]


def summarize(rows: list, log_lines: list[str], month: str) -> str:
    grid_starts, previous = 0, None
    for _, _, status in rows:
        words = status.split()
        if not words:
            continue
        if previous == "OB" and words[0] == "OL":
            grid_starts += 1
        previous = words[0]
    charges = [charge for _, charge, _ in rows if charge is not None]
    full_days = len({time[:10] for time, charge, _ in rows if charge is not None and charge >= 100})
    year, mon = map(int, month.split("-"))
    minutes = calendar.monthrange(year, mon)[1] * 24 * 60
    notices = [line for line in log_lines if "通知: " in line]
    op_fail = sum(("にできない" in n) or ("応答しない" in n) for n in notices)
    power_loss = sum("給電が止まった" in n for n in notices)
    return "\n".join(
        [
            f"【{month} の集計】",
            f"系統で充電した回数: {grid_starts}",
            f"A が100%になった日数: {full_days}",
            f"残量の最低値: {f'{min(charges)}%' if charges else '記録なし'}",
            f"プラグ操作の失敗: {op_fail} / 給電停止: {power_loss}",
            f"残量を記録できた割合: {min(100, round(100 * len(charges) / minutes))}%",
        ]
    )


def guard_log(month: str) -> list[str]:
    first = datetime.strptime(month, "%Y-%m")
    end = (first + timedelta(days=32)).replace(day=1)
    out = subprocess.run(
        ["journalctl", "_SYSTEMD_USER_UNIT=farmverse-plug-guard.service", "-o", "cat",
         "--no-pager", f"--since={first:%Y-%m-%d} 00:00:00", f"--until={end:%Y-%m-%d} 00:00:00"],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.splitlines()


def has_heading(description: str, heading: str) -> bool:
    """見出しだけの行があるか。文中で見出しを引用した行は数えない。"""
    # カレンダーの画面で編集すると説明欄が HTML になるので、改行のタグは行に直して残りは外す
    text = re.sub(r"<br\s*/?>|</?(?:p|div|ul|ol|li)\b[^>]*>", "\n", description)
    text = html.unescape(re.sub(r"</?[A-Za-z][^<>\n]*>", "", text))
    return any(line.strip() == heading for line in text.splitlines())


def append_to_event(service, calendar_id: str, event_month: date, text: str) -> bool:
    """event_month の 2〜8 日にある見直しの予定へ追記する。追記済みなら False。"""
    start = event_month.replace(day=2)
    events = (
        service.events()
        .list(calendarId=calendar_id, singleEvents=True, q=TITLE,
              timeMin=f"{start}T00:00:00+09:00",
              timeMax=f"{start.replace(day=9)}T00:00:00+09:00")
        .execute()
        .get("items", [])
    )
    events = [e for e in events if e.get("summary") == TITLE]
    if not events:
        raise ReportError(f"{event_month:%Y-%m} の「{TITLE}」の予定が見つからない")
    description = events[0].get("description", "")
    heading = text.splitlines()[0]
    if has_heading(description, heading):
        return False
    service.events().patch(
        calendarId=calendar_id, eventId=events[0]["id"],
        body={"description": f"{description}\n\n{text}"},
    ).execute()
    saved = service.events().get(calendarId=calendar_id, eventId=events[0]["id"]).execute()
    if not has_heading(saved.get("description", ""), heading):
        raise ReportError("追記したが、読み直した説明欄に見出しがない")
    return True


def build_service():
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds = service_account.Credentials.from_service_account_file(
        CONF / "calendar-sa.json", scopes=SCOPES
    )
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def env_value(name: str, key: str) -> str:
    path = CONF / name
    if path.exists():
        for line in path.read_text().splitlines():
            if line.startswith(f"{key}="):
                return line.split("=", 1)[1].strip().strip("\"'")
    return ""


def notify(message: str) -> None:
    url = env_value("notify.env", "SLACK_WEBHOOK_URL")
    if not url:
        print("Slack の設定がないため通知しない", file=sys.stderr)
        return
    try:
        request = urllib.request.Request(
            url, data=json.dumps({"text": message}).encode(),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(request, timeout=10).close()
    # 形式が誤った URL の例外は文面に URL を含むので、型名だけを出す
    except (OSError, ValueError, http.client.HTTPException) as error:
        print(f"Slack へ送れない: {type(error).__name__}", file=sys.stderr)


def redact(text: str, secret: str) -> str:
    """URL の中の形も含めて、秘密の値を伏せる。"""
    for value in (secret, urllib.parse.quote(secret, safe="")):
        if value:
            text = text.replace(value, "(伏せた)")
    return text


def main() -> None:
    today = date.today()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--month", default=f"{today.replace(day=1) - timedelta(days=1):%Y-%m}")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        rows = read_rows(CSV_PATH, args.month)
        # 記録が止まっているのに「0%」の集計を追記すると、追記済みになって直せない
        if not any(charge is not None for _, charge, _ in rows):
            raise ReportError("残量の記録がない (残量が読めた行が 0)")
        text = summarize(rows, guard_log(args.month), args.month)
        print(text)
        if args.dry_run:
            return
        # 追記先は、集計した月の翌月の予定
        event_month = (datetime.strptime(args.month, "%Y-%m").date() + timedelta(days=32)).replace(day=1)
        added = append_to_event(
            build_service(), env_value("calendar.env", "CALENDAR_ID"), event_month, text
        )
        if added:
            print("予定に追記した")
        else:
            # 定期実行は月 1 回なので、追記しないのは手で実行し直したときか異常のとき
            print("追記済みのため何もしない")
            notify(f"[FarmVerse 電源] {args.month} の集計は、予定に見出しがあるため追記しなかった")
    # 投げ直すと ID を含むトレースバックがそのまま出るので、ここで受けて伏せてから終了コード 1 にする
    except Exception as error:  # noqa: BLE001
        # 外部ライブラリの例外の文面は、URL や ID を含むことがあるので型名だけにする
        reason = str(error) if isinstance(error, ReportError) else type(error).__name__
        if not args.dry_run:  # 表示だけの実行では、何も送らない
            notify(f"[FarmVerse 電源] {args.month} の月次集計に失敗: {reason}")
        # Google API の例外の文面は、カレンダー ID を含む URL を持つ。調べられるように残し、ID は伏せる
        print(redact(traceback.format_exc(), env_value("calendar.env", "CALENDAR_ID")), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
