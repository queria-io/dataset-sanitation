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

    def test_ehime_uses_latest_year_end_not_new_registrations(self):
        files = ("令和６年12月末時点", "令和８年１月新規", "令和７年12月末時点")
        html = "".join(f'<a href="{quote(label)}.xlsx">取得</a>' for label in files)
        with patch.object(lists, "fetch", return_value=html.encode()):
            selected = lists.ehime()
        self.assertEqual(len(selected), 3)
        for url, _, _ in selected:
            self.assertTrue(url.endswith(quote("令和７年12月末時点") + ".xlsx"))
        self.assert_empty_registers_rejected(selected)

    def test_shimane_and_matsue_reject_empty_register_for_each_industry(self):
        search = '<a href="/datasets/1">【島根県】生活衛生営業施設一覧</a>'
        resources = [
            f'<a href="/resources/{i}">{kind}一覧</a>'
            for i, kind in enumerate(("理容所", "美容所", "クリーニング所"))
        ]

        def fetch(url, **kwargs):
            if "?keyword=" in url:
                return search.encode()
            if "/resources/" in url:
                number = url.rsplit("/", 1)[-1]
                return f'<a href="/resource_download/{number}">取得</a>'.encode()
            if url.endswith("/datasets/1"):
                return "".join(resources).encode()
            index = ("1254", "898", "899").index(url.rsplit("/", 1)[-1])
            return resources[index].encode()

        for source in ("shimane", "matsue"):
            with self.subTest(source=source), patch.object(lists, "fetch", side_effect=fetch):
                files = lists.SOURCES[source][2]()
                self.assertEqual(len(files), 3)
                self.assert_empty_registers_rejected(files)

    def test_kochi_ignores_monthly_files_with_same_title(self):
        html = """
            <a href="a.xlsx">美容所一覧（令和８年３月31日現在）</a>
            <a href="b.xlsx">理容所一覧（令和８年３月31日現在）</a>
            【全件情報　令和８年３月31日現在】
            【追加情報】
            <a href="c.xlsx">美容所一覧（令和８年４月30日現在）</a>
        """
        with patch.object(lists, "fetch", return_value=html.encode()):
            selected = lists.kochi_city()
        self.assertEqual({url.rsplit("/", 1)[-1] for url, _, _ in selected}, {"a.xlsx", "b.xlsx"})
        self.assert_empty_registers_rejected(selected)
