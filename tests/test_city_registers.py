from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import openpyxl

from pipelines import lists


class CityRegisterTests(TestCase):
    def test_naha_checks_sheet_and_industry_when_workbook_heading_has_the_wrong_kind(self):
        resources = [
            {"name": f"{kind}開設施設一覧", "format": "XLSX", "url": f"https://example.org/{i}.xlsx"}
            for i, kind in enumerate(("理容所", "美容所"))
        ]
        with patch.object(lists.tables, "bodik_resources", return_value=resources):
            _, _, reader = lists.naha_city()[0]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "barber.xlsx"
            book = openpyxl.Workbook()
            sheet = book.active
            sheet.title = "理容所"
            sheet.append(["美容所開設施設一覧（令和8年12月28日時点）"])
            sheet.append(["業種", "施設名称", "施設住所"])
            sheet.append(["理容所", "○○店", "那覇市○○町"])
            book.save(path)
            [row] = reader(path)
            self.assertEqual(row["facility_type"], "理容所")
            self.assertEqual(row["as_of_date"], date(2026, 12, 28))

            sheet.append(["美容所", "○○支店", "那覇市○○町"])
            book.save(path)
            with self.assertRaisesRegex(SystemExit, "業種"):
                list(reader(path))

    def test_naha_skips_monthly_sheet_after_full_list(self):
        resources = [
            {"name": f"{kind}開設施設一覧", "format": "XLSX", "url": f"https://example.org/{i}.xlsx"}
            for i, kind in enumerate(("理容所", "美容所"))
        ]
        with patch.object(lists.tables, "bodik_resources", return_value=resources):
            reader = lists.naha_city()[0][2]
        book = openpyxl.Workbook()
        book.active.title = "全件"
        for sheet, title in (
            (book.active, "理容所開設施設一覧（令和8年11月30日時点）"),
            (book.create_sheet("新規"), "理容所新規開設施設一覧（令和8年11月分）"),
        ):
            sheet.append([title])
            sheet.append(["施設名称", "施設住所"])
            sheet.append([sheet.title, "那覇市○○町"])
        book.active = 1
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "barber.xlsx"
            book.save(path)
            self.assertEqual([r["name"] for r in reader(path)], ["全件"])

    def test_naha_uses_each_workbook_date_and_rejects_new_openings(self):
        resources = [
            {"name": name, "format": "XLSX", "url": f"https://example.org/{i}.xlsx"}
            for i, name in enumerate(("美容所開設施設一覧", "理容所開設施設一覧", "理容所新規施設一覧"))
        ]
        with patch.object(lists.tables, "bodik_resources", return_value=resources):
            files = lists.naha_city()
        self.assertEqual([Path(url).name for url, _, _ in files], ["1.xlsx", "0.xlsx"])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "facilities.xlsx"
            book = openpyxl.Workbook()
            sheet = book.active
            sheet.append(["表題"])
            sheet.append(["確認番号", "確認年月日", "施設名称", "施設住所", "開設者氏名"])
            sheet.append(["第1号", "S33. 8.12", "店舗", "那覇市○○町", "除外"])
            for month, (kind, (_, _, reader)) in enumerate(zip(("理容所", "美容所"), files), 1):
                sheet["A1"] = f"{kind}開設施設一覧（令和8年{month}月1日時点）"
                book.save(path)
                row, = reader(path)
                self.assertEqual(row["as_of_date"], date(2026, month, 1))
                self.assertEqual(row["confirmed_date"], date(1958, 8, 12))
                self.assertEqual(row["facility_type"], kind)
                self.assertEqual(row["address"], "沖縄県那覇市○○町")
                self.assertNotIn("除外", row.values())
            sheet["A1"] = "美容所新規開設施設一覧（令和8年2月1日時点）"
            book.save(path)
            with self.assertRaisesRegex(SystemExit, "基準日"):
                list(reader(path))

    def test_shizuoka_retains_facilities_without_publishing_personal_names(self):
        page = "https://opendata.pref.shizuoka.jp/dataset/11263.html"
        html = """
            <a href="クリーニング所開設届出施設一覧（令和８年11月30日時点）.csv">ダウンロード</a>
            <a href="クリーニング所開設届出施設一覧（令和８年10月31日時点）.csv">ダウンロード</a>
            <a href="クリーニング所新規開設届出施設一覧（令和８年12月31日時点）.csv">ダウンロード</a>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            [(url, _, read)] = lists.linked_files(
                page, {"クリーニング": "クリーニング所開設届出施設一覧"},
                "静岡県", "静岡県", personal_name_column="開設者氏名",
            )
        self.assertIn("11月30日", url)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "facilities.csv"
            csv = """クリーニング所
クリーニング所名称,クリーニング所所在地,クリーニング所電話番号,開設者氏名,種別,確認年月日,確認番号
○○クリーニング,○○市中央1-2-3,012-345-6789,甲 乙,取次所,昭和55年4月1日,第1号
甲乙,○○市中央1-2-4,,甲 乙,取次所,令和8年10月1日,第2号
株式会社○○,○○市中央1-2-5,,株式会社○○,取次所,,第3号
○○取次,○○市中央1-2-6,,甲乙,無店舗取次所,,第4号
"""
            path.write_bytes(csv.encode("cp932"))
            rows = list(read(path))
        self.assertEqual([row["name"] for row in rows], ["○○クリーニング", "株式会社○○"])
        self.assertNotIn("owner", rows[0])
        self.assertEqual(rows[0]["as_of_date"], date(2026, 11, 30))
        self.assertEqual(rows[0]["confirmed_date"], date(1980, 4, 1))
        self.assertEqual(rows[0]["phone"], "012-345-6789")

    def test_selects_latest_full_list_and_tolerates_unclosed_title(self):
        page = "https://example.org/opendata/detail"
        html = """
            <a href="current.xlsx"><span>クリーニング所一覧(令和8年（2026年）3月31日現在</span></a>
            <a href="previous.xlsx">クリーニング所一覧（令和7年3月31日現在）</a>
            <a href="monthly.xlsx">クリーニング所一覧（令和8年4月30日現在）新規許可施設一覧</a>
            <a href="https://other.example.org/list.xlsx">クリーニング所一覧（令和9年3月31日現在）</a>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            self.assertEqual(
                lists.latest_city_register(page, "クリーニング所"),
                (date(2026, 3, 31), "https://example.org/opendata/current.xlsx"),
            )

    def test_selects_legacy_excel_link_from_nagoya(self):
        html = '<a href="../data/register.xls">美容所一覧（令和8年10月31日現在） （Excel）</a>'
        with patch.object(lists, "fetch", return_value=html.encode()):
            self.assertEqual(
                lists.latest_city_register("https://example.org/page/index.html", "美容所"),
                (date(2026, 10, 31), "https://example.org/data/register.xls"),
            )

    def test_rejects_ambiguous_current_links(self):
        html = """
            <a href="first.xlsx">理容所一覧（令和8年3月31日現在）</a>
            <a href="second.xlsx">理容所一覧（令和8年3月31日現在）</a>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            with self.assertRaises(SystemExit):
                lists.latest_city_register("https://example.org/detail", "理容所")


class PageLinkTests(TestCase):
    def test_resolves_links_against_base_href(self):
        html = """
            <base href="https://example.org/kenko/" />
            <a href="./cmsfiles/20260630ryokan.csv">旧</a>
            <a href="./cmsfiles/20260731ryokan.csv">新</a>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            url, _, _ = lists.osaka_city_lodging()[0]
        self.assertEqual(url, "https://example.org/kenko/cmsfiles/20260731ryokan.csv")

    def test_full_list_links_rank_dates_and_skip_partial_lists(self):
        html = """
            <a href="previous.csv">理容所一覧（令和7年3月31日現在）</a>
            <a href="monthly.csv">理容所一覧（令和8年4月30日現在）新規</a>
            <a href="廃止.csv">理容所一覧（令和8年4月30日現在）</a>
            <a href="current.csv">理容所一覧（令和8年3月31日現在）</a>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            [(url, _, _)] = lists.linked_files(
                "https://example.org/list", {"理容": "理容所一覧"}, "○○市", "○○県"
            )
        self.assertEqual(url, "https://example.org/current.csv")

    def test_embedded_gregorian_date_selects_latest_and_sets_reference_date(self):
        html = """
            <a href="old.csv">理容所一覧（2025年3月31日現在）</a>
            <a href="latest.csv">理容所一覧（2026年3月31日現在）</a>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            [(url, _, reader)] = lists.linked_files(
                "https://example.org/list", {"理容": "理容所一覧"}, "○○市", "○○県"
            )
        self.assertEqual(url, "https://example.org/latest.csv")
        with patch.object(lists.tables, "records", return_value=[{"name": "店舗", "address": "○○町"}]):
            [row] = reader(Path("latest.csv"))
        self.assertEqual(row["as_of_date"], date(2026, 3, 31))

    def test_keeps_page_order_when_any_full_list_is_undated(self):
        html = """
            <a href="current.csv">理容所一覧</a>
            <a href="old.csv">理容所一覧（2025年3月31日現在）</a>
            <a href="previous.csv">理容所一覧（2026年3月31日現在）</a>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            links = lists.full_list_links("https://example.org/list")
        self.assertEqual([link[2] for link in links], ["/current.csv", "/old.csv", "/previous.csv"])


class LodgingRegisterTests(TestCase):
    def read(self, files, text):
        _, _, reader = files[0]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "all.csv"
            path.write_text(text)
            return list(reader(path))

    def bodik_files(self, source_id, resource):
        resource = {"format": "CSV", "url": "https://example.org/all.csv"} | resource
        with patch.object(lists.tables, "bodik_resources", return_value=[resource]):
            return lists.SOURCES[source_id][2]()

    def test_reads_reference_date_from_file_title(self):
        [row] = self.read(
            self.bodik_files("osaka_lodging", {"name": "営業許可施設一覧"}),
            "営業許可施設一覧\n令和8年10月31日時点\n連番,名称,所在地,業種\n1,テスト旅館,○○市中央1-2-3,下宿営業\n",
        )
        self.assertEqual(row["as_of_date"], date(2026, 10, 31))
        self.assertEqual(row["address"], "大阪府○○市中央1-2-3")
        self.assertEqual(row["business_form"], "下宿営業")

    def test_reads_compact_reference_date_from_resource_name(self):
        [row] = self.read(
            self.bodik_files("funabashi_permits", {"name": "20261001_施設一覧.csv"}),
            "施設_名称,施設所在地,申請者_氏名,営業の種類\nテスト旅館,中央1-2-3,個人,簡易宿所営業\n",
        )
        self.assertEqual(row["as_of_date"], date(2026, 10, 1))
        self.assertNotIn("個人", row.values())

    def test_joins_address_columns(self):
        [row] = self.read(
            self.bodik_files("yokosuka_lodging", {"name": "旅館業一覧", "description": "令和8年11月末日現在"}),
            "旅館業一覧,,,\n種   別,町　名,番　地,施設名称\n簡易宿所,中央町,1-2-3,テスト旅館\n",
        )
        self.assertEqual(row["address"], "神奈川県横須賀市中央町1-2-3")
        self.assertEqual(row["business_form"], "簡易宿所")
        self.assertEqual(row["facility_type"], "旅館")

    def test_prefers_the_column_with_the_business_form(self):
        [row] = self.read(
            self.bodik_files("yokkaichi_lodging", {"name": "一覧（2026-11-30）"}),
            "業種,業態,申請者氏名,施設住所,施設屋号,施設電話番号\n旅館業,旅館業(下宿営業),個人,中央1-2-3,テスト旅館,300-0000\n",
        )
        self.assertEqual(row["business_form"], "旅館業(下宿営業)")
        self.assertEqual(row["phone"], "059-300-0000")

    def test_nagano_reads_lodging_form_outside_the_address(self):
        html = '<a href="/20261031hotel.csv">旅館業</a>'
        with patch.object(lists, "fetch", return_value=html.encode()):
            files = lists.nagano()
        [row] = self.read(
            files,
            "No.,データ作成日,業務種別,施設名称１,施設市区町村名称,施設所在地1,施設所在地２,旅館業の種別,許可日,管轄名称\n"
            "1,20261031,旅館業,テスト旅館,○○市,○○市中央1-2-3,,簡易宿所,R08.10.30,○○保健所\n",
        )
        self.assertEqual(row["facility_type"], "旅館")
        self.assertEqual(row["business_form"], "簡易宿所")
        self.assertEqual(row["address"], "長野県○○市中央1-2-3")
        self.assertEqual(row["confirmed_date"], date(2026, 10, 30))

    def test_yokohama_reads_both_tab_and_comma_separated_files(self):
        html = '<a href="/20261001ryokan.zip">旅館業</a>'
        with patch.object(lists, "fetch", return_value=html.encode()):
            [(_, _, reader)] = lists.yokohama()
        lines = "業種,施設名称,施設所在地,詳細業種\n旅館,テスト旅館,横浜市○○区中央1-2-3,簡易宿所営業\n"
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "all.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr("a.csv", lines)
                archive.writestr("b.csv", lines.replace(",", "\t").encode("utf-16"))
            rows = list(reader(path))
        self.assertEqual([row["name"] for row in rows], ["テスト旅館"] * 2)

    def test_reads_dates_with_commas_spaces_and_times(self):
        for value, expected in (
            ("H,06,12,21", date(1994, 12, 21)),
            ("1994. 8.10", date(1994, 8, 10)),
            ("1967-10-20 00:00:00", date(1967, 10, 20)),
            ("20261031", date(2026, 10, 31)),
        ):
            with self.subTest(value=value):
                self.assertEqual(lists.to_date(value), expected)

    def test_reads_date_with_the_gregorian_year_in_parentheses(self):
        self.assertEqual(lists.register_date("一覧（令和8年（2026年）3月31日現在）"), date(2026, 3, 31))

    def snapshot_files(self, files, source_id):
        """置く側（files）の結果を目録の形にして、読む側に渡す"""
        entries = [
            {"url": url, "page_url": page, "kind": kind, "as_of_date": as_of.isoformat()}
            for url, page, kind, as_of in files
        ]
        with patch.object(lists, "snapshot", return_value={"files": entries}):
            return lists.SOURCES[source_id][2]()

    def test_aichi_joins_number_and_address_split_across_blank_headers(self):
        html = "".join(
            f'<a href="/{i}.csv">{title}一覧（令和8年3月31日現在に営業している施設）</a>'
            f'<a href="/new{i}.csv">{title}一覧（令和8年4月に新規に確認を受けた施設）</a>'
            for i, title in enumerate(lists.AICHI_KINDS)
        )
        with patch.object(lists, "fetch", return_value=html.encode()):
            files = self.snapshot_files(lists.aichi_files(), "aichi_prefecture")
        self.assertEqual(len(files), len(lists.AICHI_KINDS))
        [row] = self.read(
            files[3:],
            "旅館業一覧,,,,,,\n許可番号,,許可年月日,営業者氏名,施設名称,施設所在地,,旅館業の種別\n"
            "7○保,第1-2号,R8.3.30,個人,テスト旅館,○○市中央1-2-3,○○ビル2階,簡易宿所\n",
        )
        self.assertEqual(row["facility_type"], "旅館")
        self.assertEqual(row["address"], "愛知県○○市中央1-2-3 ○○ビル2階")
        self.assertEqual(row["permit_number"], "7○保第1-2号")
        self.assertEqual(row["as_of_date"], date(2026, 3, 31))
        self.assertNotIn("個人", row.values())

    def test_himeji_reads_the_newest_full_list(self):
        packages = [
            {
                "title": title, "name": title,
                "resources": [
                    {"name": "令和8年11月10日（全件）", "url": "https://example.org/old.csv"},
                    {"name": "令和8年（2026年）12月10日（全件）", "url": "https://example.org/all.csv"},
                    {"name": "令和8年12月31日（新規）", "url": "https://example.org/new.csv"},
                ],
            }
            for title in lists.HIMEJI_LISTS
        ]
        with patch.object(lists, "ckan_search", return_value=packages):
            files = self.snapshot_files(lists.himeji_files(), "himeji_city")
        self.assertEqual({url for url, _, _ in files}, {"https://example.org/all.csv"})
        [row] = self.read(
            files[3:],
            "業種,施設名称,施設所在地,方書,施設電話番号\n簡易宿所営業,テスト旅館,○○1-2-3,○○ビル,200-0000\n",
        )
        self.assertEqual(row["address"], "兵庫県姫路市○○1-2-3 ○○ビル")
        self.assertEqual(row["business_form"], "簡易宿所営業")
        self.assertEqual(row["phone"], "079-200-0000")
        self.assertEqual(row["as_of_date"], date(2026, 12, 10))

    def test_utsunomiya_sets_lodging_form_by_file(self):
        with patch.object(lists, "fetch", return_value=b'<a href="/download/all.csv">CSV</a>'):
            files = lists.utsunomiya_permits()
        text = "営業施設名称,施設所在地\nテスト旅館,中央1-2-3\n"
        forms = [self.read([file], text)[0]["business_form"] for file in files]
        self.assertEqual(forms, ["旅館・ホテル", "簡易宿所", None, None])
