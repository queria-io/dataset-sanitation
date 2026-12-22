from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pipelines import lists


class WardRegisterTests(TestCase):
    def test_nakano_selects_csv_and_filters_other_industries(self):
        page = """
            <a href="javascript:void(0);" data-downloadpath="all.zip">環境衛生施設【shape】</a>
            <a href="javascript:void(0);" data-downloadpath="all.csv">環境衛生施設【csv】</a>
        """
        with patch.object(lists, "fetch", return_value=page.encode()):
            [(url, _, reader)] = lists.SOURCES["nakano"][2]()
        self.assertTrue(url.endswith("/all.csv"))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "all.csv"
            path.write_text(
                "業種,施設名称,施設所在地,施設方書\n"
                "美容所,テスト美容室,中野区○○町,テストビル\n"
                "旅館業,テスト旅館,中野区○○町,\n"
            )
            [row] = reader(path)
        self.assertEqual(row["facility_type"], "美容所")
        self.assertEqual(row["address"], "東京都中野区○○町 テストビル")

    def test_taito_selects_full_list_and_uses_facility_columns(self):
        page = """
            <a href="cleaning.csv">クリーニング所施設一覧</a>
            <a href="riyou_all.csv">理容所施設一覧</a>
            <a href="biyou_all.csv">美容所施設一覧</a>
            <a href="cleaning_all.csv">クリーニング所施設一覧</a>
        """
        with patch.object(lists, "fetch", return_value=page.encode()):
            files = lists.SOURCES["taito"][2]()
        [reader] = [read for url, _, read in files if url.endswith("/cleaning_all.csv")]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "cleaning.csv"
            path.write_text(
                "営業者名,営業者住所,施設名称,施設所在地,ビル名,住所ビル名,施設（種別）\n"
                "営業者,自宅,テスト店,○○町,店舗ビル,住宅,取次所\n"
                "営業者,自宅,テスト店,○○町,店舗ビル,住宅,無店舗取次店\n",
                encoding="cp932",
            )
            [row] = reader(path)
        self.assertEqual(row["name"], "テスト店")
        self.assertEqual(row["address"], "東京都台東区○○町 店舗ビル")

    def test_phone_number_ignores_symbols_and_only_completes_local_numbers(self):
        for value, area, expected in (
            ("※", "03", None),
            ("非公開", None, None),
            ("---", "03", None),
            ("1234-5678", "03", "03-1234-5678"),
            ("１２３４－５６７８", "03", "03-1234－5678"),
            ("345-6789", "059", "059-345-6789"),
            ("345-6789", "03", "345-6789"),
            ("1234-5678", "059", "1234-5678"),
            ("1234", "03", "1234"),
            ("03-1234-5678", "03", "03-1234-5678"),
            ("090-1234-5678", "03", "090-1234-5678"),
        ):
            with self.subTest(value=value, area=area):
                self.assertEqual(lists.phone_number(value, area), expected)
