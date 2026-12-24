from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from pipelines import chiyoda, lists


def page(rows, text=""):
    result = Mock()
    result.extract_tables.return_value = [rows]
    result.extract_text.return_value = text
    return result


class ChiyodaTests(TestCase):
    def test_reads_latest_complete_month_and_keeps_blank_date(self):
        html = "".join(
            f'<a href="/r{month}{kind}.pdf">一覧</a>'
            for month in ("802", "712")
            for kind in ("riyojo", "biyojo", "cleaning")
        )
        with patch.object(lists, "fetch", return_value=html.encode()):
            files = lists.SOURCES["chiyoda"][2]()
        self.assertEqual(len(files), 3)
        [reader] = [read for url, _, read in files if url.endswith("/r802biyojo.pdf")]
        with patch.object(chiyoda.pdfplumber, "open") as pdf:
            pdf.return_value.__enter__.return_value.pages = [
                page(
                    [
                        ["確認日", "施設名称", "施設所在地", "施設ビル名", "電話番号"],
                        ["令和8年1月1日", "施設Ａ", "○○町", "", "1234-5678"],
                    ],
                    "美容所施設一覧\n令和8年1月1日",
                ),
                page([["", "施設\nＢ", "千代田区○○町", "テスト\nビル", ""]]),
            ]
            first, last = reader(Path("test.pdf"))
        self.assertEqual(first["as_of_date"], date(2026, 2, 28))
        self.assertEqual(first["confirmed_date"], date(2026, 1, 1))
        self.assertEqual(first["phone"], "03-1234-5678")
        self.assertIsNone(last["confirmed_date"])
        self.assertEqual(last["name"], "施設Ｂ")
        self.assertEqual(last["address"], "東京都千代田区○○町 テストビル")

    def test_rejects_missing_cells_or_unmatched_dates(self):
        for row in (["施設Ａ", "○○町", "", ""], ["施設Ａ", "○○町", "", "", ""]):
            with self.subTest(row=row), patch.object(chiyoda.pdfplumber, "open") as pdf:
                pdf.return_value.__enter__.return_value.pages = [
                    page(
                        [
                            [
                                "施設名称",
                                "施設所在地",
                                "施設ビル名",
                                "電話番号",
                                "確認日",
                            ],
                            row,
                        ],
                        "理容所施設一覧\n令和8年1月1日",
                    )
                ]
                with self.assertRaises(ValueError):
                    list(
                        chiyoda.read(
                            "理容所",
                            date(2026, 1, 31),
                            lists.to_date,
                            lists.phone_number,
                            Path("test.pdf"),
                        )
                    )
