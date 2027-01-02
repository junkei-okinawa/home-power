# plug-guard (仮の見張り)

`power/manager` ができるまで、ThinkPad の user サービスとして River A の残量を見て
プラグ 1 (Tapo P110M) を入り切りする。

| 条件 | 動作 |
|---|---|
| A の残量 <= 25% | プラグ 1 オン |
| A の残量 >= 40% | プラグ 1 オフ (40% は EcoFlow アプリのバックアップリザーブ) |
| A の残量が 2 分以上読めない | プラグ 1 オン |

A はアプリの放電下限 (5%。2027-01-02 時点) で出力を止め、ThinkPad への給電が切れる。

## プラグの探し方

ルーターが IP を固定できないので MAC アドレスで探す (前回の IP、ARP 表、サブネット全体の順)。
5 分ごとに応答を確かめるので、IP の変化は残量が減る前に分かる。

## 危険なとき

手順は [SAFETY.md §2](../../docs/SAFETY.md) に従う。

- **煙・炎・破裂音・膨らみが進んでいる:** 触らない、近づかない。家の人に知らせて逃げ、119 番。**プラグを抜きに行かない**
- **熱い・焦げくさいが、煙や炎はなく、安全に近づける:** プラグ 1 をコンセントから抜く。熱い・焦げているなら触らず、分電盤のブレーカーを切る。そのあとは §2 の手順を続ける

プラグ 1 を本体のボタンやアプリで切るだけでは止まらない
(残量が 25% 以下、または読めないときに、見張りがオンに戻すことがある)。

ポタ電 A の AC 充電は、メーカーの想定の範囲を外れたままで、未解決 ([#1](https://github.com/junkei-okinawa/home-power/issues/1))。

## 通知 (Slack)

応答なし、操作の失敗、残量 20% 以下、残量が読めない、ThinkPad のバッテリー駆動を通知する。
送れないときは残して送り直す。送るのは新しい 20 件で、省いた件数を本文に書く (省いた分は journal に残る)。
送れない理由は、curl の終了コードで journal に残る。

## 残っている弱点

- A の残量が読めない間にプラグ 1 がオフになると (プラグの再起動、手動のオフ)、入れ直さないことがある。
  A が充電されず、ThinkPad が止まることがある ([#1](https://github.com/junkei-okinawa/home-power/issues/1) の後で扱う)
- 見張りがオフにしたあとにプラグ 1 がオンになると (手動の操作、プラグの再起動)、40% 以上でもオフに戻さず、通知もしない。
  残量が 25% 以下まで下がるか、見張りを再起動するまで直らないので、AC 充電が続くことがある ([#1](https://github.com/junkei-okinawa/home-power/issues/1))
- 見張りや ThinkPad が止まると、見張り自身は通知できない
- 通信が数時間止まると、月次集計は追記されないまま再試行が終わる。失敗の通知も送れず、送り直さない。
  回線が戻ったら手で実行し直す (下の「月次の見直し」)
- 月次集計が使う残量の記録の仕組みは、まだこのリポジトリにない ([#12](https://github.com/junkei-okinawa/home-power/issues/12))

## 設置

ThinkPad への反映は本番の変更になる。junkei の承認を得て、戻し方を用意してから行う
(今のファイルを `.bak` に残し、戻すときは `.bak` を戻して再起動する)。

前提: NUT が `river3` として A を読めること、`uv` が `/usr/local/bin/uv` にあること。
コマンドは、このディレクトリ (`power/guard`) で実行する。

```bash
uv tool install python-kasa==0.13.0
mkdir -p ~/bin ~/.config/systemd/user ~/.config/farmverse
# 先に次の 2 つを作る (権限 0600)
#   ~/.config/farmverse/tapo.env   : TAPO_EMAIL, TAPO_PASSWORD
#   ~/.config/farmverse/notify.env : SLACK_WEBHOOK_URL
install -m 755 farmverse-plug-guard ~/bin/
install -m 644 farmverse-plug-guard.service ~/.config/systemd/user/
sudo loginctl enable-linger "$USER"   # ログインしていなくても user サービスを動かす
systemctl --user daemon-reload
systemctl --user enable --now farmverse-plug-guard
```

`enable --now` で見張りが動き出し、A の残量によってはプラグ 1 を操作する (25% 以下でオン、40% 以上でオフ)。

入れ直すとき (すでに動いているとき) は、最後に `systemctl --user restart farmverse-plug-guard` も実行する。

## 月次の見直し

毎月 1 日 8:05 に `monthly_report.py` が前月の記録を集計し、Google カレンダー「FarmVerse」の
「FarmVerse 電源の月次見直し」(毎月 2 日以降の最初の土曜) の説明欄へ追記する。
残量が読めた行が 1 つもない月は追記せず、失敗にする。

失敗すると Slack に通知し、1 時間後にやり直す。起動は 1 日 5 回まで (手で起動した回数も数える)。
上限に達したあとに、手で実行し直す (ThinkPad で)。

```bash
systemctl --user reset-failed farmverse-monthly-report
systemctl --user start farmverse-monthly-report                          # 前の月を集計する
uv run ~/bin/farmverse-monthly-report.py --month <集計する月 YYYY-MM>    # 月をまたいだとき
```

初回だけ ThinkPad で次を実行する (sudo が要るのは gcloud の導入だけ)。表示されるサービスアカウントへの共有の権限は
「すべての予定の詳細の変更や表示ができます」にする。

```bash
sudo snap install google-cloud-cli --classic
gcloud auth login --no-launch-browser
bash calendar-setup.sh <カレンダー ID>
```

表示されたアドレスにカレンダーを共有してから、続けて実行する。

```bash
uv run calendar_check.py
gcloud auth revoke
```

タイマーの設置 (`enable-linger` は上の設置で実行する):

```bash
install -m 644 monthly_report.py ~/bin/farmverse-monthly-report.py
install -m 644 farmverse-monthly-report.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now farmverse-monthly-report.timer
```

## テスト

リポジトリの一番上で実行する (見張りと月次集計の両方。機器とカレンダーはテスト用の仮想のもの)。

```bash
uv run --python '>=3.11' --with pytest pytest power/guard/tests
```
