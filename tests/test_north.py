from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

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
            for title in ("理容師法", "旅館業法", "美容師法", "クリーニング業法"):
                sheet = book.create_sheet(title)
                sheet.append(["開設者名", "施設名称", "開設者住所", "施設所在地", "営業区分"])
                sheet.append(["開設者", "店舗", "開設者住所", "○○市中央", "一般"])
                sheet.append(["開設者", "取次店", "開設者住所", "○○市中央", "無店舗取次"])
            book.save(path)
            rows = list(reader(path))
        self.assertEqual([row["facility_type"] for row in rows], ["理容所", "美容所", "クリーニング所"])
        for row in rows:
            self.assertEqual(row["name"], "店舗")
            self.assertEqual(row["address"], "北海道○○市中央")
            self.assertEqual(row["jurisdiction"], "千歳保健所")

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
