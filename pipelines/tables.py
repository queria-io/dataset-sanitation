"""列名で読む一覧（CSV・TSV・Excel）と、BODIK のオープンデータカタログからの取得。

自治体ごとに列の名前と並びが違うので、見出しの名前で列を選ぶ。見出しは先頭の数行に
施設名と所在地の列がそろって出てくる行とする（表題や注記の行を飛ばすため）。
"""

import csv
import io
import json
import re
import time
import unicodedata
from collections.abc import Iterator
from datetime import date, timedelta
from itertools import takewhile
from pathlib import Path
from urllib.parse import quote, urlsplit
from zipfile import Path as ZipPath

import openpyxl
import xlrd
from shared.fetch import fetch

# 出力の列ごとに、配布元が使う見出しの名前（完全一致、空白を除いて比べる）
HEADERS = {
    "name": (
        "①営業所名称",
        "クリーニング名称",
        "店名",
        "名称",
        "営業所名",
        "施設名",
        "施設名称",
        "施設名称１",
        "営業所名称",
        "施設_名称",
        "屋号",
        "施設屋号",
        "営業所屋号",
        "理容所名称",
        "美容所名称",
        "クリーニング所名称",
        "理容所の名称",
        "美容所の名称",
        "クリーニング所の名称",
        "取次所の名称",
        "クリーニングの所名称",
    ),
    "name_detail": ("①営業所名称２", "施設名称２（営業所名）"),
    "address": (
        "②営業所所在地",
        "理容所所在地",
        "美容所所在地",
        "クリーニング所所在地",
        "クリーニング所在地",
        "営業所所在地（移動理容所は営業区域と車両保管場所）",
        "営業所所在地（移動美容所は営業区域と車両保管場所）",
        "営業所所在地（移動理容所にあっては営業区域及び車両保管場所）",
        "営業所所在地（移動美容所にあっては営業区域及び車両保管場所）",
        "施設所在地１",
        "施設住所名称",
        "施設所在地",
        "施設_所在地",
        "施設住所",
        "所在地_連結表記",
        "所在地",
        "営業所所在地",
        "営業所住所",
        "営業所所在地1",
    ),
    "address_detail": ("建物名等(方書)", "施設方書", "ビル名", "施設所在地２", "方書（所在地）", "施設ﾋﾞﾙ名", "施設ビル名", "営業所所在地2", "営業所所在地２"),
    "phone": (
        "TEL1",
        "施設_TEL",
        "⑦営業所電話番号",
        "ＴＥＬ１（公開用）",
        "施設電話",
        "施設電話番号",
        "施設_電話番号",
        "電話番号",
        "ＴＥＬ１",
        "施設TEL",
        "施設ＴＥＬ",
        "営業所電話番号",
        "理容所電話番号",
        "美容所電話番号",
        "クリーニング所電話番号",
    ),
    "confirmed_date": (
        "⑤許可年月日",
        "許可交付日",
        "許可年月日",
        "許可決裁年月日",
        "許可（確認）日",
        "確認年月日",
        "確認日",
        "検査確認日",
        "確認（許可）日",
        "確認通知年月日",
        "許可日",
        "初許可日",
        "検査確認年月日",
        "許可（確認）年月日",
        "許可（登録）日",
    ),
    "permit_number": (
        "検査確認番号",
        "⑥許可番号",
        "検査確認済証",
        "許可（確認）番号",
        "確認番号",
        "指令番号",
        "許可番号",
        "確認通知番号",
        "確認通知書番号",
        "確認済証番号",
        "確認証番号",
        "最新の確認記号及び番号",
        "許可（登録）番号",
    ),
    "business_form": (
        "営業形態",
        "施設（種別）",
        "施設_種別_等",
        "施設種別",
        "③営業の種類２",
        "クリーニング所又は取次所の別",
        "クリーニング種別",
        "クリーニング種別１",
        "営業区分",
        "業種区分",
        "種目",
        "業務種別",
        "クリーニング所形態",
        "種別",
        "区分",
        "業態等",
        "施設（種別）等",
        "詳細業種",
        "営業の種別",
        "営業の種類",
        "旅館業の種別",
        "業種名称",
    ),
    "industry": ("種類", "業種"),
}
CORPORATE_NAME = re.compile(
    r"株式会社|有限会社|合同会社|合資会社|合名会社|一般社団法人|公益社団法人|"
    r"社会福祉法人|学校法人|医療法人|事業協同組合|\(株\)|\(有\)"
)
EXCEL_EPOCH = date(1899, 12, 30)
NOT_FULL = re.compile(r"(新規|廃止|廃業|承継|変更)(施設|届出|開設|許可|一覧|（|】)")


def key(value) -> str:
    return re.sub(r"\s", "", str(value or ""))


def decode(data: bytes) -> str:
    """配布元の文字コードはファイルごとに違う（UTF-16・UTF-8・Shift_JIS）"""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or data[1:2] == b"\x00":
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp932")


def csv_rows(path: Path | ZipPath) -> Iterator[list]:
    """区切りはタブかカンマ。1 行全体を引用符でくくったタブ区切り（目黒区）は中を読み直す"""
    text = decode(path.read_bytes())
    first = text.split("\n", 1)[0]
    delimiter = "\t" if "\t" in first else ","
    for row in csv.reader(io.StringIO(text), delimiter=delimiter):
        if len(row) == 1 and "\t" in row[0]:
            row = next(csv.reader([row[0]], delimiter="\t"))
        yield row


def excel_rows(path: Path, sheet_name: str | None = None) -> Iterator[list]:
    if path.suffix == ".xls":
        workbook = xlrd.open_workbook(path, on_demand=True)
        try:
            for sheet in workbook.sheets():
                if sheet_name and sheet.name != sheet_name:
                    continue
                for index in range(sheet.nrows):
                    yield [
                        int(value) if isinstance(value, float) and value.is_integer() else value
                        for value in sheet.row_values(index)
                    ]
        finally:
            workbook.release_resources()
        return
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            if sheet_name and sheet.title != sheet_name:
                continue
            yield from (list(r) for r in sheet.iter_rows(values_only=True))
    finally:
        workbook.close()


def records(
    path: Path | ZipPath,
    sheet_name: str | None = None,
    *,
    personal_name_column: str | None = None,
    headers: dict[str, tuple[str, ...]] | None = None,
) -> Iterator[dict]:
    """見出しの名前を出力の列名に置き換えた dict を返す。見出しの無いシート・ファイルは何も返さない。

    headers は HEADERS より優先する見出し（出力の列→見出し）。見出しが複数あれば、値を順につなげる。
    """
    rows = (
        excel_rows(path, sheet_name)
        if isinstance(path, Path) and path.suffix in (".xls", ".xlsx", ".xlsm")
        else csv_rows(path)
    )
    columns = None
    owner_index = None
    for row in rows:
        names = [key(c) for c in row]
        found = {
            field: names.index(h)
            for field, heads in HEADERS.items()
            for h in heads
            if h in names
        } | {
            field: tuple(map(names.index, heads))
            for field, heads in (headers or {}).items()
            if set(heads) <= set(names)
        }
        if "name" in found and "address" in found:
            columns = found
            if personal_name_column is not None:
                if personal_name_column not in names:
                    raise ValueError(f"{path.name}: {personal_name_column}の列が見つからない")
                owner_index = names.index(personal_name_column)
            continue
        if columns and any(c not in (None, "") for c in row):
            if owner_index is not None and owner_index < len(row) and columns["name"] < len(row):
                owner = key(unicodedata.normalize("NFKC", str(row[owner_index] or "")))
                name = key(unicodedata.normalize("NFKC", str(row[columns["name"]] or "")))
                if owner and owner in name and not CORPORATE_NAME.search(owner):
                    continue
            yield {field: cell(row, i) for field, i in columns.items()}


def cell(row: list, index: int | tuple[int, ...]):
    if isinstance(index, tuple):
        return "".join(str(cell(row, i) or "").strip() for i in index)
    return row[index] if index < len(row) else None


def preamble(path: Path) -> str:
    """見出しより上にある表題や注記（値が 1 つだけの行）"""
    rows = excel_rows(path) if path.suffix in (".xls", ".xlsx") else csv_rows(path)
    filled = ([c for c in row if c not in (None, "")] for row in rows)
    return "\n".join(str(row[0]) for row in takewhile(lambda row: len(row) == 1, filter(None, filled)))



def normalized_address(value: object) -> str:
    return key(unicodedata.normalize("NFKC", str(value or "")))


def unverified_shared_addresses(path: Path, sheet: str) -> set[str]:
    """施設の所在地が、法人と確認できない開設者の住所と同じ場合を検出する。"""
    rows = excel_rows(path, sheet)
    for row in rows:
        header = [key(value) for value in row]
        if "施設所在地" in header:
            break
    else:
        raise ValueError(f"{sheet}: 施設所在地の見出しが見つからない")
    address = header.index("施設所在地")
    role = "開設者" if "開設者名" in header else "営業者"
    operator = header.index(f"{role}名")
    operator_address = header.index(f"{role}住所（法人のみ）")
    corporation = re.compile(r"株式会社|有限会社|合同会社|合資会社|合名会社|法人|協同組合|\(株\)|\(有\)")
    unsafe = set()
    for row in rows:
        facility = normalized_address(row[address]).removeprefix("北海道")
        owner = normalized_address(row[operator_address]).removeprefix("北海道")
        name = normalized_address(row[operator])
        if owner and owner == facility and not corporation.search(name):
            unsafe.add(facility)
    return unsafe


def to_excel_date(value) -> date | None:
    """Excel の日付のシリアル値（数値のまま入っているもの）"""
    if isinstance(value, (int, float)) and 1 < value < 80000:
        return EXCEL_EPOCH + timedelta(days=int(value))
    return None


# ---- カタログ ----

BODIK_API = "https://data.bodik.jp/api/3"
FORMATS = ("csv", "xlsx")


def latest_full(resources: list[dict]) -> dict | None:
    """新規・廃止などの差分の一覧を除き、いちばん新しい全件一覧"""
    candidates = [
        r
        for r in resources
        if (r.get("format") or "").lower().strip(".") in FORMATS
        and not NOT_FULL.search(r.get("name") or "")
    ]
    return max(
        candidates,
        key=lambda r: r.get("last_modified") or r.get("created") or "",
        default=None,
    )


def pace_bodik(url: str) -> None:
    """同じカタログへ短時間にリクエストを集中させない"""
    if urlsplit(url).hostname == "data.bodik.jp":
        time.sleep(2)


def bodik_resources(package: str, user_agent: str) -> list[dict]:
    url = f"{BODIK_API}/action/package_show?id={quote(package)}"
    pace_bodik(url)
    return json.loads(fetch(url, user_agent=user_agent))["result"]["resources"]


def bodik_packages(packages: list[str], user_agent: str) -> list[tuple[str, str, dict]]:
    """BODIK の CKAN から、パッケージごとに最新の全件一覧を (ファイルの URL, 掲載ページ, リソース)"""
    found = []
    for package in packages:
        resource = latest_full(bodik_resources(package, user_agent))
        if resource is None:
            raise SystemExit(f"{package}: 全件一覧のリソースが無い")
        found.append(
            (resource["url"], f"https://data.bodik.jp/dataset/{package}", resource)
        )
    return found
