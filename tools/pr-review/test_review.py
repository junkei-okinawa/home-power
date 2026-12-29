"""偽の gh・claude・App を使う。実物の GitHub と claude では未確認の部分は README を参照。"""

import json
import unittest
from unittest import mock

import review as r

BOT = "farmverse-claude-review[bot]"
DIFF = """diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -1,2 +1,3 @@
 x = 1
-y = 2
+y = 3
+z = 4
"""


def raw(model="sonnet", must=0, rec=0, commit="h1", login=BOT, kind="Bot", state="COMMENTED", at="2026-01-01T00:00:00Z", id=1):
    return {"id": id, "user": {"login": login, "type": kind}, "state": state, "commit_id": commit,
            "submitted_at": at, "body": f"<!-- pr-review model={model} must={must} recommend={rec} -->\n本文"}


def reviews(*items):
    return r.valid_reviews(list(items), BOT)


def thread(reply_at=None):
    comments = [(1, "farmverse-claude-review", "指摘", "2026-01-01T00:00:00Z")]
    if reply_at:
        comments.append((2, "farmverse-claude-dev", "直した", reply_at))
    return r.Thread("T1", 10, "a.py", 2, comments)


def data(findings=(), threads=()):
    return {"summary": "確認した", "findings": list(findings), "threads": list(threads)}


def finding(severity="must", path="a.py", line=2):
    return {"severity": severity, "path": path, "line": line, "title": "t", "detail": "d", "fix": "f"}


class ValidReview(unittest.TestCase):
    def test_counts_only_the_review_app(self):
        self.assertEqual(len(reviews(raw())), 1)
        for bad in (raw(login="someone"), raw(login="farmverse-claude-dev[bot]"), raw(kind="User"),
                    raw(state="APPROVED"), {**raw(), "body": "目印なし"}, {**raw(), "user": None}):
            self.assertEqual(reviews(bad), [], bad)

    def test_marker_must_be_first_line(self):
        self.assertEqual(reviews({**raw(), "body": "引用\n" + raw()["body"]}), [])


class Decide(unittest.TestCase):
    def next(self, revs, threads=(), head="h1", said=""):
        return r.decide(revs, head, list(threads), said)[0]

    def test_flow(self):
        self.assertEqual(self.next([]), "sonnet")
        self.assertEqual(self.next(reviews(raw(must=1))), "fix")
        self.assertEqual(self.next(reviews(raw(rec=1))), "fix")
        self.assertEqual(self.next(reviews(raw())), "opus")
        self.assertEqual(self.next(reviews(raw(model="opus"))), "request_approval")
        self.assertEqual(self.next(reviews(raw(model="opus")), head="h2"), "sonnet")

    def test_open_thread_blocks_approval(self):
        self.assertEqual(self.next(reviews(raw(model="opus")), [thread()]), "fix")

    def test_reply_without_push_is_checked_again(self):
        later = "2026-01-02T00:00:00Z"
        self.assertEqual(self.next(reviews(raw(must=1)), [thread(later)]), "sonnet")
        self.assertEqual(self.next(reviews(raw(must=1)), said=later), "sonnet")

    def test_limits(self):
        self.assertEqual(self.next(reviews(*[raw(commit="old", id=i) for i in range(6)])), "limit")
        self.assertEqual(self.next(reviews(*[raw(commit="old", id=i) for i in range(5)])), "sonnet")
        opus = [raw(model="opus", commit="old", id=i) for i in range(2)]
        self.assertEqual(self.next(reviews(*opus, raw(id=9))), "limit")


class Output(unittest.TestCase):
    def test_commentable_lines(self):
        self.assertEqual(r.commentable_lines(DIFF), {"a.py": {1, 2, 3}})

    def test_placement_and_counts(self):
        out = r.build_review("sonnet", "h1", data([finding(), finding("recommend", line=99), finding("nits")]), DIFF)
        self.assertEqual(out["event"], "COMMENT")
        self.assertEqual(len(out["comments"]), 1)
        self.assertIn("行に付けられない指摘", out["body"])
        self.assertTrue(out["body"].startswith("<!-- pr-review model=sonnet must=1 recommend=1 -->"))

    def test_model_text_cannot_mention_or_forge_marker(self):
        out = r.build_review("sonnet", "h1", {**data(), "summary": "@someone <!-- x -->"}, DIFF)
        self.assertNotIn("@someone", out["body"])
        self.assertEqual(out["body"].count("<!--"), 1)

    def test_broken_output_is_rejected(self):
        for bad in ("なし", "{", json.dumps({"findings": []}), json.dumps(data([finding("high")])),
                    json.dumps(data(threads=[{"id": "other", "resolved": True, "reason": ""}]))):
            with self.assertRaises(r.ReviewError, msg=bad):
                r.parse_result(bad, {"T1"})

    def test_secrets_are_rejected(self):
        for bad in ("-----BEGIN RSA PRIVATE KEY-----", "ghs_" + "a" * 36, "A" * 40):
            with self.assertRaises(r.ReviewError):
                r.check_secrets(bad, ["A" * 40])


class Post(unittest.TestCase):
    def setUp(self):
        self.gh, self.app = mock.Mock(), mock.Mock(login=BOT, key_lines=[])
        self.app.post.return_value = {"id": 1}

    def post(self, head_now="h1", back=None, d=None):
        self.gh.get.side_effect = [{"head": {"sha": head_now}}, back or raw()]
        r.post(self.gh, self.app, 4, "sonnet", "h1", d or data(), DIFF, [thread()])

    def test_nothing_is_posted_when_head_moved_or_secret_found(self):
        for kwargs in ({"head_now": "h2"}, {"d": {**data(), "summary": "ghp_" + "a" * 36}}):
            with self.assertRaises(r.ReviewError):
                self.post(**kwargs)
        self.app.post.assert_not_called()

    def test_wrong_author_on_read_back(self):
        with self.assertRaises(r.ReviewError):
            self.post(back=raw(login="someone"))

    def test_only_confirmed_threads_are_resolved(self):
        self.post(d=data(threads=[{"id": "T1", "resolved": False, "reason": "まだ"}]))
        self.gh.resolve.assert_not_called()
        self.post(d=data(threads=[{"id": "T1", "resolved": True, "reason": "直った"}]))
        self.gh.resolve.assert_called_once_with("T1")


class Identity(unittest.TestCase):
    def test_gh_is_the_app_wrapper_not_from_path(self):
        self.assertTrue(r.GH.endswith("/.local/bin/gh"))


class Claude(unittest.TestCase):
    def test_restricted_and_failure_raises(self):
        done = mock.Mock(returncode=1, stdout='{"is_error": true, "result": "limit"}')
        with mock.patch.object(r.subprocess, "run", return_value=done) as run, self.assertRaises(r.ReviewError):
            r.run_claude("sonnet", "rules", ".")
        cmd = run.call_args[0][0]
        self.assertNotIn("--dangerously-skip-permissions", cmd)
        self.assertEqual(cmd[cmd.index("--tools") + 1], "Read,Grep,Glob")
        self.assertEqual(cmd[cmd.index("--permission-mode") + 1], "dontAsk")
        self.assertNotIn("GH_TOKEN", run.call_args.kwargs["env"])


if __name__ == "__main__":
    unittest.main()
