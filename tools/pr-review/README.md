# pr-review

PR を、実装とは別のセッションの Claude にレビューさせる ([issue #5](https://github.com/junkei-okinawa/home-power/issues/5))。
Claude は読むだけで、GitHub への書き込みはスクリプトが行う。コード・ブランチは変えない。Approve とマージはしない。

## 使い方 (実装側のセッションが実行する)

```bash
uv run --script tools/pr-review/review.py <PR番号>            # 次の段階を実行する
uv run --script tools/pr-review/review.py <PR番号> --status   # 次にすることを見るだけ
```

PR を作ったあと、push したあと、返信したあとに実行する。junkei の指示は要らない。

```mermaid
flowchart TB
    SO["Sonnet レビュー"] -->|"must / recommend あり"| FIX["実装側: 直して push、または理由を返信"]
    FIX --> SO
    SO -->|"nits だけ / 0 件"| OP["Opus 全体チェック"]
    OP -->|"must / recommend あり"| FIX
    OP -->|"nits だけ / 0 件"| REQ["junkei に承認を依頼するコメント"]
```

| 終了コード | 意味 | すること |
|---|---|---|
| 0 | 承認を依頼した。承認が不要な PR は、依頼せずに終わる (`--status` では次の段階を表示した) | junkei の承認を待つ |
| 1 | 失敗。何も投稿していないか、投稿の途中で止まった | 表示された理由と PR を確かめる |
| 2 | 指摘がある | 直して push するか、直さない理由をスレッドに返信して、もう一度実行する |
| 3 | 上限 (Sonnet 6 回、Opus 2 回) | junkei に相談する |

- 承認者 (junkei) が行に付けたコメント (ほかの人のスレッドへの返信を含む) には、直して push するか返信する。コメントより前の日時のコミットを push しても、対応に数えない。どちらもないと終了コード 2。承認者のスレッドは道具が返信も解決もしない
- 承認者がコメントしたら、Sonnet からレビューし直し、上限は数え直す
- スレッドは自分で解決しない。次のレビューが確かめて解決する。行に付けられない指摘を直さないときは、PR にコメントする
- nits だけのためには push しない
- 返信や解決が途中で失敗したら、もう一度実行する (同じモデルでレビューし直す。上限の回数に数える)
- 有効なレビューは、投稿者がレビュー用 App のものだけ
- GitHub の読み取りとスレッドの解決には、App の名義で動く `~/.local/bin/gh` を使う (なければ失敗する)
- `main` にある版だけが動く。`main` と違う版の扱いは、次の「道具を変えるとき」

## 道具を変えるとき

道具を直している間は、`main` と違う版を `--allow-unmerged` で動かす。

- ブランチ名を `tool/` で始め、`tools/pr-review/` を変える PR にする。この 2 つがそろわない PR には、`--allow-unmerged` で投稿できない (終了コード 1)
- `--status` と `--dry-run sonnet` は投稿しないので、どのブランチでも使える
- `--allow-unmerged` で投稿したレビューには、本文に「main との一致を確かめずに実行」と表示される
- 道具を直さない PR では、`--allow-unmerged` を使わず、`main` の版で実行する

これはうっかりを防ぐもので、強制ではない。条件を確かめるコードも、ブランチの版が実行される。

## ほかのリポジトリにコピーするとき

| ファイル | 中身 | コピー後 |
|---|---|---|
| `review.py` | 共通の部分: `claude` の権限、検査、投稿、判定 | 直さない |
| `custom.py` | リポジトリごとのルール: 読む文書、基準、モデルと上限、名義、承認の要否、道具を直すブランチ名とディレクトリ | 直す |

- コピー元のコミットを説明書に書く
- `review.py` の不具合を直したら、コピー元・コピー先にも当てはまるかを PR に書く

## 限界

- 実装側も同じ `fvdev` ユーザーなので、レビュー用の鍵を読める。「実装側にはレビューを作れない」という保証はない
- `/code-review` スキルは使わない (読み取りだけにするため)

## 最初の設定 (junkei)

1. GitHub の Settings → Developer settings → GitHub Apps → New GitHub App
   - 名前: `farmverse-claude-review` (使われていたら別の名前でよい)。Homepage URL: このリポジトリ
   - Webhook の Active を外す
   - Repository permissions: **Pull requests: Read and write**、**Contents: Read-only** (Metadata は自動)。ほかは付けない
   - Where can this GitHub App be installed: Only on this account
2. 作成後、App ID を控え、Private keys → Generate a private key で `.pem` を保存する
3. Install App で、`home-power` だけを選んで入れる
4. 鍵を `fvdev` の `~/.config/farmverse/pr-review.pem` に置き、次を作る。どちらも権限は 0600

   ```
   # ~/.config/farmverse/pr-review.env
   APP_ID=<App ID>
   PRIVATE_KEY=~/.config/farmverse/pr-review.pem
   ```

   鍵はチャット・issue・PR に貼らない。置いたら、ダウンロードした元のファイルは消す

## テスト

```bash
cd tools/pr-review && uv run --python '>=3.11' python -m unittest
```

テスト用の仮想の `gh`・`claude`・App を使う。実物で確かめたことは PR に書く。
