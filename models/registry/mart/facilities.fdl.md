---
$schema: https://fdl.queria.io/schemas/table/v1.json
table: registry.facilities
title:
  ja: 理容所・美容所・クリーニング所・旅館業・公衆浴場・興行場の施設
  en: Barbershops, beauty salons, cleaning facilities, lodging facilities, public
    baths, and entertainment venues
description:
  ja: '都道府県・市区が公開する理容所・美容所・クリーニング所・旅館業・公衆浴場・興行場の施設の一覧です。1 行が配布元の一覧の 1 行です。


    - 配布元ごとに、取得した時点で最新の全件一覧を読み込みます。as_of_date は、その一覧の基準日です

    - 同じ施設が配布元の一覧に 2 行載ることがあります。名称と所在地が同じでも、1 行にはまとめません

    - 緯度経度と市区町村コードは、所在地から Queria の geocoder（https://geocoder.queria.io）で求めた値です


    所在地の書き方などの注意は、このテーブルのガイドにあります。'
  en: 'Lists of barbershops, beauty salons, cleaning facilities, lodging facilities,
    public baths, and entertainment venues published by prefectures, cities and wards.
    Each row is one row of a publisher''s list.


    - For each publisher, the latest full list at the time of retrieval is read. as_of_date
    is the reference date of that list

    - The same facility can appear twice in a publisher''s list. Rows are not merged
    even when the name and address are the same

    - Latitude, longitude, and the municipality code are derived from the address
    with the Queria geocoder (https://geocoder.queria.io)


    Notes on how addresses are written and other points are in the guide for this
    table.'
primary_key:
- source_url
- source_row
sources:
- nagano
- gifu
- yokohama
- bodik
- naha_city
- hamamatsu
- shizuoka_prefecture
- nagoya_city
- kumamoto_city
- osaka_city_lodging
- tokyo_lodging
- nagoya_city_lodging
- hokkaido_kushiro
- hokkaido_urakawa
- hokkaido_yakumo
- hokkaido_chitose
- hokkaido_esashi
- hokkaido_kutchan
- hokkaido_iwanai
- hokkaido_fukagawa
- hokkaido_rumoi
- hokkaido_wakkanai
- hokkaido_shizunai
- hokkaido_nemuro
- hokkaido_nakashibetsu
- sapporo_city
- morioka_city
- akita_city
- fukushima_city
- iwaki_city
- mito_city
- utsunomiya_city
- hachioji_city
- kawasaki_city
- fujisawa_city
- toyama_prefecture
- toyama_city
- nagano_city
- kyoto_city
- suita
- hyogo
- kobe
- nara_city
- shimane
- matsue
- fukuyama
- ehime
- matsuyama
- kochi_city
- chiyoda
- bunkyo
- ota
- shibuya
- toshima
- arakawa
- katsushika
- minato
- taito
- shinagawa
- setagaya
- nakano
- edogawa
- aichi_prefecture
- himeji_city
columns:
- name: source_id
  title:
    ja: 配布元の ID
    en: Distributor ID
  description:
    ja: 配布元ごとの ID。nagano（長野県）・gifu（岐阜県・岐阜市）・yokohama（横浜市）・osaka（大阪府）・fukuoka_city（福岡市）など。一覧は
      README の「出典と利用条件」
    en: ID per distributor. nagano (Nagano Prefecture), gifu (Gifu Prefecture, Gifu
      City), yokohama (Yokohama City), osaka (Osaka Prefecture), fukuoka_city (Fukuoka
      City), etc. For the list, see "出典と利用条件" (sources and terms of use) in the README
  dimension: categorical
- name: publisher
  title:
    ja: 公開した自治体
    en: Publishing local government
  dimension: categorical
- name: facility_type
  title:
    ja: 施設の種類
    en: Type of facility
  description:
    ja: 理容所・美容所・クリーニング所・旅館（旅館業法の許可を受けた施設）・公衆浴場・興行場
    en: Barbershops, beauty salons, dry cleaners, inns (facilities licensed under
      the Inns and Hotels Act), public bathhouses and entertainment venues
  dimension: categorical
- name: business_form
  title:
    ja: 業態
    en: Business type
  description:
    ja: クリーニング所の一般・取次所、旅館の旅館・ホテル営業・簡易宿所営業・下宿営業、公衆浴場・興行場の営業区分など。配布元が書いているときだけ入る
    en: General or agency for laundries; ryokan, hotel business, simple lodging business,
      or boarding house business for inns; business category of public baths and entertainment
      venues, etc. Filled only when the distributor states it
  dimension: categorical
- name: name
  title:
    ja: 施設名
    en: Facility name
- name: address
  title:
    ja: 所在地
    en: Location
- name: phone
  title:
    ja: 電話番号
    en: Phone number
  description:
    ja: 配布元が書いているときだけ入る。市外局番の無い番号には、宇都宮市の旅館・公衆浴場・興行場は 028・横浜市は 045・四日市市は 059・神戸市は 078・姫路市は 079・松山市は 089・熊本市は 096・目黒区・台東区・品川区・世田谷区・千代田区・文京区・大田区・渋谷区・豊島区・荒川区・葛飾区・中野区・江戸川区は
      03 を足した
    en: Filled only when the distributor writes it. For numbers without an area code,
      028 was added for lodging facilities, public baths and entertainment venues in
      Utsunomiya City, 045 for Yokohama City, 059 for Yokkaichi City, 078 for Kobe City,
      079 for Himeji City,
      089 for Matsuyama City, 096 for Kumamoto City, and 03 for Meguro,
      Taito, Shinagawa, Setagaya, Chiyoda, Bunkyo, Ota, Shibuya, Toshima, Arakawa,
      Katsushika, Nakano and Edogawa Wards
- name: latitude
  title:
    ja: 緯度
    en: Latitude
  description:
    ja: 所在地から Queria の geocoder で求めた代表点（建物の位置ではない）。照合できなければ NULL
    en: Representative point obtained from the address with the Queria geocoder (not
      the position of the building). NULL if it could not be matched
- name: longitude
  title:
    ja: 経度
    en: Longitude
- name: city_code
  title:
    ja: 市区町村コード
    en: Municipality code
  description:
    ja: 所在地から geocoder で求めた市区町村（5 桁）。合併前の町村名で書かれた所在地は今の市区町村になる
    en: Municipality (5 digits) obtained from the address with the geocoder. Addresses
      written with pre-merger town or village names become the current municipality
  entity: jp.city
- name: geocoding_level
  title:
    ja: 照合の細かさ
    en: Matching granularity
  description:
    ja: geocoder の match_level（city・larger_section_town・land_number・residence_number
      など）。city なら市区町村までしか当たっていない
    en: match_level of the geocoder (city, larger_section_town, land_number, residence_number,
      etc.). city means the match reached only the municipality level
  dimension: categorical
- name: permit_number
  title:
    ja: 確認番号・許可番号
    en: Confirmation or permit number
- name: confirmed_date
  title:
    ja: 確認年月日
    en: Date confirmed
  description:
    ja: 保健所が施設の使用を確認した日（開設の日の目安）
    en: Date on which the public health center confirmed use of the facility (a guide
      to the opening date)
- name: jurisdiction
  title:
    ja: 管轄
    en: Jurisdiction
  description:
    ja: 管轄の保健所か自治体
    en: Public health center or local government with jurisdiction
- name: as_of_date
  title:
    ja: 一覧の基準日
    en: Reference date of the list
  description:
    ja: 一覧の基準日を特定できない場合は NULL
    en: NULL if the reference date of the list cannot be identified
- name: license_id
  title:
    ja: ライセンス
    en: License
  description:
    ja: 配布元のライセンス
    en: Distributor's license
  dimension: categorical
- name: source_url
  title:
    ja: 出典の URL
    en: Source URL
  description:
    ja: 取得したファイルの URL。京都市は詳細ページのフォームからダウンロードする
    en: URL of the obtained file. For Kyoto City, downloaded from the form on the
      detail page
- name: source_page_url
  title:
    ja: 掲載ページの URL
    en: URL of the posting page
- name: source_sha256
  title:
    ja: 出典ファイルの SHA-256
    en: SHA-256 of the source file
  description:
    ja: source_files の sha256
    en: sha256 in source_files
- name: source_row
  title:
    ja: 出典ファイルの行番号
    en: Source file row number
  description:
    ja: 取得したファイルの中で何行目の施設か（見出しを除いて 1 から）
    en: Row number of the facility within the obtained file (from 1, excluding the
      header)
---
# 理容所・美容所・クリーニング所・旅館業・公衆浴場・興行場の施設

都道府県・市区が公開する理容所・美容所・クリーニング所・旅館業・公衆浴場・興行場の施設の一覧です。1 行が配布元の一覧の 1 行です。

- 配布元ごとに、取得した時点で最新の全件一覧を読み込みます。as_of_date は、その一覧の基準日です
- 開設者の氏名・住所は収録しません。前橋市では、事業者の希望で公開一覧に載らない施設があります
- 同じ施設が配布元の一覧に 2 行載ることがあります。名称と所在地が同じでも、1 行にはまとめません
- 所在地は配布元の書き方のままです。配布元が省略した都道府県名を先頭に補い、一部の配布元では市区名も補っています。合併前の町村名のままの行や、市町村名が抜けた行（大分県）もあります
- 緯度経度と市区町村コードは、所在地から Queria の geocoder（https://geocoder.queria.io）で求めた値です
