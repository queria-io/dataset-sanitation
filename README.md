# 理容所・美容所・クリーニング所・旅館業・公衆浴場・興行場の施設の一覧

都道府県・市区が公開する理容所・美容所・クリーニング所・旅館業・公衆浴場・興行場の施設の一覧を、SQL で検索できる 1 つのテーブルにそろえたデータセットです。施設名・所在地・電話番号・確認年月日を収録し、毎月取り直します。

旅館業・公衆浴場・興行場は、一覧を公開している自治体の分だけを収録します。収録する種類は、下の表に配布元ごとに書いています。各行の出典 URL と利用条件から配布元を確認できます。

## 出典と利用条件

| 配布元 | 範囲 | 種類 | ライセンス |
| --- | --- | --- | --- |
| [長野県 食品・生活衛生課オープンデータ](https://www.pref.nagano.lg.jp/shokusei/kenko/shokuhin/seikatsu/opendata.html) | 長野県（長野市・松本市を除く） | 理容所・美容所・クリーニング所・旅館 | CC BY 4.0 |
| [岐阜県オープンデータカタログ](https://gifu-opendata.pref.gifu.lg.jp/) | 岐阜県・岐阜市 | 理容所・美容所・旅館 | CC BY |
| [横浜市 環境衛生関係施設のデータ](https://www.city.yokohama.lg.jp/kurashi/sumai-kurashi/seikatsu/kaiteki/kankyodata.html) | 横浜市 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [BODIK オープンデータカタログ](https://data.bodik.jp/) 大阪府 | 大阪府（保健所を置く市を除く） | 理容所・美容所 | CC BY 4.0 |
| [BODIK](https://data.bodik.jp/) 三重県 | 三重県（四日市市を除く） | 理容所・美容所 | CC BY 4.0 |
| [BODIK](https://data.bodik.jp/) 大分県 | 大分県（大分市を除く） | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [BODIK](https://data.bodik.jp/) 静岡市・福岡市・大津市 | 各市 | 理容所・美容所・クリーニング所 | CC BY |
| [BODIK](https://data.bodik.jp/) 寝屋川市・四日市市・船橋市・目黒区・大分市・長崎市・鹿角市 | 各市区 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [BODIK](https://data.bodik.jp/) 豊田市・横須賀市・豊中市 | 各市 | 理容所・美容所・クリーニング所（豊田市・豊中市は旅館・公衆浴場・興行場も） | CC BY 4.0 |
| [BODIK 那覇市 理容所・美容所開設施設一覧](https://data.bodik.jp/dataset/472018_ribiyou) | 那覇市 | 理容所・美容所（各ファイルの表題に基準日がある一覧） | CC BY 4.0 |
| [BODIK 北九州市](https://data.bodik.jp/organization/401005) | 北九州市 | 理容所・美容所 | CC BY |
| [BODIK 前橋市](https://data.bodik.jp/dataset/102016_eiseikensa02) | 前橋市（事業者の希望で非掲載の施設を除く） | 理容所・美容所・クリーニング所・旅館・公衆浴場 | CC BY 2.1 日本 |
| [静岡県オープンデータカタログ](https://opendata.pref.shizuoka.jp/) 浜松市 | 浜松市 | 理容所・美容所・クリーニング所・[旅館](https://opendata.pref.shizuoka.jp/dataset/12513.html)・[公衆浴場](https://opendata.pref.shizuoka.jp/dataset/12512.html)・[興行場](https://opendata.pref.shizuoka.jp/dataset/12516.html) | CC BY |
| 静岡県オープンデータカタログの[理容所](https://opendata.pref.shizuoka.jp/dataset/11261.html)・[美容所](https://opendata.pref.shizuoka.jp/dataset/11262.html)・[クリーニング所](https://opendata.pref.shizuoka.jp/dataset/11263.html) | 静岡県（静岡市・浜松市を除く） | 理容所・美容所・クリーニング所 | CC BY |
| [名古屋市 美容所一覧](https://www.city.nagoya.jp/kenkofukushi/eisei/1014926/1015506/1015507.html) | 名古屋市 | 美容所 | CC BY 4.0 |
| [熊本市オープンデータ](https://www.city.kumamoto.jp/dynamic/opendata/pub/default.aspx?c_id=38) | 熊本市 | 理容所・美容所・クリーニング所・旅館 | CC BY 4.0 |
| [名古屋市 旅館業施設一覧](https://www.city.nagoya.jp/kenkofukushi/eisei/1014926/1015508/1015513.html) | 名古屋市 | 旅館 | CC BY 4.0 |
| [大阪市 旅館業施設一覧](https://www.city.osaka.lg.jp/kenko/page/0000382418.html) | 大阪市 | 旅館（旅館・ホテル営業・簡易宿所営業・下宿営業） | CC BY 4.0 |
| [BODIK 大阪府 旅館業法に基づく営業許可施設一覧](https://data.bodik.jp/dataset/270008_ryokan) | 大阪府（保健所を置く市を除く） | 旅館 | CC BY 4.0 |
| BODIK 寝屋川市・四日市市・船橋市・横須賀市 | 各市 | [旅館（寝屋川市）](https://data.bodik.jp/dataset/272159_ryokan)・[旅館（四日市市）](https://data.bodik.jp/dataset/242021_00114)・[旅館](https://data.bodik.jp/dataset/122041_20260401_seikatsueisei-eigyoushisetsu_ryokann)と[公衆浴場](https://data.bodik.jp/dataset/122041_20260401_seikatsueisei-eigyoushisetsu_kousyuuyokujyou)と[興行場（船橋市）](https://data.bodik.jp/dataset/122041_20260401_seikatsueisei-eigyoushisetsu_kougyoujyou)・[旅館（横須賀市）](https://data.bodik.jp/dataset/142018_00_19_environmental_sanitation_facilities) | CC BY 4.0 |
| BODIK 大津市 | 大津市 | [旅館](https://data.bodik.jp/dataset/252018_p_56091)・[興行場](https://data.bodik.jp/dataset/252018_p_6814_1468218575630) | CC BY |
| BODIK 目黒区 | 目黒区 | [旅館](https://data.bodik.jp/dataset/131105_ryokan)・[公衆浴場](https://data.bodik.jp/dataset/131105_publicbath)・[興行場](https://data.bodik.jp/dataset/131105_entertainment_place) | CC BY 4.0 |
| BODIK 静岡市 | 静岡市 | [旅館](https://data.bodik.jp/dataset/221007_ryokan-20160331)・[公衆浴場](https://data.bodik.jp/dataset/221007_kousyuyokujou-20160331) | CC BY |
| [BODIK 熊本県 旅館業の施設一覧](https://data.bodik.jp/dataset/430005_00338) | 熊本県（熊本市を除く） | 旅館 | CC BY 4.0 |
| [愛知県 環境衛生営業施設一覧表](https://www.pref.aichi.jp/soshiki/eisei/opendata-kankyo.html) | 愛知県（名古屋市・豊橋市・岡崎市・一宮市・豊田市を除く） | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | [CC BY 2.1 日本](https://www.pref.aichi.jp/opendata/) |
| [姫路市](https://city.himeji.gkan.jp/gkan/dataset) | 姫路市 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [東京都オープンデータカタログ](https://catalog.data.metro.tokyo.lg.jp/) 宿泊施設（旅館台帳） | 千代田区・文京区・江東区・大田区・渋谷区・豊島区・荒川区・板橋区・練馬区・葛飾区 | 旅館 | CC BY 4.0 |
| [北海道（釧路保健所）](https://www.kushiro.pref.hokkaido.lg.jp/hk/hgc/seikatuweb/kannkyouweb/261641.html) | 釧路保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [北海道（浦河保健所）](https://www.hidaka.pref.hokkaido.lg.jp/hk/hgc/sisetuitiran.html) | 浦河保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [北海道（八雲保健所）](https://www.oshima.pref.hokkaido.lg.jp/hk/ykh/eiseilist.html) | 八雲保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [北海道（千歳保健所）](https://www.ishikari.pref.hokkaido.lg.jp/hk/cth/sisetujyouhou.html) | 千歳保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | 出所明示 |
| [北海道（江差保健所）](https://www.hiyama.pref.hokkaido.lg.jp/hk/hgc/eisei/dog/eigyou.html) | 江差保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [北海道（倶知安保健所）](https://www.shiribeshi.pref.hokkaido.lg.jp/hk/hgc/sisetuitiran.html) | 倶知安保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [北海道（岩内保健所）](https://www.shiribeshi.pref.hokkaido.lg.jp/hk/ith/iwanaisisetu.html) | 岩内保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | 出所明示 |
| [北海道（深川保健所）](https://www.sorachi.pref.hokkaido.lg.jp/hk/fth/shisetsuichiran.html) | 深川保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [北海道（留萌保健所）](https://www.rumoi.pref.hokkaido.lg.jp/hk/hgc/seikatsueiseisisetsuichiran.html) | 留萌保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [北海道（稚内保健所）](https://www.souya.pref.hokkaido.lg.jp/hk/hgc/kankyou/shisetsu.html) | 稚内保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [北海道（静内保健所）](https://www.hidaka.pref.hokkaido.lg.jp/hk/sth/shisetsuichiran.html) | 静内保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [北海道（根室保健所）](https://www.nemuro.pref.hokkaido.lg.jp/hk/hgc/topmenu9.html) | 根室保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [北海道（中標津保健所）](https://www.nemuro.pref.hokkaido.lg.jp/hk/nth/kyokaichiran.html) | 中標津保健所管内 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [札幌市](https://ckan.pf-sapporo.jp/dataset/sapporo_environmental_hygiene_services) | 札幌市 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [盛岡市](https://www.city.morioka.iwate.jp/kenko_fukushi/hokenjo/shokuhineisei/seikatsueisei/1034998.html) | 盛岡市 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [秋田市](https://www.city.akita.lg.jp/kurashi/kenko/1005367/1012953/1027245.html) | 秋田市 | 理容所・美容所・[旅館](https://www.city.akita.lg.jp/kurashi/kenko/1005367/1012953/1020120.html) | CC BY 4.0 |
| [福島市](https://www.city.fukushima.fukushima.jp/soshiki/2/1005/1/1/5/1_1/index.html) | 福島市 | 理容所・美容所・クリーニング所・旅館・興行場 | CC BY 2.1 日本 |
| [いわき市](https://www.city.iwaki.lg.jp/www/contents/1780984436063/index.html) | いわき市 | 理容所・美容所 | CC BY 4.0 |
| [水戸市](https://www.city.mito.lg.jp/site/opendata-portal/117495.html) | 水戸市 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| 宇都宮市 | 宇都宮市 | [理容所](https://catalog.city.utsunomiya.tochigi.jp/dataset/riyoujoichiran)・[美容所](https://catalog.city.utsunomiya.tochigi.jp/dataset/ubiyouzyo)・旅館（[旅館・ホテル](https://catalog.city.utsunomiya.tochigi.jp/dataset/ryokanhoterushisetsuichiran)、[簡易宿所](https://catalog.city.utsunomiya.tochigi.jp/dataset/kanishukushoshisetsuichiran)）・[公衆浴場](https://catalog.city.utsunomiya.tochigi.jp/dataset/koushuuyokujoushisetsuichiran)・[興行場](https://catalog.city.utsunomiya.tochigi.jp/dataset/kougyoujoushisetsuichiran) | CC BY |
| [八王子市](https://www.city.hachioji.tokyo.jp/kurashi/hoken/007/018/003/p035140.html) | 八王子市 | 理容所・美容所・クリーニング所・旅館 | CC BY |
| [川崎市](https://www.city.kawasaki.jp/350/page/0000120745.html) | 川崎市 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [藤沢市](https://www.city.fujisawa.kanagawa.jp/seiei/kankyouopendate.html) | 藤沢市 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| 富山県 | 富山県（富山市を除く） | [理容所](https://ckan.tdcp.pref.toyama.jp/dataset/list-of-licensed-barber-shops)・[美容所](https://ckan.tdcp.pref.toyama.jp/dataset/list-of-licensed-beauty-salons)・[クリーニング所](https://ckan.tdcp.pref.toyama.jp/dataset/list-of-licensed-cleaning-facilities) | CC0 1.0 |
| 富山市 | 富山市 | [理容所](https://opdt.city.toyama.lg.jp/dataset/seikatsu-eisei02)・[美容所](https://opdt.city.toyama.lg.jp/dataset/seikatsu-eisei03)・[クリーニング所](https://opdt.city.toyama.lg.jp/dataset/seikatsu-eisei06)・[公衆浴場](https://opdt.city.toyama.lg.jp/dataset/seikatsu-eisei04)・[旅館](https://opdt.city.toyama.lg.jp/dataset/seikatsu-eisei05) | CC BY |
| [長野市](https://www.city.nagano.nagano.jp/n023500/contents/p004876.html) | 長野市 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [京都市](https://data.city.kyoto.lg.jp/dataset/00530/?page=1) | 京都市 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [吹田市](https://www.city.suita.osaka.jp/shisei/1018811/1017120/1017164/1017170.html) | 吹田市 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [兵庫県](https://web.pref.hyogo.lg.jp/kf14/kankyoueigyoushisetsu_list.html) | 兵庫県（神戸・姫路・尼崎・明石・西宮の各市を除く） | 理容所・美容所・クリーニング所・旅館 | CC BY 2.1 日本 |
| [神戸市](https://catalog.city.kobe.lg.jp/dataset/6359-7-2-0-3-1d5b2e5dd4d08682-13735f433d37638d) | 神戸市 | 理容所・美容所・クリーニング所・旅館 | CC BY |
| [奈良市](https://www.city.nara.lg.jp/soshiki/97/9688.html) | 奈良市 | 理容所・美容所・クリーニング所 | CC BY 2.1 日本 |
| 島根県 | 島根県（松江市を除く） | [理容所](https://shimane-opendata.jp/resources/77086)・[美容所](https://shimane-opendata.jp/resources/77087)・[クリーニング所](https://shimane-opendata.jp/resources/77088) | CC BY |
| 松江市 | 松江市 | [理容所](https://shimane-opendata.jp/resources/77175)・[美容所](https://shimane-opendata.jp/resources/77176)・[クリーニング所](https://shimane-opendata.jp/resources/77177)・[旅館](https://shimane-opendata.jp/datasets/900)・[公衆浴場](https://shimane-opendata.jp/datasets/901)・[興行場](https://shimane-opendata.jp/datasets/902) | [公共データ利用規約第1.0版](https://www.digital.go.jp/resources/open_data/public_data_license_v1.0) |
| [福山市](https://data.city.fukuyama.hiroshima.jp/dataset/licensed_env) | 福山市 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY |
| 愛媛県 | 愛媛県（松山市を除く） | [理容所](https://www.pref.ehime.jp/opendata-catalog/dataset/2308.html)・[美容所](https://www.pref.ehime.jp/opendata-catalog/dataset/2309.html)・[クリーニング所](https://www.pref.ehime.jp/opendata-catalog/dataset/2310.html)・[旅館](https://www.pref.ehime.jp/opendata-catalog/dataset/2312.html)・[公衆浴場](https://www.pref.ehime.jp/opendata-catalog/dataset/2313.html)・[興行場](https://www.pref.ehime.jp/opendata-catalog/dataset/2311.html) | CC BY 4.0 |
| 松山市 | 松山市 | [理容所](https://www.city.matsuyama.ehime.jp/shisei/opendata/metadata/riyoushozensisetu.html)・[美容所](https://www.city.matsuyama.ehime.jp/shisei/opendata/metadata/biyoushozensisetu.html)・[クリーニング所](https://www.city.matsuyama.ehime.jp/shisei/opendata/metadata/cleaningzensisetu.html)・[旅館](https://www.city.matsuyama.ehime.jp/shisei/opendata/metadata/ryokanzensisetu.html)・[公衆浴場](https://www.city.matsuyama.ehime.jp/shisei/opendata/metadata/kouyokuzensisetu.html)・[興行場](https://www.city.matsuyama.ehime.jp/shisei/opendata/metadata/kougyouzyou.html) | CC BY 4.0 |
| [高知市](https://www.city.kochi.kochi.jp/soshiki/36/opendata.html) | 高知市 | 理容所・美容所・旅館 | CC BY 4.0 |
| [千代田区](https://www.city.chiyoda.lg.jp/koho/kurashi/kankyoese/egyo/shisetsu.html) | 千代田区 | 理容所・美容所・クリーニング所 | CC BY 2.1 日本 |
| [文京区](https://catalog.data.metro.tokyo.lg.jp/organization/t131059) | 文京区 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [大田区](https://catalog.data.metro.tokyo.lg.jp/organization/t131113) | 大田区 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [渋谷区](https://catalog.data.metro.tokyo.lg.jp/organization/t131130) | 渋谷区 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [豊島区](https://catalog.data.metro.tokyo.lg.jp/organization/t131164) | 豊島区 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [荒川区](https://catalog.data.metro.tokyo.lg.jp/organization/t131181) | 荒川区 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| [葛飾区](https://catalog.data.metro.tokyo.lg.jp/organization/t131229) | 葛飾区 | 理容所・美容所・クリーニング所 | CC BY 4.0 |
| 港区 | 港区 | [理容所](https://opendata.city.minato.tokyo.jp/dataset/riyou)・[美容所](https://opendata.city.minato.tokyo.jp/dataset/biyou)・[クリーニング所](https://opendata.city.minato.tokyo.jp/dataset/cleaning) | [CC BY 4.0 互換](https://opendata.city.minato.tokyo.jp/about) |
| [台東区](https://www.city.taito.lg.jp/kenchiku/jutaku/eisei/shisetsuichiran.html) | 台東区 | 理容所・美容所・クリーニング所・旅館 | CC BY 4.0 |
| [品川区](https://www.city.shinagawa.tokyo.jp/kenko/eisei/1003133/1010002.html) | 品川区 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [世田谷区](https://www.city.setagaya.lg.jp/02245/3224.html) | 世田谷区 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 4.0 |
| [中野区](https://www2.wagmap.jp/nakanodatamap/OpenDataDetail?lid=5000793&mids=44) | 中野区 | 理容所・美容所・クリーニング所・旅館 | [CC BY 4.0](https://www.city.tokyo-nakano.lg.jp/kusei/toukei-cyousa/opendata/opendata.html) |
| [江戸川区](https://www.city.edogawa.tokyo.jp/e055/kenko/eisei/kankyo/open_data.html) | 江戸川区 | 理容所・美容所・クリーニング所・旅館・公衆浴場・興行場 | CC BY 2.1 日本 |

- 使うときは、行の `publisher` と `source_url` を出典として表示し、加工したことを明記してください
- 開設者・営業者の氏名・住所は収録しません。横須賀市の収録項目はカタログの公開説明に合わせ、営業所電話番号は収録対象から外しています
- 北海道は道立13保健所の管内を収録します。千歳・岩内保健所は掲載ページの出所明示条件を `Hokkaido-Attribution` としています
- 配布元によっては無店舗や移動施設を含みます。盛岡市のクリーニング所等は種別から無店舗を区別できません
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
- 一覧に載るのは届出をして使用の確認を受けた施設（旅館業・公衆浴場・興行場は営業の許可を受けた施設）です。廃止の届出が出ていない閉店した施設が残ることがあります
- 東京都の 12 区の宿泊施設（旅館台帳）は、カタログに基準日の記載がないため `as_of_date` が空です。江東区・大田区・豊島区・葛飾区は許可年月日、江東区・豊島区・葛飾区は営業の種別も配布元に記載がありません
- 浜松市と宇都宮市の旅館・公衆浴場・興行場は、一覧の基準日を日付で特定できないため `as_of_date` が空です
- 港区・中野区・愛知県・姫路市は、配布元のサーバーから GitHub Actions で取得できないため、日本の回線で取得したファイルを [assets.queria.io](https://assets.queria.io) に置いて読みます。`registry.source_files` の `url` と `retrieved_at` は配布元のサーバーから取得したときのものです
- 富山県は、県の掲載ページで確認した2026年3月31日時点のExcelを配布URLから取得します。次の全件一覧が出たら、`pipelines/lists.py` の配布URLと基準日を更新します
- 緯度経度と市区町村コード（`latitude`・`longitude`・`city_code`）は、所在地から [Queria の geocoder](https://geocoder.queria.io) で求めたものです。`geocoding_level` が `city` の行は市区町村の代表点です

## 港区・中野区・愛知県・姫路市のファイルの置き直し

港区・中野区・愛知県・姫路市の一覧は、日本の回線から次のコマンドで取得して assets.queria.io に置き直します。Cloudflare の公式 CLI（`cf`）でログインし、環境変数 `CLOUDFLARE_ACCOUNT_ID` に assets.queria.io のバケットを持つアカウントの ID を設定しておく必要があります。

```sh
uv run python scripts/refresh_snapshots.py --upload                # 全部
uv run python scripts/refresh_snapshots.py --upload himeji_city    # 配布元を選ぶ
```

出力された日付を `pipelines/lists.py` の `SNAPSHOTS` に書いて PR にします。置き直す間隔は次のとおりです。

| 配布元 | 配布元の更新 | 置き直す時期 |
| --- | --- | --- |
| 港区 | 年度末時点の全件一覧を年 1 回 | 毎年 6 月（前年度末時点の一覧が出たあと） |
| 中野区 | [東京都のカタログ](https://catalog.data.metro.tokyo.lg.jp/dataset/t131148d0000000130)の記載は「1年に2回程度」 | 半年ごと |
| 愛知県 | 年度末時点の全件一覧を年 1 回 | 毎年 6 月 |
| 姫路市 | 毎月 10 日時点の全件一覧を毎月 | 半年ごと |

一度置いたファイルは上書きしません。同じ名前で置き直すと CDN が古い中身を返すので、ファイル名には取得した日付を入れています。

## 収録している施設と配布元

都道府県・市区が公開する理容所・美容所・クリーニング所・旅館業・公衆浴場・興行場の施設の一覧を、共通の形式に統一したデータセットです。理容所・美容所・クリーニング所は保健所に開設の届出をし使用の確認を受けた施設、旅館業・公衆浴場・興行場はそれぞれの法律に基づく営業の許可を受けた施設が載ります。施設名・所在地・電話番号・確認年月日を収録し、毎月取得し直します。開設者・営業者の氏名と住所は収録しません。

収録している配布元は、長野県（長野市・松本市を除く）・岐阜県・岐阜市・横浜市と、BODIK オープンデータカタログに一覧を載せている大阪府・三重県・大分県・静岡市・福岡市・寝屋川市・四日市市・大津市・船橋市・目黒区・大分市・長崎市・鹿角市・北九州市・豊田市・横須賀市・豊中市・前橋市、静岡県オープンデータカタログの静岡県と浜松市、愛知県、名古屋市、姫路市、熊本市です。

北海道の道立13保健所と、札幌市・盛岡市・秋田市・福島市・いわき市・水戸市・宇都宮市・八王子市・川崎市・藤沢市・富山市・長野市・京都市・吹田市・兵庫県・神戸市・奈良市・島根県・松江市・福山市・愛媛県・松山市・高知市・千代田区・文京区・大田区・渋谷区・豊島区・荒川区・葛飾区・港区・台東区・品川区・世田谷区・中野区・江戸川区の一覧も加工して収録しています。旅館業は熊本県・静岡市・浜松市・宇都宮市・前橋市・豊田市・大阪府・大阪市・寝屋川市・福岡市・北九州市・大分県・三重県・四日市市・那覇市・名古屋市・大津市・船橋市・横須賀市と、東京都の 13 区（目黒区・千代田区・文京区・台東区・江東区・品川区・大田区・渋谷区・豊島区・荒川区・板橋区・練馬区・葛飾区）、公衆浴場は大分県・福岡市・船橋市・静岡市・浜松市・宇都宮市・前橋市・豊田市・目黒区、興行場は大分県・静岡市・浜松市・宇都宮市・豊田市・大津市・船橋市・目黒区の一覧を収録しています。各行の publisher・source_page_url・source_url・license_id で公開者・掲載ページ・ファイル・利用条件を確認できます。

## ライセンス

このリポジトリのコードのライセンスは [MIT](LICENSE.md) です。データには適用されません。データの利用条件は、出典の説明を確認してください。

## 住所の座標変換に使う認証

main の Sync は GitHub OIDC で geocoder 専用の短期トークンを取得します。ローカルで座標を補うときだけ `QUERIA_API_KEY` を設定してください。公開しない Build では住所を外部に送らず、元データにない座標は空欄のままにします。
