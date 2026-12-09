# ビルドと更新

データセットの概要は [README.md](README.md) にあります。ここにはこのリポジトリでデータセットをビルド・更新する手順を書きます。

## ビルド

```bash
uv sync
uv run python main.py           # 取得して手元で dbt build（profiles.yml の環境変数と QUERIA_API_KEY が要る）
scripts/build.sh                # 取得・ビルドして Queria に公開する
```

`.github/workflows/sync.yml` が毎月 20 日に作り直します。

## 配布元を足す

`pipelines/lists.py` の `SOURCES` に 1 行と、配布元の読み方（掲載ページから最新の全件一覧のリンクを読み、行を取り出す関数）を足します。

BODIK（https://data.bodik.jp/）に載っている自治体は、`bodik()` にパッケージ名と種類を渡すだけで足せます。列は見出しの名前で選ぶので（`pipelines/tables.py` の `HEADERS`）、知らない見出しのときはそこに足します。

- 足す前に、配布元のライセンスが再配布を認めていることを確かめ、`license_id` に書きます
- 開設者の氏名など個人の情報は取り込みません
- 新しく開設した施設だけの一覧（毎月の新規届出）は使いません。全件の一覧がある配布元だけを足します
- `tabledoc.yml` と `models/registry/mart/facilities.tabledoc.yml`・`README.md` の配布元の一覧も直します
