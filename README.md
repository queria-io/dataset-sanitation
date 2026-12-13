# 理容所・美容所・クリーニング所・旅館業の施設の一覧

都道府県・市が公開する理容所・美容所・クリーニング所・旅館業の施設の一覧を、SQL で検索できる 1 つのテーブルにそろえたデータセットです。施設名・所在地・電話番号・確認年月日を収録し、毎月取り直します。

## 出典と利用条件

| 配布元 | 範囲 | 種類 | ライセンス |
| --- | --- | --- | --- |
| [長野県 食品・生活衛生課オープンデータ](https://www.pref.nagano.lg.jp/shokusei/kenko/shokuhin/seikatsu/opendata.html) | 長野県（長野市・松本市を除く） | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [岐阜県オープンデータカタログ](https://gifu-opendata.pref.gifu.lg.jp/) | 岐阜県・岐阜市 | 理容所・美容所 | CC BY |
| [横浜市 環境衛生関係施設のデータ](https://www.city.yokohama.lg.jp/kurashi/sumai-kurashi/seikatsu/kaiteki/kankyodata.html) | 横浜市 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [BODIK オープンデータカタログ](https://data.bodik.jp/) 大阪府 | 大阪府（保健所を置く市を除く） | 理容所・美容所 | CC BY 4.0 |
| [BODIK](https://data.bodik.jp/) 三重県 | 三重県（四日市市を除く） | 理容所・美容所 | CC BY 4.0 |
| [BODIK](https://data.bodik.jp/) 大分県 | 大分県（大分市を除く） | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [BODIK](https://data.bodik.jp/) 静岡市・福岡市・大津市 | 各市 | 理容所・美容所・クリーニング所 | CC BY |
| [BODIK](https://data.bodik.jp/) 寝屋川市・四日市市・船橋市・目黒区・大分市・長崎市・鹿角市 | 各市区 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [BODIK](https://data.bodik.jp/) 豊田市・横須賀市・豊中市 | 各市 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [BODIK 北九州市](https://data.bodik.jp/organization/401005) | 北九州市 | 理容所・美容所 | CC BY |
| [BODIK 前橋市](https://data.bodik.jp/dataset/102016_eiseikensa02) | 前橋市（事業者の希望で非掲載の施設を除く） | 理容所・美容所・クリーニング所 | CC BY 2.1 日本 |
| [静岡県オープンデータカタログ](https://opendata.pref.shizuoka.jp/) 浜松市 | 浜松市 | 理容所・美容所・クリーニング所 | CC BY |
| [名古屋市 美容所一覧](https://www.city.nagoya.jp/kenkofukushi/eisei/1014926/1015506/1015507.html) | 名古屋市 | 美容所 | CC BY 4.0 |
| [熊本市オープンデータ](https://www.city.kumamoto.jp/dynamic/opendata/pub/default.aspx?c_id=38) | 熊本市 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [大阪市 旅館業施設一覧](https://www.city.osaka.lg.jp/kenko/page/0000382418.html) | 大阪市 | 旅館（旅館・ホテル営業・簡易宿所営業・下宿営業） | CC BY 4.0 |

- 使うときは、行の `publisher` と `source_url` を出典として表示し、加工したことを明記してください
- 開設者・営業者の氏名・住所は収録しません。横須賀市の収録項目はカタログの公開説明に合わせ、営業所電話番号は収録対象から外しています
- BODIK の一覧は、自治体ごとのパッケージから新規・廃止などの差分を除いた最新の全件一覧を読みます
- 熊本市は業種ごとに年度末時点の全件一覧を収録します。施設の新規開設や廃止は次の全件一覧に反映されます

## テーブル

| テーブル | 内容 |
| --- | --- |
| `registry.facilities` | 1 行が配布元の一覧の 1 行。所在地から求めた緯度経度と市区町村コード付き |
| `registry.source_files` | 取得したファイルの一覧 |

## 使い方

市町村ごとの美容所の数:

```sql
SELECT regexp_extract(address, '^(.+?[都道府県])(.+?[市区町村])', 2) AS city, count(*) AS salons
FROM sanitation.registry.facilities
WHERE facility_type = '美容所'
GROUP BY city
ORDER BY salons DESC;
```

## 収録範囲の注意

- 配布元ごとに、取得した時点で最新の全件一覧を読みます。一覧の更新は配布元によって毎月から年 1 回までまちまちです（`as_of_date`）
- 一覧に載るのは届出をして使用の確認を受けた施設（旅館業は営業の許可を受けた施設）です。廃止の届出が出ていない閉店した施設が残ることがあります
- 緯度経度と市区町村コード（`latitude`・`longitude`・`city_code`）は、所在地から [Queria の geocoder](https://geocoder.queria.io) で求めたものです。`geocoding_level` が `city` の行は市区町村の代表点です
