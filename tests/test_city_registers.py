from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from pipelines import lists


class CityRegisterTests(TestCase):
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
