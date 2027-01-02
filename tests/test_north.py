from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import quote

import openpyxl

from pipelines import lists


class NorthernRegisterTests(TestCase):
    def test_hokkaido_reads_only_target_sheets_and_facility_columns(self):
        html = """
            <a href="food.xlsx">食品衛生関係</a>
            <a href="register.xlsx">生活衛生関係</a>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            files = lists.hokkaido("千歳保健所", "https://example.org/list.html")()
        url, _, reader = files[0]
        self.assertEqual(url, "https://example.org/register.xlsx")

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.xlsx"
            book = openpyxl.Workbook()
            for title in ("理容師法", "旅館業法", "美容師法", "クリーニング業法", "ｺｲﾝｵﾍﾟ要綱"):
                sheet = book.create_sheet(title)
                sheet.append(["表題", "令和８年11月末現在"])
                sheet.append(["開設者名", "施設名称", "開設者住所", "施設所在地", "営業区分"])
                sheet.append(["開設者", "店舗", "開設者住所", "○○市中央", "一般"])
                sheet.append(["開設者", "取次店", "開設者住所", "○○市中央", "無店舗取次"])
            book.save(path)
            rows = list(reader(path))
        self.assertEqual([row["facility_type"] for row in rows], ["理容所", "美容所", "クリーニング所", "旅館"])
        for row in rows:
            self.assertEqual(row["name"], "店舗")
            self.assertEqual(row["address"], "北海道○○市中央")
            self.assertEqual(row["jurisdiction"], "千歳保健所")
            self.assertEqual(row["as_of_date"], date(2026, 11, 30))

    def test_hokkaido_reads_abbreviated_sheets_and_filters_unverified_shared_addresses(self):
        html = '<a href="register.xlsx">環境衛生一覧（令和8年11月末現在）</a>'
        with patch.object(lists, "fetch", return_value=html.encode()):
            [(_, _, reader)] = lists.SOURCES["hokkaido_yakumo"][2]()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.xlsx"
            book = openpyxl.Workbook()
            for title, role in (
                ("理", "開設者"), ("美", "開設者"), ("ク", "開設者"), ("旅", "営業者"), ("公", "営業者"), ("興", "営業者"),
            ):
                sheet = book.create_sheet(title)
                sheet.append(["施設名称", "施設所在地", f"{role}名", f"{role}住所（法人のみ）"])
                sheet.append(["○○店", "○○町中央1-2", "開設者", "○○町中央１－２"])
                sheet.append(["○○支店", "○○町中央1-3", "株式会社○○", "○○町中央1-3"])
                sheet.append(["○○本店", "○○町中央1-4", "開設者", ""])
            book.save(path)
            rows = list(reader(path))
        self.assertEqual([row["name"] for row in rows], ["○○支店", "○○本店"] * 6)
        self.assertEqual({row["as_of_date"] for row in rows}, {date(2026, 11, 30)})
        self.assertEqual({row["jurisdiction"] for row in rows}, {"八雲保健所"})

    def test_hokkaido_uses_living_sanitation_heading_to_select_generically_named_excel(self):
        html = """
            <h2>生活衛生関係施設の一覧</h2>
            <a href="old.xlsx">情報公開リスト（令和8年10月末）</a>
            <a href="current.xlsx">情報公開リスト（令和8年11月末）</a>
            <h2 class="heading"><span>食品衛生関係施設の一覧</span></h2>
            <a href="food.xlsx">情報公開リスト（令和8年12月末）</a>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            [(url, _, reader)] = lists.SOURCES["hokkaido_kushiro"][2]()
        self.assertTrue(url.endswith("/current.xlsx"))
        with patch.object(lists.tables, "unverified_shared_addresses", return_value=set()):
            with patch.object(lists.tables, "records", return_value=[{"name": "店舗", "address": "○○町"}]):
                rows = list(reader(Path("register.xlsx")))
        self.assertEqual([row["as_of_date"] for row in rows], [date(2026, 11, 30)] * 6)

    def test_hokkaido_passes_month_end_from_link_or_filename_to_all_sheets(self):
        for title, filename, day in (
            ("環境衛生一覧（令和6年2月末）", "register.xlsx", date(2024, 2, 29)),
            ("生活衛生関係", "【令和8年11月末現在】一覧.xlsx", date(2026, 11, 30)),
        ):
            with self.subTest(title=title):
                html = f'<a href="{quote(filename)}">{title}</a>'
                with patch.object(lists, "fetch", return_value=html.encode()):
                    [(_, _, reader)] = lists.hokkaido("千歳保健所", "https://example.org/")()
                with patch.object(lists.tables, "records", return_value=[{"name": "店舗", "address": "○○町"}]):
                    rows = list(reader(Path("register.xlsx")))
                self.assertEqual([row["as_of_date"] for row in rows], [day] * 6)

    def test_toyama_prefecture_uses_published_files_and_excludes_city_and_owner_names(self):
        with patch.object(lists, "fetch") as fetch:
            files = lists.toyama_prefecture()
        fetch.assert_not_called()
        self.assertEqual(len(files), 3)
        self.assertTrue(all(url.startswith("https://toyama-pref.box.com/") for url, _, _ in files))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.xlsx"
            book = openpyxl.Workbook()
            sheet = book.active
            sheet.append(["施設名称", "施設所在地", "開設者氏名", "確認年月日"])
            sheet.append(["○○店舗", "○○市中央", "開設者", "昭和55年3月21日"])
            sheet.append(["甲乙", "○○市中央", "甲 乙", "令和8年3月31日"])
            sheet.append(["○○支店", "富山県富山市○○町", "株式会社○○", None])
            book.save(path)
            rows = [row for _, _, reader in files for row in reader(path)]
        self.assertEqual([row["name"] for row in rows], ["○○店舗"] * 3)
        self.assertEqual({row["as_of_date"] for row in rows}, {date(2026, 3, 31)})
        self.assertEqual({row["confirmed_date"] for row in rows}, {date(1980, 3, 21)})

    def test_toyama_prefecture_lodging_reads_form_and_excludes_city_and_owner_names(self):
        with patch.object(lists, "fetch") as fetch:
            files = lists.toyama_prefecture_lodging()
        fetch.assert_not_called()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.xlsx"
            book = openpyxl.Workbook()
            sheet = book.active
            sheet.append(["種別", "施設名称", "施設所在地", "種別", "開設者氏名", "確認年月日"])
            sheet.append(["簡易宿所", "○○荘", "○○市中央", 3, "開設者", "令和2年3月21日"])
            sheet.append(["簡易宿所", "民宿甲乙", "○○市中央", 3, "甲 乙", "令和2年3月21日"])
            sheet.append(["簡易宿所", "○○支店", "富山市○○町", 3, "株式会社○○", None])
            book.save(path)
            rows = [row for _, _, reader in files for row in reader(path)]
        self.assertEqual([row["facility_type"] for row in rows], ["旅館", "公衆浴場", "興行場"])
        self.assertEqual({(row["name"], row["business_form"]) for row in rows}, {("○○荘", "簡易宿所")})
        self.assertEqual({row["as_of_date"] for row in rows}, {date(2025, 3, 31)})

    def test_fujisawa_matches_latest_full_csv_by_table_title(self):
        html = """
            <strong>理容所一覧</strong><table><a href="new.csv">2024年3月末現在</a></table>
            <h3>営業している全施設</h3>
            <strong>美容所一覧</strong><table><a href="beauty.csv">2024年2月末現在</a></table>
            <strong>理容所一覧</strong><table>
                <a href="past.csv">2023年12月末現在</a>
                <a href="barber.csv">2024年2月末現在</a>
            </table>
            <strong>クリーニング所一覧</strong><table><a href="laundry.csv">2024年2月末現在</a></table>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            files = lists.fujisawa()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.csv"
            path.write_text("営業所名,営業所所在地\n店舗,○○市中央\n")
            rows = {Path(url).name: next(reader(path)) for url, _, reader in files}
        self.assertEqual(set(rows), {"barber.csv", "beauty.csv", "laundry.csv"})
        self.assertEqual(rows["barber.csv"]["facility_type"], "理容所")
        self.assertEqual(rows["barber.csv"]["as_of_date"], date(2024, 2, 29))

    def test_excludes_non_store_agents_in_industry_column(self):
        reader = lists.table_reader("クリーニング所", "富山市", "富山県")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.csv"
            path.write_text(
                "業種,施設名,施設所在地,開設者住所,開設予定年月日\n"
                "取次所,店舗,○○町,自宅,2026-01-01\n"
                "無店舗取次店,取次店,○○町,自宅,2026-02-01\n"
            )
            [row] = reader(path)
        self.assertEqual(row["name"], "店舗")
        self.assertEqual(row["address"], "富山県○○町")
        self.assertIsNone(row["confirmed_date"])

    def test_sapporo_completes_city_without_repeating_it(self):
        html = """
            <a href="list-riyo-all.csv">理容所</a>
            <a href="list-biyo-all.csv">美容所</a>
            <a href="list-cleaning-all.csv">クリーニング所</a>
            <a href="list-ryokan-all.csv">旅館業</a>
            <a href="list-koyoku-all.csv">公衆浴場</a>
            <a href="list-kogyojyo-all.csv">興行場</a>
        """
        addresses = ["中央区○○町", "札幌中央区○○町", "札幌市中央区○○町", "北海道中央区○○町", "北海道札幌市中央区○○町"]
        with patch.object(lists, "fetch", return_value=html.encode()):
            files = lists.SOURCES["sapporo_city"][2]()
        self.assertEqual(len(files), 6)
        records = [{"name": "店舗", "address": addr} for addr in addresses]
        with patch.object(lists.tables, "records", return_value=records):
            for _, _, reader in files:
                self.assertEqual(
                    [r["address"] for r in reader(Path("list.csv"))],
                    ["北海道札幌市中央区○○町"] * len(addresses),
                )

    def test_utsunomiya_completes_missing_city_and_preserves_other_municipalities(self):
        html = '<a href="/download/list.csv">一覧</a>'
        with patch.object(lists, "fetch", return_value=html.encode()):
            files = lists.SOURCES["utsunomiya_city"][2]()
        records = [
            {"name": "店舗", "address": addr}
            for addr in ("○○町", "今宇都宮市○○町", "栃木県宇都宮市○○町")
        ]
        self.assertEqual(len(files), 2)
        with patch.object(lists.tables, "records", return_value=records):
            for _, _, reader in files:
                self.assertEqual(
                    [r["address"] for r in reader(Path("list.csv"))],
                    ["栃木県宇都宮市○○町"] * len(records),
                )
        self.assertEqual(lists.place("須坂市○○町", "長野県"), "長野県須坂市○○町")
