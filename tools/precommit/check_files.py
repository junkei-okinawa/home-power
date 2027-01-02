# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""コミットに追加・変更するファイルが、許可した種類かを確かめる (pre-commit から呼ぶ)。

禁止する名前を並べると、知らない名前のファイルが通るので、許可したものだけを通す。
背景: 2027-01-01 に、ライブラリが作った鍵ファイルを公開リポジトリに push した (issue #14)。
"""
import pathlib
import sys

# 増やすときは、公開してよい中身かを PR で確かめる。
# 言語を足すとき (Rust の .rs、Cargo.lock など) は、実行やビルドで作られる鍵や設定ファイルが
# リポジトリに入らないこと (置き場所はリポジトリの外、ビルドの出力は .gitignore) も確かめる
ALLOWED_SUFFIXES = {".py", ".md", ".toml", ".yml", ".yaml", ".sh", ".service", ".timer"}
ALLOWED_NAMES = {".gitignore", "CODEOWNERS", "LICENSE-APACHE", "farmverse-plug-guard"}


def refused(paths):
    result = []
    for path in paths:
        p = pathlib.PurePosixPath(path)
        if p.name not in ALLOWED_NAMES and p.suffix not in ALLOWED_SUFFIXES:
            result.append(path)
    return result


def main(argv):
    bad = refused(argv)
    if not bad:
        return 0
    print("コミットを止めた。許可していない種類のファイルがある:")
    for path in bad:
        print("  " + path)
    print("秘密の値が入っていないか確かめる。不要なら `git restore --staged <ファイル>` で外す。")
    print("公開してよい種類なら、tools/precommit/check_files.py の一覧に足して PR で確認する。")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
