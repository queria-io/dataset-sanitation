from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import quote

from pipelines import lists


class FullRegisterTests(TestCase):
    def assert_empty_registers_rejected(self, files):
        for url, _, reader in files:
            with self.subTest(url=url), patch.object(lists.tables, "records", return_value=[]):
                with self.assertRaisesRegex(SystemExit, "一覧に施設が見つからない"):
                    list(reader(Path("empty.xlsx")))

    def test_kyoto_follows_pagination_and_skips_new_and_pdf(self):
        first = """
            <a href="/resource/?id=1">美容所施設一覧（令和8年4月新規）(Excel)</a>
            <a href="/resource/?id=2">美容所営業施設一覧(令和8年3月末時点)</a>
            <a href="./?page=2">2</a>
        """
        second = "".join(
            f'<a href="/resource/?id={i}">{kind}営業施設一覧(令和8年3月末時点)(Excel)</a>'
            for i, kind in enumerate(("理容所", "美容所", "クリーニング所"), 3)
        )
        with patch.object(lists, "fetch", side_effect=[first.encode(), second.encode()]):
            files = lists.kyoto_city()
        self.assertEqual({url.split("=")[-1] for url, _, _ in files}, {"3", "4", "5"})
        self.assert_empty_registers_rejected(files)

    def test_kyoto_selects_newest_reference_date_per_kind_across_all_pages(self):
        first = """
            <a href="/resource/?id=1">理容所営業施設一覧(令和7年3月末時点)(Excel)</a>
            <a href="/resource/?id=2">美容所営業施設一覧(令和8年3月末時点)(Excel)</a>
            <a href="/resource/?id=3">クリーニング所営業施設一覧(令和7年3月末時点)(Excel)</a>
            <a href="./?page=2">2</a>
        """
        second = """
            <a href="/resource/?id=4">理容所営業施設一覧(令和8年3月末時点)(Excel)</a>
            <a href="/resource/?id=5">美容所営業施設一覧(令和7年3月末時点)(Excel)</a>
            <a href="./?page=3">3</a>
        """
        third = '<a href="/resource/?id=6">クリーニング所営業施設一覧(令和8年3月末時点)(Excel)</a>'
        with patch.object(lists, "fetch", side_effect=[first.encode(), second.encode(), third.encode()]):
            files = lists.kyoto_city()
        self.assertEqual({url.split("=")[-1] for url, _, _ in files}, {"4", "2", "6"})
        with patch.object(lists.tables, "records", return_value=[{"name": "店舗", "address": "○○町"}]):
            for _, _, reader in files:
                [row] = reader(Path("register.xlsx"))
                self.assertEqual(row["as_of_date"], date(2026, 3, 31))

    def test_ehime_uses_latest_year_end_not_new_registrations(self):
        files = (
            "令和６年12月末時点", "令和８年１月新規", "令和７年12月末時点",
            "新規施設（令和８年２月末時点）", "令和８年３月末時点_廃止",
        )
        html = "".join(f'<a href="{quote(label)}.xlsx">取得</a>' for label in files)
        with patch.object(lists, "fetch", return_value=html.encode()):
            selected = lists.ehime()
        self.assertEqual(len(selected), 6)
        for url, _, _ in selected:
            self.assertTrue(url.endswith(quote("令和７年12月末時点") + ".xlsx"))
        self.assert_empty_registers_rejected(selected)

    def test_shimane_and_matsue_select_xlsx_before_checking_each_industry(self):
        search = '<a href="/datasets/1">【島根県】生活衛生営業施設一覧</a>'
        resources = [
            f"""
            <a href="/resources/{i + 3}" class="is-resource">
                <dl><dt>{kind}一覧</dt><dd><span class="p-label u-bgc-csv">CSV</span></dd></dl>
            </a>
            <a href="/resources/{i}" class="is-resource">
                <dl><dt>{kind}一覧</dt><dd><span class="p-label u-bgc-xls">XLSX</span>&nbsp;</dd></dl>
            </a>
            """
            for i, kind in enumerate(("理容所", "美容所", "クリーニング所", "旅館業施設", "公衆浴場", "興行場"))
        ]

        def fetch(url, **kwargs):
            if "?keyword=" in url:
                return search.encode()
            if "/resources/" in url:
                number = url.rsplit("/", 1)[-1]
                return f'<a href="/resource_download/{number}">取得</a>'.encode()
            if url.endswith("/datasets/1"):
                return "".join(resources).encode()
            index = ("1254", "898", "899", "900", "901", "902").index(url.rsplit("/", 1)[-1])
            return resources[index].encode()

        for source, count in (("shimane", 3), ("matsue", 6)):
            with self.subTest(source=source), patch.object(lists, "fetch", side_effect=fetch):
                files = lists.SOURCES[source][2]()
                self.assertEqual({url.rsplit("/", 1)[-1] for url, _, _ in files}, {str(i) for i in range(count)})
                self.assert_empty_registers_rejected(files)

    def test_kochi_ignores_monthly_files_with_same_title(self):
        html = """
            <a href="a.xlsx">美容所一覧（令和８年３月31日現在）</a>
            <a href="b.xlsx">理容所一覧（令和８年３月31日現在）</a>
            <a href="d.xlsx">旅館業一覧（令和８年３月31日現在）</a>
            【全件情報　令和８年３月31日現在】
            【追加情報】
            <a href="c.xlsx">美容所一覧（令和８年４月30日現在）</a>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            selected = lists.kochi_city()
        self.assertEqual({url.rsplit("/", 1)[-1] for url, _, _ in selected}, {"a.xlsx", "b.xlsx", "d.xlsx"})
        self.assert_empty_registers_rejected(selected)
