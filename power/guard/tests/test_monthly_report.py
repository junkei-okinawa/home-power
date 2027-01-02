import gzip
import importlib.util
from datetime import date
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "monthly_report", Path(__file__).resolve().parents[1] / "monthly_report.py"
)
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


class FakeCalendar:
    def __init__(self, items):
        self.items, self.patches = items, []

    def events(self):
        return self

    def list(self, **kwargs):
        self._result = {"items": self.items}
        return self

    def patch(self, **kwargs):
        self.patches.append(kwargs)
        self.items[0]["description"] = kwargs["body"]["description"]
        self._result = {}
        return self

    def get(self, **kwargs):
        self._result = self.items[0]
        return self

    def execute(self):
        return self._result


def test_reads_rotated_files_and_counts(tmp_path):
    path = tmp_path / "log.csv"
    with gzip.open(tmp_path / "log.csv-20270115.gz", "wt") as f:
        f.write("time,charge,status\n2027-01-01 00:00:00,25,OB DISCHRG\n2027-01-01 00:01:00,26,OL CHRG\n")
    path.write_text(
        "time,charge,status\n2027-01-20 12:00:00,100,OB\n2027-01-20 12:01:00,,\n"
        "2027-01-21 00:00:00,24,OB\n2027-01-21 00:01:00,27,OL CHRG\n2027-02-01 00:00:00,9,OB\n"
    )
    lines = [
        "2027-01-05 通知: プラグ 1 が 300 秒応答しない",
        "2027-01-05 通知: ThinkPad への給電が止まった",
        "2027-01-05 通知: プラグ 1 の応答が戻った",
    ]
    text = report.summarize(report.read_rows(path, "2027-01"), lines, "2027-01")
    assert "系統で充電した回数: 2" in text
    assert "A が100%になった日数: 1" in text
    assert "残量の最低値: 24%" in text
    assert "プラグ操作の失敗: 1 / 給電停止: 1" in text


def test_appends_only_once():
    fake = FakeCalendar([{"id": "1", "summary": report.TITLE, "description": "元の説明"}])
    text = "【2027-01 の集計】\n系統で充電した回数: 2"
    assert report.append_to_event(fake, "cal", date(2027, 2, 1), text)
    assert not report.append_to_event(fake, "cal", date(2027, 2, 1), text)
    assert len(fake.patches) == 1
    assert fake.items[0]["description"].startswith("元の説明\n\n【2027-01")


def test_missing_event_is_an_error():
    with pytest.raises(report.ReportError):
        report.append_to_event(FakeCalendar([]), "cal", date(2027, 2, 1), "x")


# 2027-01-02 の予定の説明欄。確認項目が見出しを引用している
QUOTING = (
    "確認すること:\n"
    "1. この説明欄の下に【2026-12 の集計】が追記されている (1月1日 8:05 に実行)"
)
DECEMBER = "【2026-12 の集計】\n系統で充電した回数: 2"


def event(description):
    return FakeCalendar([{"id": "1", "summary": report.TITLE, "description": description}])


def test_appends_when_description_only_quotes_heading():
    fake = event(QUOTING)
    assert report.append_to_event(fake, "cal", date(2027, 1, 1), DECEMBER)
    assert fake.items[0]["description"] == f"{QUOTING}\n\n{DECEMBER}"
    assert not report.append_to_event(fake, "cal", date(2027, 1, 1), DECEMBER)


def test_finds_heading_in_html_description():
    fake = event("元の説明<br><br><b>【2026-12 の集計】</b><br>系統で充電した回数: 2")
    assert not report.append_to_event(fake, "cal", date(2027, 1, 1), DECEMBER)
    assert not fake.patches


def test_unsaved_append_is_an_error():
    class Unsaved(FakeCalendar):
        def patch(self, **kwargs):
            self._result = {}
            return self

    fake = Unsaved([{"id": "1", "summary": report.TITLE, "description": QUOTING}])
    with pytest.raises(RuntimeError):
        report.append_to_event(fake, "cal", date(2027, 1, 1), DECEMBER)


ONE_ROW = [("2026-12-01 00:00:00", 50, "OL")]


@pytest.mark.parametrize("added", [True, False])
def test_notifies_only_when_not_appended(monkeypatch, added):
    sent = []
    monkeypatch.setattr("sys.argv", ["monthly_report.py", "--month", "2026-12"])
    monkeypatch.setattr(report, "read_rows", lambda *a: ONE_ROW)
    monkeypatch.setattr(report, "guard_log", lambda *a: [])
    monkeypatch.setattr(report, "build_service", lambda: None)
    monkeypatch.setattr(report, "env_value", lambda *a: "cal")
    monkeypatch.setattr(report, "append_to_event", lambda *a: added)
    monkeypatch.setattr(report, "notify", sent.append)
    report.main()
    assert len(sent) == (0 if added else 1)


def test_keeps_plain_text_angle_brackets():
    # タグでない「<」「>」を消すと、あいだの見出しの行もなくなる
    fake = event("残量 < 25%\n【2026-12 の集計】\n残量 > 40%")
    assert not report.append_to_event(fake, "cal", date(2027, 1, 1), DECEMBER)


@pytest.mark.parametrize(
    "error, reason",
    [
        (report.ReportError("読み直した説明欄に見出しがない"), "読み直した説明欄に見出しがない"),
        (ValueError("https://example.invalid/dummy"), "ValueError"),
    ],
)
def test_notifies_and_raises_when_append_fails(monkeypatch, error, reason):
    def fail(*args):
        raise error

    sent = []
    monkeypatch.setattr("sys.argv", ["monthly_report.py", "--month", "2026-12"])
    monkeypatch.setattr(report, "read_rows", lambda *a: ONE_ROW)
    monkeypatch.setattr(report, "guard_log", lambda *a: [])
    monkeypatch.setattr(report, "build_service", lambda: None)
    monkeypatch.setattr(report, "env_value", lambda *a: "cal")
    monkeypatch.setattr(report, "append_to_event", fail)
    monkeypatch.setattr(report, "notify", sent.append)
    with pytest.raises(SystemExit):
        report.main()
    assert sent == [f"[FarmVerse 電源] 2026-12 の月次集計に失敗: {reason}"]


def test_logs_when_webhook_is_not_set(monkeypatch, capsys):
    monkeypatch.setattr(report, "env_value", lambda *a: "")
    report.notify("本文")
    assert "Slack の設定がないため通知しない" in capsys.readouterr().err


@pytest.mark.parametrize("url", ["dummy-not-a-url", "http://example.invalid:dummy/path"])
def test_broken_webhook_url_is_not_logged(monkeypatch, capsys, url):
    monkeypatch.setattr(report, "env_value", lambda *a: url)
    report.notify("本文")
    err = capsys.readouterr().err
    assert "Slack へ送れない" in err
    assert "dummy" not in err


@pytest.mark.parametrize("rows", [[], [("2026-12-01 00:00:00", None, "")]])
def test_month_without_charge_records_is_not_appended(monkeypatch, rows):
    def append(*args):
        raise AssertionError("追記してはいけない")

    sent = []
    monkeypatch.setattr("sys.argv", ["monthly_report.py", "--month", "2026-12"])
    monkeypatch.setattr(report, "read_rows", lambda *a: rows)
    monkeypatch.setattr(report, "guard_log", lambda *a: [])
    monkeypatch.setattr(report, "append_to_event", append)
    monkeypatch.setattr(report, "notify", sent.append)
    with pytest.raises(SystemExit):
        report.main()
    assert sent == ["[FarmVerse 電源] 2026-12 の月次集計に失敗: 残量の記録がない (残量が読めた行が 0)"]


def test_dry_run_failure_does_not_notify(monkeypatch):
    sent = []
    monkeypatch.setattr("sys.argv", ["monthly_report.py", "--month", "2026-12", "--dry-run"])
    monkeypatch.setattr(report, "read_rows", lambda *a: [])
    monkeypatch.setattr(report, "notify", sent.append)
    with pytest.raises(SystemExit):
        report.main()
    assert not sent


def test_calendar_id_is_not_logged(monkeypatch, capsys):
    calendar_id = "dummy@group.calendar.google.com"

    def fail(*args):
        quoted = "dummy%40group.calendar.google.com"
        raise ValueError(f"404 https://example.invalid/calendars/{quoted}/events ({calendar_id})")

    monkeypatch.setattr("sys.argv", ["monthly_report.py", "--month", "2026-12"])
    monkeypatch.setattr(report, "read_rows", lambda *a: ONE_ROW)
    monkeypatch.setattr(report, "guard_log", lambda *a: [])
    monkeypatch.setattr(report, "build_service", lambda: None)
    monkeypatch.setattr(report, "env_value", lambda *a: calendar_id)
    monkeypatch.setattr(report, "append_to_event", fail)
    monkeypatch.setattr(report, "notify", lambda message: None)
    with pytest.raises(SystemExit) as exit_info:
        report.main()
    err = capsys.readouterr().err
    assert exit_info.value.code == 1
    assert "ValueError: 404" in err  # 調べるための情報は残る
    assert "dummy" not in err
