"""このリポジトリのルール。ほかのリポジトリにコピーしたら、直すのはこのファイルだけ。

review.py が、このディレクトリが main と同じことを確かめたあとで読み込む。
"""

import re
from pathlib import Path

# ─── レビューの基準 (main の版を読む) ─────────────────────────────────────
RULE_FILES = ["CLAUDE.md", "docs/SAFETY.md"]
CRITERIA = """- must: 不具合、安全・秘密情報の問題、データを失う変更、PR が直すと言うことが直っていない
- recommend: 保守しにくい、テストがない、動きが分かりにくい
- nits: それ以外の小さな点"""
SCOPES = {
    "sonnet": "観点: 差分の誤り、漏れ、既存の記述との食い違い。",
    "opus": "観点: 全体チェック。差分だけでなく PR 全体を見て、issue の受け入れ条件を 1 つずつ確かめ、"
    "関係する既存のファイルとの整合、安全への影響、説明と実物の一致を確かめてください。",
}

# ─── モデルと上限 (上限は、承認者がコメントしたら数え直す) ────────────────
MODELS = {"sonnet": "sonnet", "opus": "opus"}
LIMITS = {"sonnet": 6, "opus": 2}
TIMEOUT = 1800

# ─── 名義と認証 ──────────────────────────────────────────────────────────
# PATH で探さない。素の gh が選ばれると、App でない名義で書き込みうる
GH = str(Path.home() / ".local/bin/gh")
DEV_LOGIN = "farmverse-claude-dev[bot]"
CONFIG = Path.home() / ".config/farmverse/pr-review.env"


# ─── 道具を変えるとき ──────────────────────────────────────────────────────
# main と違う版で投稿できるのは、このブランチ名で、このディレクトリを変える PR だけ
TOOL_BRANCH = "tool/"
TOOL_DIR = "tools/pr-review/"


# ─── 承認 ────────────────────────────────────────────────────────────────
def approver(read_main):
    """承認者のログイン名。read_main(path) は main の版の中身を返す。"""
    return re.search(r"^\*\s+@([\w-]+)", read_main(".github/CODEOWNERS"), re.M)[1]


def approval_required(pr, files):
    """このリポジトリは、すべての PR に承認が必要。"""
    return True
