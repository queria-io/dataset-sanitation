"""千代田区の月末時点の一覧。PDF の罫線で折り返しを含む施設ごとの行を読む。"""

import calendar
import re
from collections.abc import Iterator
from datetime import date
from functools import partial
from pathlib import Path

import pdfplumber

PAGE = "https://www.city.chiyoda.lg.jp/koho/kurashi/kankyoese/egyo/shisetsu.html"
KINDS = {"riyojo": "理容所", "biyojo": "美容所", "cleaning": "クリーニング所"}
DATES = re.compile(r"(?:昭和|平成|令和)(?:元|\d+)年\d+月\d+日")


def files(page_links, to_date, phone_number):
    links = page_links(PAGE, r"/r(\d+)(\d{2})(riyojo|biyojo|cleaning)\.pdf$")
    by_month = {}
    for url, match in links:
        year, month = 2018 + int(match[1]), int(match[2])
        day = date(year, month, calendar.monthrange(year, month)[1])
        by_month.setdefault(day, {})[KINDS[match[3]]] = url
    if not by_month or by_month[max(by_month)].keys() != set(KINDS.values()):
        raise SystemExit(f"{PAGE}: 最新月の3業種の一覧がそろいません")
    latest = max(by_month)
    return [
        (url, PAGE, partial(read, kind, latest, to_date, phone_number))
        for kind, url in by_month[latest].items()
    ]


def read(kind, as_of, to_date, phone_number, path: Path) -> Iterator[dict]:
    expected = {"施設名称", "施設所在地", "施設ビル名", "電話番号", "確認日"}
    if kind == "クリーニング所":
        expected.add("施設（種別）")
    with pdfplumber.open(path) as pdf:
        if not pdf.pages:
            raise ValueError(f"{path}: PDF にページがありません")
        for number, page in enumerate(pdf.pages, 1):
            label = f"{path} p.{number}"
            text = page.extract_text()
            tables = page.extract_tables()
            if len(tables) != 1 or not tables[0]:
                raise ValueError(f"{label}: 一覧表を特定できません")
            rows = tables[0]
            if number == 1:
                header = rows.pop(0)
                if (
                    f"{kind}施設一覧" not in text
                    or set(header) != expected
                    or len(header) != len(expected)
                ):
                    raise ValueError(f"{label}: 表題または見出しが異なります")
            if not rows or any(len(row) != len(header) or None in row for row in rows):
                raise ValueError(f"{label}: 表の行または列が欠けています")
            # 確認日が空欄の施設もあるため、日付は行の抽出には使わず照合に使う。
            dates = [row[header.index("確認日")] for row in rows]
            if [day for day in dates if day] != DATES.findall(text):
                raise ValueError(f"{label}: 表と本文の確認日が一致しません")
            for row in rows:
                r = dict(
                    zip(header, (s.replace("\n", "").strip() for s in row), strict=True)
                )
                if not r["施設名称"] or not r["施設所在地"]:
                    raise ValueError(f"{label}: 名称または所在地がありません")
                address = (
                    r["施設所在地"].removeprefix("東京都").removeprefix("千代田区")
                )
                yield {
                    "facility_type": kind,
                    "business_form": r.get("施設（種別）"),
                    "name": r["施設名称"],
                    "address": f"東京都千代田区{address} {r['施設ビル名']}".strip(),
                    "phone": phone_number(r["電話番号"], "03"),
                    "confirmed_date": to_date(r["確認日"]),
                    "jurisdiction": "千代田区",
                    "as_of_date": as_of,
                }
