import hashlib
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pipelines import lists


class WardRegisterTests(TestCase):
    def test_tokyo_uses_latest_full_register_and_facility_fields(self):
        packages = [
            {
                "organization": {"title": "文京区"},
                "title": title,
                "name": version,
                "resources": [
                    {
                        "name": title,
                        "format": "CSV",
                        "created": version,
                        "url": f"https://example.org/{version}/{title}.csv",
                    }
                ],
            }
            for title in (
                "理容所台帳",
                "美容所台帳",
                "クリーニング所台帳",
                "美容所台帳（新規）",
            )
            for version in ("2026", "2025")
        ]
        with patch.object(lists, "ckan_search", return_value=packages):
            files = lists.SOURCES["bunkyo"][2]()
        self.assertEqual(len(files), 3)
        self.assertTrue(all("/2026/" in url for url, _, _ in files))
        [reader] = [r for url, _, r in files if url.endswith("クリーニング所台帳.csv")]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "all.csv"
            path.write_text(
                "営業者氏名,営業者_所在地_連結表記,名称,所在地_連結表記,建物名等(方書),営業形態,確認番号\n"
                "個人,自宅,テスト店,文京区○○町,ビル,取次所,1\n"
                "個人,自宅,テスト店,文京区○○町ビル,ビル,取次所,2\n"
                "個人,自宅,テスト店,文京区○○町,,無店舗,3\n"
            )
            one, two = reader(path)
        self.assertEqual(one["name"], "テスト店")
        self.assertEqual(one["business_form"], "取次所")
        self.assertEqual(one["address"], "東京都文京区○○町 ビル")
        self.assertEqual(two["address"], "東京都文京区○○町ビル")
        self.assertNotIn("自宅", str(one))
        self.assertNotIn("個人", str(one))

    def test_minato_files_select_full_csv(self):
        def resources(api, package):
            name = {"riyou": "理容所", "biyou": "美容所", "cleaning": "クリーニング所"}[
                package
            ]
            return [
                {"name": name + suffix, "url": suffix}
                for suffix in ("新規一覧", "廃止一覧", "一覧")
            ]

        with patch.object(lists, "ckan_resources", side_effect=resources):
            files = lists.minato_files()
        self.assertEqual([url for url, _, _, _ in files], ["一覧"] * 3)
        self.assertEqual([kind for _, _, kind, _ in files], ["理容所", "美容所", "クリーニング所"])

    def test_minato_reads_snapshot_and_footer(self):
        manifest = {
            "files": [
                {
                    "name": "riyou.csv",
                    "url": "https://opendata.city.minato.tokyo.jp/riyou.csv",
                    "page_url": "https://opendata.city.minato.tokyo.jp/dataset/riyou",
                    "kind": "理容所",
                }
            ]
        }
        with patch.object(lists, "snapshot", return_value=manifest):
            [(url, page, reader)] = lists.minato()
        self.assertEqual(url, "https://opendata.city.minato.tokyo.jp/riyou.csv")
        self.assertEqual(page, "https://opendata.city.minato.tokyo.jp/dataset/riyou")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "all.csv"
            path.write_text(
                "施設名称,施設郵便番号,施設所在地\n"
                "テスト店,,港区○○町\n"
                "理容所一覧(令和8年3月31日現在),Ver202603,\n"
            )
            [row] = reader(path)
        self.assertEqual(row["as_of_date"], date(2026, 3, 31))

    def test_nakano_files_select_csv(self):
        resources = [
            {"url": "https://example.org/all.zip", "name": "環境衛生施設"},
            {"url": "https://example.org/all.csv", "name": "環境衛生施設"},
        ]
        with patch.object(lists, "ckan_resources", return_value=resources):
            [(url, _, kind, _)] = lists.nakano_files()
        self.assertEqual(url, "https://example.org/all.csv")
        self.assertIsNone(kind)

    def test_nakano_reads_facility_type_from_industry(self):
        manifest = {"files": [{"name": "all.csv", "url": "https://example.org/all.csv", "page_url": "p", "kind": None}]}
        with patch.object(lists, "snapshot", return_value=manifest):
            [(_, _, reader)] = lists.SOURCES["nakano"][2]()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "all.csv"
            path.write_text(
                "業種,施設名称,施設所在地,施設方書\n"
                "美容所,テスト美容室,中野区○○町,テストビル\n"
                "旅館業,テスト旅館,中野区○○町,\n"
                "食品営業,テスト食堂,中野区○○町,\n"
            )
            [row, lodging] = reader(path)
        self.assertEqual(lodging["facility_type"], "旅館")
        self.assertEqual(row["facility_type"], "美容所")
        self.assertEqual(row["address"], "東京都中野区○○町 テストビル")

    def test_fetch_snapshot_keeps_origin_and_checks_hash(self):
        body = b"a,b\n"
        entry = {
            "name": "all.csv",
            "url": "https://example.org/all.csv",
            "sha256": hashlib.sha256(body).hexdigest(),
            "bytes": len(body),
            "media_type": "text/csv",
            "retrieved_at": "2026-12-24T05:00:00+00:00",
            "etag": None,
            "last_modified": None,
        }

        def fake_fetch(url, path, **_):
            path.write_bytes(body)
            return {"url": url, "sha256": hashlib.sha256(body).hexdigest()}

        with TemporaryDirectory() as tmp, patch.object(lists, "snapshot", return_value={"files": [entry]}), patch.object(lists, "fetch_file", side_effect=fake_fetch):
            row = lists.fetch_snapshot("nakano", entry["url"], Path(tmp) / "x.csv")
            self.assertEqual(row["url"], entry["url"])
            self.assertEqual(row["retrieved_at"], entry["retrieved_at"])
            with patch.object(lists, "fetch_file", return_value={"sha256": "0"}):
                with self.assertRaises(SystemExit):
                    lists.fetch_snapshot("nakano", entry["url"], Path(tmp) / "y.csv")

    def test_download_lists_reads_snapshot_sources_from_assets(self):
        url = "https://example.org/all.csv"

        def fake_snapshot(source_id, url, path):
            path.write_text("業種,施設名称,施設所在地\n美容所,テスト美容室,中野区○○町\n")
            return {"url": url, "sha256": "0" * 64, "retrieved_at": "2026-12-24T05:00:00+00:00"}

        reader = lists.table_reader(None, "中野区", "東京都", "中野区")
        sources = {"nakano": ("中野区", "CC-BY-4.0", lambda: [(url, "p", reader)])}
        with (
            TemporaryDirectory() as tmp,
            patch.object(lists, "SOURCES", sources),
            patch.object(lists, "OUTPUT", Path(tmp)),
            patch.object(lists, "fetch_snapshot", side_effect=fake_snapshot) as snapshot,
            patch.object(lists, "fetch_file") as direct,
        ):
            lists.download_lists()
            self.assertTrue((Path(tmp) / "facility.parquet").exists())
        snapshot.assert_called_once()
        direct.assert_not_called()

    def test_taito_selects_full_list_and_uses_facility_columns(self):
        page = """
            <a href="cleaning.csv">クリーニング所施設一覧</a>
            <a href="riyou_all.csv">理容所施設一覧</a>
            <a href="biyou_all.csv">美容所施設一覧</a>
            <a href="cleaning_all.csv">クリーニング所施設一覧</a>
            <a href="ryokan_all.csv">旅館業施設一覧</a>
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
