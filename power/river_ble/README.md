# river_ble — River 3 Plus の値を ESP32-C6 から BLE で読み、設定値を変更する

**Rust 版を主にする** (移行中。[issue #19](https://github.com/junkei-okinawa/home-power/issues/19))。今、River を読み書きできるのは [python/](python/) の MicroPython 版だけ。
Rust で実現できないと分かった場合は、Python を主にした構成に作り直す。実現できる場合、Python のコードはテストにだけ使う。

| 場所 | 中身 |
|---|---|
| `src/`、`examples/`、`tests/` | Rust (今は認証で使う ECDH だけ) |
| `python/device/` | C6 で動かす MicroPython のコード |
| `python/host/` | PC で使う準備と検証のスクリプト |
| `python/tests/`、`python/verify/` | テストと、Rust との突き合わせ |

ポタ電 A と ThinkPad の依存を分けるための検証コード ([issue #13](https://github.com/junkei-okinawa/home-power/issues/13))。
**自動では何も動かない。** 人が C6 で実行したときだけ動く。プロトコルは非公式
([rabits/ha-ef-ble](https://github.com/rabits/ha-ef-ble) を参考、[THIRD_PARTY.md](THIRD_PARTY.md))。
River のファームウェア更新で使えなくなる可能性がある。

## できること

| 実行 | 内容 |
|---|---|
| `river.read("B")` | 残量、入出力、リザーブなどを 20 秒読む |
| `river.set_reserve("B", 30)` | バックアップリザーブの設定値を 1 回変更して、読み直す |

## 設定値を変更する前の条件

`river.set_reserve` は、次の条件を**すべて**満たすときだけ、バックアップリザーブの設定値を変更する。1 つでも満たさなければ、変更しない。

| 順 | 条件 | 例 (変更しない場合) |
|---|---|---|
| 1 | 対象が、設定ファイルで変更を許した 1 台 (B) | `set_reserve("A", 30)` |
| 2 | 指定値が整数 | `25.5` を指定した |
| 3 | 今の値をすべて読めた | 残量が届かない |
| 4 | バックアップリザーブが有効 | 無効になっている (変更すると有効になってしまう) |
| 5 | 残量が 20% 以上 | 残量 19% で `10` を指定した |
| 6 | 指定値が下限以上。下限は「5%」と「放電下限」の大きい方 | 放電下限 0% で `4`。放電下限 20% で `19` |
| 7 | 指定値が充電上限以下 | 充電上限 80% で `81` |
| 8 | 指定値が残量より高いときは、`allow_charge=True` がある | 残量 40% で `45` |

変更する例 (残量 40%、放電下限 0%、充電上限 100% の場合):

| 指定 | 結果 |
|---|---|
| `set_reserve("B", 25)` | 25% に変更する |
| `set_reserve("B", 45, allow_charge=True)` | 45% に変更する。**AC 充電が始まる** |

```mermaid
flowchart TB
    T{"変更を許した 1 台か"} -->|いいえ| X["設定値を変更しない"]
    T -->|はい| R["今の値を読む"]
    R --> L{"表の 2〜8 の条件をすべて満たすか"}
    L -->|いいえ| X
    L -->|はい| W["設定値を 1 回変更して、読み直す"]
    W -->|一致しない・切断| S["失敗。やり直さない。アプリで確かめる"]
```

- **残量より上の値は AC 充電を始める。** `allow_charge=True` は、AC がマニュアルどおり接地ありのコンセントに直接つながっている台だけで使う
  ([SAFETY.md §3](../../docs/SAFETY.md))。つなぎ方はプログラムからは分からない
- **`allow_charge` が防ぐのは、設定値を変更した直後の充電だけ。** 残量以下の値でも、あとで残量がリザーブを下回ると AC 充電が始まる可能性がある (未確認)。
  AC をつなぐ台は、値に関係なく接地ありのコンセントに直接つなぐ
- **今と同じ値を指定すると、結果は `unverified`** (読み直しは一致するが、機器が受け付けたかは分からない)
- 熱い・焦げくさいなどの異常は [SAFETY.md §2](../../docs/SAFETY.md) に従う。このコードは温度を読まない
- B はプラグ 1 を通らない。**プラグ 1 を抜いても B の AC は切れないので、B の AC プラグを壁のコンセントから抜く** (SAFETY.md §2 の手順 1)
- 失敗したとき、値は EcoFlow アプリで直す

## 準備

以下 (準備、実行) のコマンドは `power/river_ble/python/` で実行する。

```bash
cd power/river_ble/python
uv run --script host/fetch_ha_ef_ble.py   # ha-ef-ble と device/keydata.bin
uv run --script host/ef_login.py          # User ID だけを保存する
```

User ID とシリアル番号のファイルは、C6 に写したあと PC から消す (残す場合は `chmod 600`)。

`river_config.json` を作る (git 管理外。シリアル番号は 16 文字で、本体かアプリで確かめる)。
`writable` は、設定値の変更を許す 1 台。A は読むだけにする。

```json
{"serial": {"A": "<A のシリアル番号>", "B": "<B のシリアル番号>"}, "writable": "B"}
```

MicroPython v1.29.0 (ESP32_GENERIC_C6) の C6 に、次を置く。

```bash
PORT=/dev/cu.usbmodem101
uvx mpremote connect $PORT mip install aioble
uvx mpremote connect $PORT cp device/keydata.bin :keydata.bin \
    + cp ecoflow_user_id :ecoflow_user_id + cp river_config.json :river_config.json
```

## 実行

`device/` のコードは C6 に保存せずに、PC から読み込ませる。

```bash
run=$(mktemp -d) && cp device/*.py "$run"
uvx mpremote connect $PORT soft-reset mount "$run" exec 'import river; river.read("B")'
uvx mpremote connect $PORT soft-reset mount "$run" exec 'import river; river.set_reserve("B", 30)'
```

- **`device/` を直接 mount しない。** C6 は、mount したフォルダーにファイルを作れる。aioble が BLE の鍵 (`ble_secrets.json`) をそこに作る
  (2027-01-01 に、この鍵を公開リポジトリに push した)
- **`soft-reset` を省かない。** 省くと、前に実行した古いモジュールが C6 に残って使われることがある (2027-01-01 に実機で起きた)

## 失敗したときの戻し方

**結果が `failed` でも、値は変わっていることがある。** 「変わっていない」と考えない。

1. `river.read("B")` で、接続し直して今の値を読む (アプリでも確かめられる)
2. 元の値と違うときは、`river.set_reserve("B", 元の値)` を実行する
3. 残量が元の値より低いときは、`refused` になる。AC が接地ありの壁コンセントに直接つながっていることを確かめて、`allow_charge=True` を付ける。AC 充電が始まる
4. 1 をもう一度行い、元の値に戻ったことを確かめる

2027-01-01 に B で確かめた (30 → 29% を送った直後に C6 側から接続を切った)。

| 順 | 起きたこと |
|---|---|
| 1 | 結果は `failed`。表示は `backup_soc=30` だったが、接続し直して読むと 29% に変わっていた (表示は、切る前に届いていた古い値とみられる。未確認) |
| 2 | 30% の指定は、残量が 29% に下がっていたので `refused` |
| 3 | `allow_charge=True` で 30% に戻し、読み直しが一致した |
| 4 | 約 40 秒後に充電が始まり (約 360〜410 W、30 秒ほど)、残量 31% で止まった |

## テスト

`power/river_ble/` を変える PR と `main` では、GitHub Actions ([river-ble.yml](../../.github/workflows/river-ble.yml)) が unittest と Rust のテストを実行する。

```bash
cd power/river_ble/python
uv run python -m unittest discover -s tests       # テスト用の仮想機器と、固定の値の確認
uv run --script host/verify_efproto.py            # ha-ef-ble と突き合わせる
uv run --script host/verify_ecdh.py
cd ..
cargo test --locked                               # Rust
```

### Rust の ECDH の突き合わせ

本番で使う `tc_fp_custom` が、`python/device/ecdh160.py` と同じ答えを返すことを確かめる。値はすべて検証用で、実機の鍵は使わない。

| いつ | すること |
|---|---|
| 普段 | 上の unittest と `cargo test --locked` |
| `ecdh160.py` を変えた | `python/` で `uv run python verify/gen_vectors.py` を実行して固定の値を作り直し、`cargo test --locked` |
| `tc_fp_custom` の版を上げる | `python/` で `uv run python verify/cross_check.py` (3,000 件) も実行する |

- `tc_fp_custom` は作者が 1 人で、第三者の監査がない。版は `=0.1.0` で固定する
- 定数時間 (処理時間から秘密が漏れにくいこと) は、こちらでは確かめていない

## 実機で分かったこと (2027-01-01、[issue #13](https://github.com/junkei-okinawa/home-power/issues/13))

下の一覧と表は、移す前の作業用スクリプトで確かめた。`python/` のコードで確かめた範囲は次のとおり。

| `python/` のコード | 内容 |
|---|---|
| 実機で確かめた | 読み取り。値を変える設定変更。今と同じ値の指定 (結果は `unverified`)。A への変更の拒否。`allow_charge=True` の充電。読み直しの不一致と、送った直後の切断が「失敗」で終わること (下の「失敗したときの戻し方」) |
| 実機では未確認 | 電波が切れた場合そのもの (C6 側から接続を切る操作で代わりに確かめた)。機器が変更を拒んだ場合 |

- 残量は、ThinkPad が USB で読んだ値と一致した (A)
- 設定値の変更は、約 3 秒で読み直せた。変更の応答 (ConfigWriteAck) は受け取っていない
- リザーブを残量より高くすると AC 充電が始まり、その値で止まった (B、AC は接地ありの壁コンセントに直接)

| リザーブを 35% に変更してから | 残量 | AC 入力 |
|---|---|---|
| 約 6 秒 | 30% | 充電開始 |
| 約 30〜140 秒 | 30 → 34% | 約 360〜370 W |
| 約 146 秒 | 35% | 0 W (停止) |
- 出力の読み値は、約 45W の負荷ではほぼ合った。数 W では 0 になることがある。**0W を「給電していない」と判断しない**

## わかっている注意点

- BLE は同時に 1 接続だけ。接続中はスマホアプリが BLE で使えない (Wi-Fi 経由なら使える)
- aioble の通知キューは既定で 1 件。購読後に大きくしないとフレームを取りこぼす
- C6 では `exchange_mtu` が `OSError(120)` になる (原因は未調査。通信はできた)
- AC 充電の始まり方で、確かめたことと未確認のこと
  - 確かめた: **リザーブを上げて**残量より高くすると、充電が始まる (上の表)
  - 未確認: リザーブを変えずに、**放電で残量がリザーブより下がった**ときに充電が始まるか
