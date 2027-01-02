"""都道府県・市区が公開する理容所・美容所・クリーニング所・旅館業・公衆浴場・興行場の施設の一覧を取得し、1 つの形にそろえる。

配布元ごとに掲載ページから最新の全件一覧のリンクを読み取り、ファイルを取得して行を取り出す。
開設者の氏名（個人名）は取り込まない。

出力:
- data/facility.parquet（1 行が 1 施設。列は COLUMNS）
- data/source_file.parquet（取得したファイルの記録）
"""

import calendar
import csv
import hashlib
import io
import json
import logging
import re
import tempfile
import time
import zipfile
from collections.abc import Callable, Iterator
from datetime import date, datetime, timezone
from functools import cache, partial
from html import unescape
from pathlib import Path
from unicodedata import normalize as normalize_unicode
from urllib.parse import quote, unquote, urlencode, urljoin, urlsplit
from urllib.request import Request

import duckdb
import openpyxl
from shared.fetch import fetch, fetch_file, request

from pipelines import chiyoda, tables
from pipelines.source_file import write_source_files

logger = logging.getLogger("pipelines")

USER_AGENT = "dataset-sanitation (+https://github.com/queria-io/dataset-sanitation)"
OUTPUT = Path("data")

COLUMNS = {
    "source_id": "VARCHAR",
    "publisher": "VARCHAR",
    "facility_type": "VARCHAR",
    "business_form": "VARCHAR",
    "name": "VARCHAR",
    "address": "VARCHAR",
    "phone": "VARCHAR",
    "permit_number": "VARCHAR",
    "confirmed_date": "DATE",
    "jurisdiction": "VARCHAR",
    "as_of_date": "DATE",
    "license_id": "VARCHAR",
    "source_url": "VARCHAR",
    "source_sha256": "VARCHAR",
    "source_row": "INTEGER",
}

TYPES = {"理容所", "美容所", "クリーニング所", "旅館", "公衆浴場", "興行場"}
ERA = {
    "M": 1867,
    "T": 1911,
    "S": 1925,
    "H": 1988,
    "R": 2018,
    "明治": 1867,
    "大正": 1911,
    "昭和": 1925,
    "平成": 1988,
    "令和": 2018,
}
WAREKI = re.compile(
    r"(明治|大正|昭和|平成|令和|[MTSHR])[\s,]*(\d+|元)\s*[.年,]\s*(\d+)\s*[.月,]\s*(\d+)"
)


def to_date(value) -> date | None:
    """和暦（R08.09.30・S39.12.4・昭和37年11月1日）・西暦の文字列・Excel の日付を日付にする。読めなければ None"""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if excel := tables.to_excel_date(value):
        return excel
    text = str(value or "").translate(
        str.maketrans("０１２３４５６７８９．", "0123456789.")
    )
    if m := WAREKI.search(text):
        era, year, month, day = m.groups()
        try:
            return date(
                ERA[era] + (1 if year == "元" else int(year)), int(month), int(day)
            )
        except ValueError:
            return None
    text = re.sub(r"\s+\d{1,2}:\d{2}(:\d{2})?$", "", text.strip())
    if m := re.fullmatch(r"(\d{4})[-/年.]?\s*(\d{1,2})[-/月.]?\s*(\d{1,2})日?", text):
        try:
            return date(*map(int, m.groups()))
        except ValueError:
            return None
    return None


def clean(value) -> str | None:
    text = re.sub(r"\s+", " ", str(value)).strip() if value is not None else ""
    return text or None


def page_links(url: str, pattern: str) -> list[tuple[str, re.Match]]:
    """掲載ページのリンクのうち pattern に合うものを (絶対 URL, マッチ) で返す"""
    page = fetch(url, user_agent=USER_AGENT).decode("utf-8", errors="replace")
    # <base href> があればリンクはそこから読む（大阪市）
    base = re.search(r'<base\s[^>]*href=["\']([^"\']+)["\']', page, re.IGNORECASE)
    root = urljoin(url, base[1]) if base else url
    found = {}
    for href in re.findall(r'href=["\']([^"\']+)["\']', page):
        if m := re.search(pattern, href):
            found.setdefault(urljoin(root, href), m)
    return list(found.items())


def ckan_resources(api: str, package: str) -> list[dict]:
    body = fetch(f"{api}/action/package_show?id={package}", user_agent=USER_AGENT)
    return json.loads(body)["result"]["resources"]


def ckan_search(api: str, query: str) -> list[dict]:
    body = fetch(
        f"{api}/action/package_search?q={quote(query)}&rows=100", user_agent=USER_AGENT
    )
    return json.loads(body)["result"]["results"]


def excel_rows(path: Path) -> Iterator[dict]:
    """見出しの行（「番号」で始まる行）より下を、見出しの名前の dict で返す。シートごとに見出しを探す"""
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    for sheet in workbook.worksheets:
        header = None
        for row in sheet.iter_rows(values_only=True):
            if header is None:
                if row and clean(row[0]) in ("番号", "No", "No.", "№"):
                    header = [clean(c) or "" for c in row]
                continue
            if any(c is not None for c in row):
                yield dict(zip(header, row, strict=False))


def pick(row: dict, *suffixes: str):
    """見出しが suffixes のどれかで終わる列の値（「美容所名称」「理容所名称」を同じに読む）"""
    for key, value in row.items():
        if key and any(key.endswith(s) for s in suffixes):
            return value
    return None


# ---- 配布元ごとの読み方。どれも (ファイルの URL, 掲載ページ, 行の取り出し) の列を返す ----

Reader = Callable[[Path], Iterator[dict]]
#: assets.queria.io に置くファイル。(ファイルの URL, 掲載ページ, 種類, 基準日)。種類と基準日は、行や中身から読むときは None
SnapshotFile = tuple[str, str, str | None, date | None]

NAGANO_PAGE = (
    "https://www.pref.nagano.lg.jp/shokusei/kenko/shokuhin/seikatsu/opendata.html"
)

def nagano() -> list[tuple[str, str, Reader]]:
    """長野県（長野市・松本市を除く）。毎月の CSV（UTF-8）。列の並びは種類ごとに少し違うので位置で読む"""
    links = page_links(NAGANO_PAGE, r"/(\d{8})(barber|beauty|cleaning|hotel)\.csv$")
    latest = max(m.group(1) for _, m in links)

    def reader(path: Path) -> Iterator[dict]:
        rows = list(csv.reader(io.StringIO(path.read_bytes().decode("utf-8-sig"))))
        header = rows[0]
        last = len(header) - 1  # 管轄名称
        form = header.index("旅館業の種別") if "旅館業の種別" in header else None
        for r in rows[1:]:
            if len(r) < len(header) or (facility_type := facility_type_of(r[2])) is None:
                continue
            address = " ".join(x for x in r[5 : form or last - 1] if x.strip())
            city = r[4]
            # 所在地に郡名の無い行がある（「宮田村…」）。区市町村の列から郡名を足す
            if (
                "郡" in city
                and not address.startswith(city)
                and address.startswith(city.split("郡", 1)[1])
            ):
                address = city.split("郡", 1)[0] + "郡" + address
            yield {
                "facility_type": facility_type,
                "business_form": clean(r[form]) if form else None,
                "name": r[3],
                "address": f"長野県{address}",
                "confirmed_date": to_date(r[last - 1]),
                "jurisdiction": r[last],
                "as_of_date": to_date(r[1]),
            }

    return [(url, NAGANO_PAGE, reader) for url, m in links if m.group(1) == latest]


YOKOHAMA_PAGE = "https://www.city.yokohama.lg.jp/kurashi/sumai-kurashi/seikatsu/kaiteki/kankyodata.html"


def yokohama() -> list[tuple[str, str, Reader]]:
    """横浜市。種類ごとの zip に区ごとの TSV か CSV。電話番号は市外局番の無い 7 桁"""
    links = page_links(YOKOHAMA_PAGE, r"/(\d{8})(riyou|biyou|cleaning|ryokan|yokujyou|kougyoujyou)\.zip$")
    latest = max(m.group(1) for _, m in links)
    as_of = to_date(latest)

    def reader(path: Path) -> Iterator[dict]:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if not info.filename.lower().endswith(".csv"):
                    continue
                text = tables.decode(archive.read(info))
                delimiter = "\t" if "\t" in text.split("\n", 1)[0] else ","
                for r in csv.DictReader(io.StringIO(text), delimiter=delimiter):
                    if clean(r.get("業種")) not in TYPES:
                        continue
                    phone = re.sub(r"\D", "", r.get("施設電話番号") or "")
                    yield {
                        "facility_type": clean(r["業種"]),
                        "business_form": clean(r.get("詳細業種"))
                        if r.get("詳細業種") != r.get("業種")
                        else None,
                        "name": clean(
                            " ".join(
                                x for x in (r.get("施設名称"), r.get("施設名称２")) if x
                            )
                        ),
                        "address": f"神奈川県{clean(r.get('施設所在地'))}",
                        "phone": f"045{phone}" if len(phone) == 7 else phone or None,
                        "permit_number": clean(r.get("許可番号")),
                        "confirmed_date": to_date(r.get("許可等年月日")),
                        "jurisdiction": "横浜市",
                        "as_of_date": as_of,
                    }

    return [(url, YOKOHAMA_PAGE, reader) for url, m in links if m.group(1) == latest]


GIFU_API = "https://gifu-opendata.pref.gifu.lg.jp/api/3"
GIFU_FULL = re.compile(
    r"^(理容所|美容所|旅館)(?:業許可|全?届出)施設一覧表（(令和\d+年\d+月\d+日)現在）$"
)


def gifu_reader(prefix: str, jurisdiction: str, as_of: date | None) -> Reader:
    def reader(path: Path) -> Iterator[dict]:
        for r in excel_rows(path):
            name = clean(pick(r, "所名称"))
            if not name:
                continue
            address = clean(pick(r, "所所在地"))
            yield {
                "facility_type": prefix,
                "name": name,
                "address": address
                if address and address.startswith("岐阜県")
                else f"岐阜県{address or ''}",
                "phone": clean(pick(r, "電話番号")),
                "confirmed_date": to_date(pick(r, "確認年月日")),
                "jurisdiction": jurisdiction,
                "as_of_date": as_of,
            }

    return reader


def gifu_lodging_reader(jurisdiction: str, as_of: date | None) -> Reader:
    return require_facilities(
        table_reader(
            "旅館", jurisdiction, "岐阜県", as_of=as_of, use_industry_as_form=True,
            headers={"business_form": ("営業種別",)},
        ),
        f"{jurisdiction}: 旅館",
    )


def gifu_latest(
    packages: list[str], jurisdiction: str
) -> list[tuple[str, str, Reader]]:
    """CKAN のパッケージのうち、種類ごとに最新の全件一覧（新規届出の一覧は除く）"""
    best: dict[str, tuple[date, str, str]] = {}
    for package in packages:
        for resource in ckan_resources(GIFU_API, package):
            if not (m := GIFU_FULL.match(resource["name"].strip())):
                continue
            as_of = to_date(m.group(2))
            if as_of and (m.group(1) not in best or as_of > best[m.group(1)][0]):
                best[m.group(1)] = (
                    as_of,
                    resource["url"],
                    f"https://gifu-opendata.pref.gifu.lg.jp/dataset/{package}",
                )
    return [
        (url, page, gifu_lodging_reader(jurisdiction, as_of) if kind == "旅館" else gifu_reader(kind, jurisdiction, as_of))
        for kind, (as_of, url, page) in best.items()
    ]


def gifu() -> list[tuple[str, str, Reader]]:
    """岐阜県（岐阜市を除く）は年ごとのパッケージ「…一覧（YYYY）」、岐阜市は台帳ごとに 1 つのパッケージ"""
    files = []
    for title in ("理容所・美容所届出施設一覧", "旅館業許可施設一覧表"):
        packages = [
            p["name"]
            for p in ckan_search(GIFU_API, title)
            if re.fullmatch(rf"{title}（\d{{4}}[）)]", p["title"].strip())
        ]
        # 年の初めは新しい年のパッケージに全件一覧がまだ無い
        files += gifu_latest(sorted(packages)[-2:], "岐阜県")
    return files + gifu_latest(["c212016-075", "c212016-077"], "岐阜市")


def place(address: str | None, prefecture: str, city: str | None = None) -> str | None:
    """都道府県（と市区町村）の抜けた所在地に足す"""
    if not address:
        return address
    if city in ("札幌市", "宇都宮市"):
        address = address.removeprefix(prefecture)
    elif address.startswith(prefecture):
        return address
    # 市名の一部が欠けた表記と、市名の前に余分な文字が入った表記を補正する。
    if city == "札幌市" and address.startswith("札幌中央区"):
        address = address.replace("札幌中央区", "札幌市中央区", 1)
    if city == "宇都宮市" and address.startswith("今宇都宮市"):
        address = address.removeprefix("今")
    if city and not address.startswith(city):
        address = city + address
    return prefecture + address


def phone_number(value, area_code: str | None) -> str | None:
    """市外局番の無い番号（四日市市の「345-2783」）に足す。携帯の番号もそのまま残す"""
    phone = clean(value)
    if not phone:
        return None
    phone = phone.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    digits = re.sub(r"[^0-9]", "", phone)
    if not digits:
        return None
    if area_code and len(digits) == 10 - len(area_code) and not digits.startswith("0"):
        return f"{area_code}-{phone}"
    return phone


def table_reader(
    kind: str | None,
    jurisdiction: str,
    prefecture: str,
    city: str | None = None,
    area_code: str | None = None,
    as_of: date | None = None,
    include_address_detail: bool = False,
    sheet_name: str | None = None,
    use_industry_as_form: bool = False,
    personal_name_column: str | None = None,
    headers: dict[str, tuple[str, ...]] | None = None,
) -> Reader:
    """指定した業種を読む。kind が None の場合は行の業種から判定する"""

    def reader(path: Path | zipfile.Path) -> Iterator[dict]:
        for r in tables.records(
            path, sheet_name, personal_name_column=personal_name_column, headers=headers
        ):
            name = clean(r.get("name"))
            address = clean(r.get("address"))
            form = clean(r.get("business_form"))
            industry = clean(r.get("industry")) or ""
            if use_industry_as_form and not form:
                form = industry or None
            if "無店舗" in industry or industry.startswith("移動"):
                continue
            facility_type = kind
            if facility_type is None:
                industry = industry or form or ""
                if industry.startswith("クリーニング業"):
                    facility_type = "クリーニング所"
                    form = industry
                else:
                    facility_type = facility_type_of(industry)
            if (
                not name
                or not address
                or address == "移動"
                or not facility_type
                or (form and ("無店舗" in form or form.startswith("移動")))
            ):
                continue
            detail = clean(r.get("name_detail"))
            if detail and detail != name:
                name = f"{name} {detail}"
            if (
                include_address_detail
                and (address_detail := clean(r.get("address_detail")))
                and not address.endswith(address_detail)
            ):
                address = f"{address} {address_detail}"
            yield {
                "facility_type": facility_type,
                "business_form": form,
                "name": name,
                "address": place(address, prefecture, city),
                "phone": phone_number(r.get("phone"), area_code),
                "permit_number": clean(r.get("permit_number")),
                "confirmed_date": to_date(r.get("confirmed_date")),
                "jurisdiction": jurisdiction,
                "as_of_date": as_of,
            }

    return reader


KINDS = {"理容": "理容所", "美容": "美容所", "クリーニング": "クリーニング所"}
LODGING_KINDS = {"旅館業": "旅館", "公衆浴場業": "公衆浴場", "興行場業": "興行場"}


def facility_type_of(industry: str) -> str | None:
    """行の業種（「美容所」「美容」「旅館業」）を施設の種類にそろえる"""
    return industry if industry in TYPES else (KINDS | LODGING_KINDS).get(industry)


def file_links(page: str, *, heading: str | None = None) -> list[tuple[str, str]]:
    """直接配布する一覧の URL と表示名。"""
    options = {"retries": 0} if urlsplit(page).hostname == "opendata.pref.shizuoka.jp" else {}
    html = tables.decode(fetch(page, user_agent=USER_AGENT, **options))
    links = []
    if heading is not None:
        sections = re.split(r"<h2\b[^>]*>(.*?)</h2\s*>", html, flags=re.I | re.S)
        html = next((
            body for title, body in zip(sections[1::2], sections[2::2], strict=True)
            if unescape(re.sub(r"<[^>]*>", "", title)).strip() == heading
        ), "")
    for attrs, body in re.findall(r"<a\s+([^>]+)>(.*?)</a\s*>", html, re.I | re.S):
        href = re.search(r"""(?:^|\s)href\s*=\s*["']([^"']+)["']""", attrs)
        if not href:
            continue
        url = urljoin(page, unescape(href[1]))
        if urlsplit(url).scheme in ("http", "https"):
            links.append((url, unescape(re.sub(r"<[^>]*>", "", body)).strip()))
    return links


def register_date(text: str) -> date | None:
    """一覧の表題に含まれる基準日。年月だけの表記は月末と明記された場合に限る。"""
    text = re.sub(r"\s+|[（(]\d{4}年[）)]", "", text)
    if day := to_date(text):
        return day
    if match := re.search(r"(?<!\d)\d{4}[-/年]\d{1,2}[-/月]\d{1,2}(?!\d)", text):
        return to_date(match[0])
    if match := re.search(r"((?:(?:令和|R)(?:\d+|元)|\d{4})年\d{1,2}月)末", text):
        if first := to_date(match[1] + "1日"):
            return first.replace(day=calendar.monthrange(first.year, first.month)[1])
    return None


def full_list_links(page: str, *, heading: str | None = None) -> list[tuple[str, str, str, date | None]]:
    """全候補の基準日が分かる場合だけ新しい順に並べ、同日は掲載順を保つ。"""
    files = []
    for url, title in file_links(page, heading=heading):
        path = unquote(urlsplit(url).path)
        if not path.lower().endswith((".csv", ".xls", ".xlsx", ".tsv")):
            continue
        if re.search("新規|廃止|廃業|承継|変更", title + path):
            continue
        as_of = register_date(title) or register_date(Path(path).name)
        files.append((url, title, path, as_of))
    if all(day is not None for _, _, _, day in files):
        files.sort(key=lambda item: item[3], reverse=True)
    return files


def linked_files(
    page: str,
    patterns: dict[str | None, str] | list[tuple[str, str]],
    jurisdiction: str,
    prefecture: str,
    city: str | None = None,
    include_address_detail: bool = False,
    area_code: str | None = None,
    personal_name_column: str | None = None,
    headers: dict[str, tuple[str, ...]] | None = None,
    use_industry_as_form: bool = False,
    date_in_file: bool = False,
) -> list[tuple[str, str, Reader]]:
    """全件一覧を業種ごとに差し替える、または新しい順に並べる掲載ページ。date_in_file は基準日をファイルの表題から読む。"""
    links = full_list_links(page)
    files = []
    for kind, pattern in (patterns.items() if isinstance(patterns, dict) else patterns):
        for url, title, path, as_of in links:
            if re.search(pattern, title) or re.search(pattern, path):
                read = partial(
                    table_reader, KINDS.get(kind, kind), jurisdiction, prefecture, city,
                    area_code=area_code, include_address_detail=include_address_detail,
                    personal_name_column=personal_name_column, headers=headers,
                    use_industry_as_form=use_industry_as_form,
                )
                reader = with_file_date(as_of, read) if date_in_file else read(as_of=as_of)
                files.append((url, page, require_facilities(reader, url)))
                break
        else:
            raise SystemExit(f"{page}: {kind or jurisdiction}の全件一覧が見つからない")
    return files


def bodik(
    jurisdiction: str,
    prefecture: str,
    packages: dict[str, str],
    city: str | None = None,
    area_code: str | None = None,
) -> Callable[[], list[tuple[str, str, Reader]]]:
    """BODIK に載る自治体の一覧。packages はパッケージ名→種類（理容・美容・クリーニング）"""

    def files() -> list[tuple[str, str, Reader]]:
        found = tables.bodik_packages(list(packages), USER_AGENT)
        return [
            (
                url,
                page,
                table_reader(
                    KINDS[kind],
                    jurisdiction,
                    prefecture,
                    city,
                    area_code,
                    to_date(
                        re.sub(
                            r"\d{4}\((令和\d+)\)年", r"\1年", resource.get("name") or ""
                        )
                    ),
                ),
            )
            for (url, page, resource), kind in zip(
                found, packages.values(), strict=True
            )
        ]

    return files


def require_facilities(reader: Reader, label: str) -> Reader:
    """業種ごとの全件一覧が空なら収録を止める"""

    def read(path: Path) -> Iterator[dict]:
        rows = reader(path)
        first = next(rows, None)
        if first is None:
            raise SystemExit(f"{label}: 一覧に施設が見つからない")
        yield first
        yield from rows

    return read


def bodik_grouped(
    jurisdiction: str,
    prefecture: str,
    package: str,
    resource_types: dict[str, str],
    headers: dict[str, tuple[str, ...]] | None = None,
) -> Callable[[], list[tuple[str, str, Reader]]]:
    """複数の業種が載るパッケージから、見出しで指定した全件一覧を取得する"""
    page = f"https://data.bodik.jp/dataset/{package}"

    def files() -> list[tuple[str, str, Reader]]:
        resources = tables.bodik_resources(package, USER_AGENT)
        found = []
        for name, kind in resource_types.items():
            resource = tables.latest_full(
                [r for r in resources if (r.get("name") or "").strip() == name]
            )
            if resource is None:
                raise SystemExit(f"{package}: {name} が見つからない")
            description = resource.get("description") or ""
            month_end = re.search(r"((?:令和\d{1,2}|\d{4})年\d{1,2}月)末", description)
            as_of = to_date(description)
            if month_end:
                first = to_date(month_end[1] + "1日")
                if first:
                    as_of = first.replace(
                        day=calendar.monthrange(first.year, first.month)[1]
                    )
            reader = table_reader(
                KINDS.get(kind, kind), jurisdiction, prefecture, city=jurisdiction,
                as_of=as_of, headers=headers,
            )
            found.append(
                (
                    resource["url"],
                    page,
                    require_facilities(reader, f"{package}: {name}"),
                )
            )
        return found

    return files


def toyonaka() -> list[tuple[str, str, Reader]]:
    package = "272035_sanitation_business"
    resources = tables.bodik_resources(package, USER_AGENT)
    resource = tables.latest_full(
        [r for r in resources if (r.get("name") or "").strip() == "全施設一覧（csv）"]
    )
    if resource is None:
        raise SystemExit(f"{package}: 全施設一覧（csv）が見つからない")
    as_of = to_date(resource.get("description"))
    return [
        (
            resource["url"],
            f"https://data.bodik.jp/dataset/{package}",
            table_reader(None, "豊中市", "大阪府", as_of=as_of),
        )
    ]


MAEBASHI_LISTS = {
    "理容所": "理容所", "美容所": "美容所", "クリーニング所": "クリーニング所",
    "公衆浴場": "公衆浴場", "旅館": "旅館業",
}


def maebashi() -> list[tuple[str, str, Reader]]:
    package = "102016_eiseikensa02"
    archives = []
    for resource in tables.bodik_resources(package, USER_AGENT):
        if (resource.get("format") or "").lower() != "zip":
            continue
        name = (resource.get("name") or "").strip()
        if not name.startswith("生活衛生営業施設一覧"):
            continue
        if as_of := to_date(resource.get("description")):
            archives.append((as_of, resource["url"]))
    if not archives:
        raise SystemExit(f"{package}: 基準日付きの全件一覧が見つからない")
    as_of, url = max(archives)

    def reader(path: Path) -> Iterator[dict]:
        with zipfile.ZipFile(path, metadata_encoding="cp932") as archive:
            for kind, title in MAEBASHI_LISTS.items():
                members = [
                    name
                    for name in archive.namelist()
                    if Path(name).suffix.lower() == ".csv"
                    and re.match(rf"^\d*{title}施設一覧", Path(name).name)
                ]
                if len(members) != 1:
                    raise SystemExit(f"{package}: {kind}の一覧が一つに定まらない")
                load = table_reader(
                    kind, "前橋市", "群馬県", city="前橋市", as_of=as_of,
                    headers={"business_form": ("営業種別",)},
                )
                rows = iter(load(zipfile.Path(archive, members[0])))
                first = next(rows, None)
                if first is None:
                    raise SystemExit(f"{package}: {kind}の一覧に施設が見つからない")
                yield first
                yield from rows

    return [(url, f"https://data.bodik.jp/dataset/{package}", reader)]


HAMAMATSU = {
    "riyoujyo": ("理容", 11926),
    "biyoujyo": ("美容", 12894),
    "cleaning_ippan": ("クリーニング", 12945),
    "cleaning_toritugi": ("クリーニング", 12944),
}
AICHI_PAGE = "https://www.pref.aichi.jp/soshiki/eisei/opendata-kankyo.html"
AICHI_KINDS = ("理容所", "美容所", "クリーニング所", "旅館業", "公衆浴場", "興行場")


def name_blank_headers(row: list[str]) -> list[str]:
    """空の見出しに、左の見出しに「２」を付けた名前を付ける"""
    return [name.strip() or f"{row[i - 1]}２" if i else name for i, name in enumerate(row)]


def aichi_files() -> list[SnapshotFile]:
    """愛知県の業種ごとの全件一覧。基準日はリンクの文言にあるので、目録に残す"""
    links = full_list_links(AICHI_PAGE)
    files = []
    for title in AICHI_KINDS:
        found = [(url, as_of) for url, text, _, as_of in links if text.startswith(f"{title}一覧")]
        if not found:
            raise SystemExit(f"愛知県: {title}の全件一覧が見つからない")
        url, as_of = found[0]
        files.append((url, AICHI_PAGE, LODGING_KINDS.get(title, title), as_of))
    return files


def read_aichi(kind: str, as_of: date | None, path: Path) -> Iterator[dict]:
    """番号と所在地が 2 列に分かれ、右側の列の見出しは空になっている"""
    rows = [name_blank_headers(row) if "施設名称" in row else row for row in tables.csv_rows(path)]
    number = "許可番号" if any("許可番号" in row for row in rows) else "確認番号"
    named = path.with_name(f"{path.stem}_named.csv")
    with named.open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows(rows)
    reader = table_reader(
        kind, "愛知県", "愛知県", as_of=as_of, include_address_detail=True,
        headers={"permit_number": (number, f"{number}２")},
    )
    yield from reader(named)


def aichi_prefecture() -> list[tuple[str, str, Reader]]:
    return [
        (f["url"], f["page_url"],
         require_facilities(partial(read_aichi, f["kind"], snapshot_as_of(f)), f"愛知県: {f['kind']}"))
        for f in snapshot("aichi_prefecture")["files"]
    ]


HAMAMATSU_PERMITS = {
    "ryokangyoudaityou": ("旅館", 12513),
    "kousyuyokujyo": ("公衆浴場", 12512),
    "kougyoujyo": ("興行場", 12516),
}


def hamamatsu() -> list[tuple[str, str, Reader]]:
    """浜松市。静岡県オープンデータカタログに載る、決まった URL の CSV（毎月置き換わる）"""
    return [
        (
            f"https://static.hamamatsu.odpf.net/opendata/v01/{name}/{name}.csv",
            f"https://opendata.pref.shizuoka.jp/dataset/{package}.html",
            table_reader(KINDS[kind], "浜松市", "静岡県"),
        )
        for name, (kind, package) in HAMAMATSU.items()
    ]


def hamamatsu_permits() -> list[tuple[str, str, Reader]]:
    """浜松市の旅館業・公衆浴場・興行場の台帳。理容所などと同じ場所に置かれる"""
    return [
        (
            f"https://static.hamamatsu.odpf.net/opendata/v01/{name}/{name}.csv",
            f"https://opendata.pref.shizuoka.jp/dataset/{package}.html",
            require_facilities(
                table_reader(
                    kind, "浜松市", "静岡県", include_address_detail=True,
                    headers={"address_detail": ("施設_方書",)},
                ),
                f"浜松市: {kind}",
            ),
        )
        for name, (kind, package) in HAMAMATSU_PERMITS.items()
    ]


HIMEJI_API = "https://city.himeji.gkan.jp/gkan/api/3"
HIMEJI_LISTS = {
    "理容所一覧": "理容所", "美容所一覧": "美容所", "クリーニング所一覧": "クリーニング所",
    "旅館業一覧": "旅館", "公衆浴場一覧": "公衆浴場", "興行場一覧": "興行場",
}


def himeji_files() -> list[SnapshotFile]:
    """姫路市。毎月 10 日時点の全件が業種ごとのページに積まれるので、最も新しい日付のものを選ぶ"""
    packages = {p["title"]: p for p in ckan_search(HIMEJI_API, "一覧")}
    files = []
    for title, kind in HIMEJI_LISTS.items():
        dated = [
            (as_of, resource["url"])
            for resource in packages.get(title, {}).get("resources", [])
            if "全件" in resource["name"] and (as_of := register_date(resource["name"]))
        ]
        if not dated:
            raise SystemExit(f"姫路市: {title}の全件が見つからない")
        as_of, url = max(dated)
        page = f"https://city.himeji.gkan.jp/gkan/dataset/{packages[title]['name']}"
        files.append((url, page, kind, as_of))
    return files


def himeji_city() -> list[tuple[str, str, Reader]]:
    return [
        (f["url"], f["page_url"], require_facilities(
            table_reader(
                f["kind"], "姫路市", "兵庫県", city="姫路市", area_code="079",
                as_of=snapshot_as_of(f), include_address_detail=True,
                use_industry_as_form=f["kind"] in LODGING_KINDS.values(),
                headers={"address_detail": ("方書",)},
            ),
            f"姫路市: {f['kind']}",
        ))
        for f in snapshot("himeji_city")["files"]
    ]


UTSUNOMIYA_PERMITS = {
    "ryokanhoterushisetsuichiran": ("旅館", "旅館・ホテル"),
    "kanishukushoshisetsuichiran": ("旅館", "簡易宿所"),
    "koushuuyokujoushisetsuichiran": ("公衆浴場", None),
    "kougyoujoushisetsuichiran": ("興行場", None),
}


def utsunomiya_permits() -> list[tuple[str, str, Reader]]:
    """宇都宮市の旅館業・公衆浴場・興行場。旅館・ホテルと簡易宿所はファイルで分かれる"""

    def read(path: Path, *, reader: Reader, form: str | None) -> Iterator[dict]:
        return ({**row, "business_form": form} for row in reader(path))

    return [
        (url, page, partial(read, reader=reader, form=form))
        for package, (kind, form) in UTSUNOMIYA_PERMITS.items()
        for url, page, reader in linked_files(
            f"https://catalog.city.utsunomiya.tochigi.jp/dataset/{package}",
            {kind: r"/download/.*\.csv$"}, "宇都宮市", "栃木県", city="宇都宮市", area_code="028",
            headers={"name": ("営業施設名称",)},
        )
    ]


SHIZUOKA_REGISTERS = {"理容": 11261, "美容": 11262, "クリーニング": 11263}


def shizuoka_prefecture() -> list[tuple[str, str, Reader]]:
    """静岡県の全件一覧。静岡市と浜松市はそれぞれの市が別に公開する。"""
    files = []
    for kind, package in SHIZUOKA_REGISTERS.items():
        time.sleep(4)
        page = f"https://opendata.pref.shizuoka.jp/dataset/{package}.html"
        files.extend(linked_files(
            page, {kind: f"{KINDS[kind]}開設届出施設一覧"},
            "静岡県", "静岡県", personal_name_column="開設者氏名",
        ))
    return files


NAGOYA_PAGE = "https://www.city.nagoya.jp/kenkofukushi/eisei/1014926/1015506/1015507.html"
KUMAMOTO_PAGES = {
    50: ("理容所", "理容所"),
    51: ("美容所", "美容所"),
    52: ("クリーニング所", "クリーニング所"),
    53: ("旅館業許可施設", "旅館"),
}


def latest_city_register(page: str, kind: str) -> tuple[date, str]:
    """掲載リンクの表題に基準日がある全件一覧から、最も新しいものを選ぶ"""
    html = fetch(page, user_agent=USER_AGENT).decode("utf-8")
    candidates = set()
    for href, contents in re.findall(
        r"""<a\s+[^>]*?\bhref\s*=\s*["']([^"']+)["'][^>]*>(.*?)</a\s*>""",
        html,
        flags=re.IGNORECASE | re.DOTALL,
    ):
        title = unescape(re.sub(r"<[^>]+>", "", contents)).strip()
        title = re.sub(r"[（(]\s*\d{4}年\s*[）)]", "", title)
        match = re.match(
            rf"{re.escape(kind)}一覧\s*[（(]\s*((?:令和\d+|\d{{4}})年\s*\d+月\s*\d+日)\s*現在",
            title,
        )
        if match is None or tables.NOT_FULL.search(title):
            continue
        url = urljoin(page, unescape(href))
        location = urlsplit(url)
        if location.scheme != "https" or location.netloc != urlsplit(page).netloc:
            continue
        if location.path.lower().endswith((".xls", ".xlsx")) and (day := to_date(match[1])):
            candidates.add((day, url))
    if not candidates:
        raise SystemExit(f"{page}: {kind}の基準日付き全件一覧が見つからない")
    latest = max(day for day, _ in candidates)
    urls = sorted(url for day, url in candidates if day == latest)
    if len(urls) != 1:
        raise SystemExit(f"{page}: {kind}の最新の全件一覧が一つに定まらない")
    return latest, urls[0]


def nagoya() -> list[tuple[str, str, Reader]]:
    as_of, url = latest_city_register(NAGOYA_PAGE, "美容所")
    reader = table_reader("美容所", "名古屋市", "愛知県", city="名古屋市", as_of=as_of)
    return [(url, NAGOYA_PAGE, require_facilities(reader, "名古屋市: 美容所"))]


def kumamoto() -> list[tuple[str, str, Reader]]:
    files = []
    for page_id, (title, kind) in KUMAMOTO_PAGES.items():
        page = f"https://www.city.kumamoto.jp/dynamic/opendata/pub/detail.aspx?c_id=38&id={page_id}"
        as_of, url = latest_city_register(page, title)
        reader = table_reader(
            kind,
            "熊本市",
            "熊本県",
            area_code="096",
            as_of=as_of,
            include_address_detail=True,
            # 旅館の一覧は「営業所所在地1」に郵便番号が入っている
            headers={"address": ("営業所所在地２",)} if kind == "旅館" else None,
        )
        files.append((url, page, require_facilities(reader, f"熊本市: {kind}")))
    return files


NAGOYA_LODGING_PAGE = "https://www.city.nagoya.jp/kenkofukushi/eisei/1014926/1015508/1015513.html"


def nagoya_lodging() -> list[tuple[str, str, Reader]]:
    as_of, url = latest_city_register(NAGOYA_LODGING_PAGE, "旅館業施設")
    reader = table_reader("旅館", "名古屋市", "愛知県", city="名古屋市", as_of=as_of)
    return [(url, NAGOYA_LODGING_PAGE, require_facilities(reader, "名古屋市: 旅館"))]


def with_file_date(as_of: date | None, reader: Callable[..., Reader]) -> Reader:
    """カタログに基準日が無ければ、ファイルの表題から読む"""
    return lambda path: reader(as_of=as_of or register_date(tables.preamble(path)))(path)


def bodik_permits(
    jurisdiction: str,
    prefecture: str,
    packages: dict[str, str],
    city: str | None = None,
    area_code: str | None = None,
    headers: dict[str, tuple[str, ...]] | None = None,
) -> Callable[[], list[tuple[str, str, Reader]]]:
    """旅館業・公衆浴場・興行場の許可台帳から、業種ごとに最新の全件一覧を読む。"""

    def files() -> list[tuple[str, str, Reader]]:
        found = tables.bodik_packages(list(packages), USER_AGENT)
        result = []
        for (url, page, resource), kind in zip(found, packages.values(), strict=True):
            title = re.sub(r"\d{4}\((令和\d+)\)年", r"\1年", resource.get("name") or "")
            as_of = register_date(title) or register_date(resource.get("description") or "")
            reader = with_file_date(
                as_of or to_date((re.search(r"(?<!\d)20\d{6}(?!\d)", title) or [None])[0]),
                partial(
                    table_reader, kind, jurisdiction, prefecture, city=city, area_code=area_code,
                    include_address_detail=True, use_industry_as_form=True, headers=headers,
                ),
            )
            result.append((url, page, require_facilities(reader, f"{jurisdiction}: {kind}")))
        return result

    return files


OSAKA_CITY_LODGING_PAGE = "https://www.city.osaka.lg.jp/kenko/page/0000382418.html"


def osaka_city_lodging() -> list[tuple[str, str, Reader]]:
    """大阪市の旅館業施設一覧。掲載ページの「YYYYMMDDryokan.csv」から最も新しい日付のものを読む。営業者名は取らない"""
    links = page_links(OSAKA_CITY_LODGING_PAGE, r"(\d{8})ryokan\.csv$")
    if not links:
        raise SystemExit("大阪市: 旅館業施設一覧が見つからない")
    url, m = max(links, key=lambda link: link[1][1])
    as_of = date(int(m[1][:4]), int(m[1][4:6]), int(m[1][6:]))
    reader = table_reader("旅館", "大阪市", "大阪府", city="大阪市", as_of=as_of)
    return [(url, OSAKA_CITY_LODGING_PAGE, require_facilities(reader, "大阪市: 旅館"))]


def hokkaido(
    office: str,
    page: str,
    *,
    sheet_names: tuple[str, ...] = (
        "理容師法", "美容師法", "クリーニング業法", "旅館業法", "公衆浴場法", "興行場法",
    ),
    exclude_unverified_operator_addresses: bool = False,
    heading: str | None = None,
):
    """道立保健所の生活衛生関係施設一覧は、根拠法ごとにシートが分かれている。"""
    def reader(path: Path, *, as_of: date | None) -> Iterator[dict]:
        kinds = ("理容所", "美容所", "クリーニング所", "旅館", "公衆浴場", "興行場")
        for sheet, kind in zip(sheet_names, kinds, strict=True):
            # 数字だけのファイル名は表題の年月と異なる場合がある（留萌）。
            day = as_of
            if day is None:
                title = next(tables.excel_rows(path, sheet), [])
                day = register_date(" ".join(str(c) for c in title if c))
            read = table_reader(kind, office, "北海道", sheet_name=sheet, as_of=day)
            unsafe = (
                tables.unverified_shared_addresses(path, sheet)
                if exclude_unverified_operator_addresses else set()
            )
            # 公衆浴場と興行場は、該当する施設の無い保健所がある
            required = kind not in ("公衆浴場", "興行場")
            for row in (require_facilities(read, f"{office} {sheet}") if required else read)(path):
                if (
                    not unsafe
                    or tables.normalized_address(row["address"]).removeprefix("北海道") not in unsafe
                ):
                    yield row

    def files():
        for url, title, path, as_of in full_list_links(page, heading=heading):
            if path.lower().endswith(".xlsx") and (
                heading is not None or re.search(r"生活衛生|環境衛生|_kan_|_環境_", title + path)
            ):
                return [(url, page, partial(reader, as_of=as_of))]
        raise SystemExit(f"{office}: 生活衛生関係施設一覧が見つからない")

    return files


def fujisawa() -> list[tuple[str, str, Reader]]:
    """藤沢市はリンクに日付しかないので、全施設の節の表題から業種を読む。"""
    page = "https://www.city.fujisawa.kanagawa.jp/seiei/kankyouopendate.html"
    html = tables.decode(fetch(page, user_agent=USER_AGENT))
    section = html.partition("営業している全施設")[2]
    files = []
    for kind in KINDS.values():
        table = section.partition(f"{kind}一覧")[2].partition("</table>")[0]
        links = re.findall(r'href="([^"]+\.csv)"[^>]*>(\d+)年(\d+)月末現在', table)
        if not links:
            raise SystemExit(f"{page}: {kind}の全施設一覧が見つからない")
        href, year, month = max(links, key=lambda link: (int(link[1]), int(link[2])))
        y, m = int(year), int(month)
        as_of = date(y, m, calendar.monthrange(y, m)[1])
        read = table_reader(kind, "藤沢市", "神奈川県", as_of=as_of)
        files.append((urljoin(page, href), page, require_facilities(read, kind)))
    return files


def reiwa_month_end(text: str) -> date | None:
    if match := re.search(r"令和(\d+)年(\d+)月末時点", text):
        year, month = 2018 + int(match[1]), int(match[2])
        return date(year, month, calendar.monthrange(year, month)[1])
    return None



TOYAMA_PREFECTURE_CATALOG = "https://ckan.tdcp.pref.toyama.jp"
TOYAMA_PREFECTURE_AS_OF = date(2026, 3, 31)
# 公式カタログに載る配布URL。GitHub ActionsからはカタログAPIを取得できない。
TOYAMA_PREFECTURE_REGISTERS = (
    (
        "list-of-licensed-barber-shops",
        "理容所",
        "https://toyama-pref.box.com/shared/static/mjagm4paqdks4j7zhl1krdvp2wp4bc49.xlsx",
    ),
    (
        "list-of-licensed-beauty-salons",
        "美容所",
        "https://toyama-pref.box.com/shared/static/jeackgnvuf406ba0vz001zlbsj6461hy.xlsx",
    ),
    (
        "list-of-licensed-cleaning-facilities",
        "クリーニング所",
        "https://toyama-pref.box.com/shared/static/ffynnxod48rm3jv823ipqyifz3n5k314.xlsx",
    ),
)


def toyama_prefecture() -> list[tuple[str, str, Reader]]:
    """県が公開する基準日付きの全件一覧。富山市は市の一覧から取り込む。"""
    def read(path: Path, *, reader: Reader) -> Iterator[dict]:
        def normalize(value) -> str:
            return tables.key(normalize_unicode("NFKC", str(value or "")))

        rows = tables.excel_rows(path)
        header = [tables.key(value) for value in next(rows)]
        name_col = header.index("施設名称")
        address_col = header.index("施設所在地")
        owner_col = header.index("開設者氏名")
        corporation = re.compile(r"株式会社|有限会社|合同会社|合資会社|合名会社|法人|協同組合|\(株\)|\(有\)")
        private_names = set()
        for row in rows:
            owner = normalize(row[owner_col])
            name = normalize(row[name_col])
            if owner and owner in name and not corporation.search(owner):
                private_names.add((name, normalize(row[address_col]).removeprefix("富山県")))
        for row in reader(path):
            address = normalize(row["address"]).removeprefix("富山県")
            if not address.startswith("富山市") and (normalize(row["name"]), address) not in private_names:
                yield row

    files = []
    for package, kind, url in TOYAMA_PREFECTURE_REGISTERS:
        page = f"{TOYAMA_PREFECTURE_CATALOG}/dataset/{package}"
        reader = table_reader(kind, "富山県", "富山県", as_of=TOYAMA_PREFECTURE_AS_OF)
        files.append((url, page, require_facilities(partial(read, reader=reader), page)))
    return files


def ehime() -> list[tuple[str, str, Reader]]:
    files = []
    for number, kind in (
        (2308, "理容所"), (2309, "美容所"), (2310, "クリーニング所"),
        (2311, "興行場"), (2312, "旅館"), (2313, "公衆浴場"),
    ):
        page = f"https://www.pref.ehime.jp/opendata-catalog/dataset/{number}.html"
        # 月別の新規分と、複数年の全件一覧が混在する。
        candidates = [
            (as_of, url)
            for url, _ in page_links(page, r"\.xlsx?$")
            if not re.search("新規|廃止|廃業|承継|変更", unquote(url))
            if (as_of := reiwa_month_end(unquote(url)))
        ]
        if not candidates:
            raise SystemExit(f"{page}: 全件一覧が見つからない")
        as_of, url = max(candidates)
        reader = table_reader(kind, "愛媛県", "愛媛県", as_of=as_of, include_address_detail=True)
        files.append((url, page, require_facilities(reader, url)))
    return files


def kyoto_city() -> list[tuple[str, str, Reader]]:
    # カタログの更新順と基準日の順は異なるため、最後のページまで比較する。
    root = "https://data.city.kyoto.lg.jp/dataset/00530/"
    candidates = {kind: [] for kind in KINDS.values()}
    number = 1
    while True:
        page = f"{root}?page={number}"
        links = file_links(page)
        for url, label in links:
            if not url.startswith("https://data.city.kyoto.lg.jp/resource/?id="):
                continue
            as_of = reiwa_month_end(label)
            if not as_of or "Excel" not in label or re.search("新規|廃止", label):
                continue
            for kind in candidates:
                if label.startswith(kind):
                    candidates[kind].append((as_of, url, page))
        number += 1
        if not any(url == f"{root}?page={number}" for url, _ in links):
            break

    files = []
    for kind, links in candidates.items():
        if not links:
            raise SystemExit(f"京都市: {kind}の全件一覧の Excel が見つからない")
        as_of, url, page = max(links, key=lambda item: item[0])
        reader = table_reader(kind, "京都市", "京都府", "京都市", as_of=as_of)
        files.append((url, page, require_facilities(reader, url)))
    return files


def fetch_kyoto_file(url: str, path: Path) -> dict:
    """京都市は GET で詳細ページを開き、フォームのファイル名を POST して取得する。"""
    html = fetch(url, user_agent=USER_AGENT).decode()
    match = re.search(r'name="upload_file"[^>]*value="([^"]+\.xlsx)"', html)
    if not match:
        raise SystemExit(f"{url}: ダウンロードするファイル名が無い")
    data = urlencode({"upload_file": unescape(match[1]), "upload_url": "", "download": "Download"})
    req = Request(url, data=data.encode(), headers={"User-Agent": USER_AGENT})
    body, headers = request(req, lambda response: (response.read(), response.headers), timeout=120)
    path.write_bytes(body)
    return {
        "url": url,
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
        "media_type": headers.get_content_type(),
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "etag": headers.get("ETag"),
        "last_modified": headers.get("Last-Modified"),
    }


def shimane_registers(matsue: bool) -> list[tuple[str, str, Reader]]:
    # 松江市は業種別、県は月別のデータセット。いずれも更新順に並ぶ。
    root = "https://shimane-opendata.jp/datasets"
    if matsue:
        pages = [f"{root}/{number}" for number in (1254, 898, 899, 900, 901, 902)]
    else:
        search = f"{root}?keyword={quote('生活衛生営業施設一覧')}"
        pages = [url for url, text in file_links(search)
                 if url.startswith(root + "/") and "【島根県】生活衛生営業施設一覧" in text][:1]
    city = "松江市" if matsue else None
    registers = {kind: f"{kind}一覧" for kind in KINDS.values()}
    if matsue:
        registers |= {"旅館": "旅館業施設一覧", "公衆浴場": "公衆浴場一覧", "興行場": "興行場一覧"}
    forms = {"公衆浴場": "公衆浴場の種類", "興行場": "興行場の種別"}
    found = {}
    for page in pages:
        for detail, label in file_links(page):
            # 一覧リンクの末尾に表示される形式を確認する（ダウンロード URL に拡張子がない）。
            if "/resources/" not in detail or "新規" in label or not label.upper().endswith("XLSX"):
                continue
            for kind, title in registers.items():
                if kind in found or title not in label:
                    continue
                [(url, _)] = page_links(detail, r"/resource_download/\d+$")
                headers = {"business_form": (forms[kind],)} if kind in forms else None
                reader = table_reader(kind, city or "島根県", "島根県", city, headers=headers)
                found[kind] = (url, detail, require_facilities(reader, url))
    if len(found) != len(registers):
        raise SystemExit(f"{city or '島根県'}: 全件一覧がそろわない")
    return list(found.values())


def naha_city() -> list[tuple[str, str, Reader]]:
    """ファイルの表題から業種と基準日を確認し、月別の新規分を除く。"""
    package = "472018_ribiyou"
    page = f"https://data.bodik.jp/dataset/{package}"
    resources = tables.bodik_resources(package, USER_AGENT)

    def dated_rows(kind: str, path: Path) -> Iterator[dict]:
        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            sheet = book.worksheets[0]
            sheet_name = sheet.title
            title = re.sub(r"\s+", "", str(sheet["A1"].value))
        finally:
            book.close()
        day = register_date(title)
        name = f"{kind}開設施設一覧"
        heading = re.fullmatch(r"(理容所|美容所)開設施設一覧（令和\d+年\d+月\d+日時点）", title)
        if not day or heading is None:
            raise SystemExit(f"那覇市: {name}の基準日を確認できない")
        if heading[1] != kind:
            # 表題の業種に誤記がある場合は、シート名と業種列の両方を確認する。
            industries = {clean(row.get("industry")) for row in tables.records(path, sheet_name)}
            if sheet_name != kind or industries != {kind}:
                raise SystemExit(f"那覇市: {name}の業種を確認できない")
        reader = table_reader(kind, "那覇市", "沖縄県", "那覇市", as_of=day, sheet_name=sheet_name)
        yield from reader(path)

    files = []
    for kind in ("理容所", "美容所"):
        name = f"{kind}開設施設一覧"
        resource = tables.latest_full(
            [r for r in resources if (r.get("name") or "").strip() == name]
        )
        if resource is None:
            raise SystemExit(f"{package}: {name} が見つからない")
        reader = require_facilities(partial(dated_rows, kind), f"{package}: {name}")
        files.append((resource["url"], page, reader))
    return files


def kochi_city() -> list[tuple[str, str, Reader]]:
    # 追加情報にも全件と同じ「一覧（…現在）」というリンク名が使われる。
    page = "https://www.city.kochi.kochi.jp/soshiki/36/opendata.html"
    html = fetch(page, user_agent=USER_AGENT).decode()
    full, marker, _ = html.partition("【全件情報")
    if not marker:
        raise SystemExit("高知市: 全件情報の区切りが無い")
    files = []
    for title, kind in (("理容所", "理容所"), ("美容所", "美容所"), ("旅館業", "旅館")):
        [(href, label)] = re.findall(rf'<a href="([^"]+\.xlsx)">{title}一覧([^<]*)', full)
        reader = table_reader(
            kind, "高知市", "高知県", "高知市", as_of=register_date(label), include_address_detail=True,
            headers={
                "address": ("所在地住所名称",), "address_detail": ("所在地方書",), "business_form": ("種別名称",),
            },
        )
        url = urljoin(page, href)
        files.append((url, page, require_facilities(reader, url)))
    return files


TOKYO_CATALOG = "https://catalog.data.metro.tokyo.lg.jp"


TOKYO_REGISTERS = {f"{kind}台帳": kind for kind in KINDS.values()}
TOKYO_LODGING = {"宿泊施設（旅館台帳）": "旅館"}


def tokyo_registers(
    ward: str, code: str, registers: dict[str, str] = TOKYO_REGISTERS
) -> list[tuple[str, str, Reader]]:
    # パッケージ名に年度が入るため、公開者と台帳名で検索する。
    packages = ckan_search(
        f"{TOKYO_CATALOG}/api/3",
        f"organization:t{code} AND title:({' OR '.join(registers)})",
    )
    files = []
    for title, kind in registers.items():
        candidates = [
            (
                resource.get("last_modified") or resource["created"],
                package["name"],
                resource["url"],
            )
            for package in packages
            if package["organization"]["title"] == ward and package["title"] == title
            for resource in package["resources"]
            if resource["name"] == title and resource["format"].lower() == "csv"
        ]
        if not candidates:
            raise SystemExit(f"{ward}: {title}の CSV が見つからない")
        _, package, url = max(candidates)
        reader = table_reader(
            kind, ward, "東京都", ward, area_code="03", include_address_detail=True
        )
        files.append(
            (url, f"{TOKYO_CATALOG}/dataset/{package}", require_facilities(reader, url))
        )
    return files


def read_minato(kind: str, path: Path) -> Iterator[dict]:
    # 基準日は CSV 末尾の表題にある。更新日や取得日では補わない。
    as_of = next(
        (
            register_date(row[0])
            for row in tables.csv_rows(path)
            if len(row) > 1
            and row[0].startswith(f"{kind}一覧")
            and row[1].startswith("Ver")
        ),
        None,
    )
    reader = table_reader(
        kind, "港区", "東京都", "港区", as_of=as_of, include_address_detail=True
    )
    yield from reader(path)


MINATO = "https://opendata.city.minato.tokyo.jp"
NAKANO_PACKAGE = "t131148d0000000130"
NAKANO_PAGE = "https://www2.wagmap.jp/nakanodatamap/OpenDataDetail?lid=5000793&mids=44"

#: 配布元のサーバーから GitHub Actions では取得できない（中野区は接続タイムアウト、ほかは HTTP 403）ので、
#: 日本から取得して assets.queria.io に置いたファイルを読む。置き直しは scripts/refresh_snapshots.py
SNAPSHOTS = {
    "minato": "20261224",
    "nakano": "20261224",
    "aichi_prefecture": "20270102",
    "himeji_city": "20270102",
}
SNAPSHOT_BASE = "https://assets.queria.io/sanitation"


def minato_files() -> list[SnapshotFile]:
    """港区の全件一覧。基準日は CSV の中にある。同じパッケージの新規・廃止一覧は除く"""
    files = []
    for package, kind in (
        ("riyou", "理容所"),
        ("biyou", "美容所"),
        ("cleaning", "クリーニング所"),
    ):
        resources = ckan_resources(f"{MINATO}/api/3", package)
        [url] = [r["url"] for r in resources if r["name"] == f"{kind}一覧"]
        files.append((url, f"{MINATO}/dataset/{package}", kind, None))
    return files


def nakano_files() -> list[SnapshotFile]:
    """中野区の環境衛生施設の CSV。種類は行の「業種」で読む

    配布 URL は東京都のカタログから読み、掲載ページは区のオープンデータカタログサイトにする。
    """
    resources = ckan_resources(f"{TOKYO_CATALOG}/api/3", NAKANO_PACKAGE)
    [url] = [
        r["url"]
        for r in resources
        if r["url"].lower().endswith(".csv") and r["name"] == "環境衛生施設"
    ]
    return [(url, NAKANO_PAGE, None, None)]


@cache
def snapshot(source_id: str) -> dict:
    """assets.queria.io に置いた目録。files の各要素は取得元の URL・掲載ページ・種類と source_file の行"""
    url = f"{SNAPSHOT_BASE}/{source_id}-{SNAPSHOTS[source_id]}.json"
    return json.loads(fetch(url, user_agent=USER_AGENT))


def snapshot_as_of(entry: dict) -> date | None:
    return date.fromisoformat(entry["as_of_date"]) if entry.get("as_of_date") else None


def snapshot_url(source_id: str, name: str) -> str:
    return f"{SNAPSHOT_BASE}/{source_id}-{SNAPSHOTS[source_id]}/{name}"


def fetch_snapshot(source_id: str, url: str, path: Path) -> dict:
    """置いたファイルを取得し、取得元から取ったときの source_file の行を返す（url と retrieved_at は取得元のもの）"""
    [entry] = [f for f in snapshot(source_id)["files"] if f["url"] == url]
    fetched = fetch_file(snapshot_url(source_id, entry["name"]), path, user_agent=USER_AGENT, timeout=120)
    if fetched["sha256"] != entry["sha256"]:
        raise SystemExit(f"{source_id}: {entry['name']} が目録の sha256 と一致しない")
    return {c: entry.get(c) for c in ("url", "sha256", "bytes", "media_type", "retrieved_at", "etag", "last_modified")}


def minato() -> list[tuple[str, str, Reader]]:
    return [
        (f["url"], f["page_url"], require_facilities(partial(read_minato, f["kind"]), f["url"]))
        for f in snapshot("minato")["files"]
    ]


def nakano() -> list[tuple[str, str, Reader]]:
    reader = table_reader(
        None, "中野区", "東京都", "中野区", area_code="03", include_address_detail=True
    )
    return [
        (f["url"], f["page_url"], require_facilities(reader, f["url"]))
        for f in snapshot("nakano")["files"]
    ]


LODGING_REGISTERS = {"旅館": "旅館業一覧", "公衆浴場": "公衆浴場一覧", "興行場": "興行場一覧"}


def ward_registers(ward: str, page: str, patterns: dict[str | None, str], headers=None):
    return lambda: linked_files(
        page, patterns, ward, "東京都", ward, area_code="03", include_address_detail=True, headers=headers
    )


SOURCES: dict[str, tuple[str, str, Callable[[], list[tuple[str, str, Reader]]]]] = {
    # id: (公開した自治体, ライセンス, 取得するファイルの一覧)
    "nagano": ("長野県", "CC-BY-4.0", nagano),
    "yokohama": ("横浜市", "CC-BY-4.0", yokohama),
    "gifu": ("岐阜県・岐阜市", "CC-BY-2.0", gifu),
    "hamamatsu": ("浜松市", "CC-BY", hamamatsu),
    "aichi_prefecture": ("愛知県", "CC-BY-2.1-JP", aichi_prefecture),
    "hamamatsu_permits": ("浜松市", "CC-BY", hamamatsu_permits),
    "himeji_city": ("姫路市", "CC-BY-4.0", himeji_city),
    "shizuoka_prefecture": ("静岡県", "CC-BY", shizuoka_prefecture),
    "nagoya_city": ("名古屋市", "CC-BY-4.0", nagoya),
    "kumamoto_city": ("熊本市", "CC-BY-4.0", kumamoto),
    "osaka_city_lodging": ("大阪市", "CC-BY-4.0", osaka_city_lodging),
    "nagoya_city_lodging": ("名古屋市", "CC-BY-4.0", nagoya_lodging),
    "fukuoka_city_permits": (
        "福岡市", "CC-BY",
        bodik_permits("福岡市", "福岡県", {
            "401307_ryokangyou_eigyoukyoka": "旅館",
            "401307_kousyuyokujo_eigyoukyoka": "公衆浴場",
        }, city="福岡市"),
    ),
    "kitakyushu_city_lodging": (
        "北九州市", "CC-BY",
        bodik_permits("北九州市", "福岡県", {
            "401005_ryokangyoshisetsuichiran": "旅館",
        }, city="北九州市"),
    ),
    "oita_permits": (
        "大分県", "CC-BY-4.0",
        bodik_permits("大分県", "大分県", {
            "440001_ryokan_business": "旅館",
            "440001_koushuuyokujou_business": "公衆浴場",
            "440001_kougyoujou_business": "興行場",
        }),
    ),
    "mie_lodging": (
        "三重県", "CC-BY-4.0",
        bodik_permits("三重県", "三重県", {"240001_ryokan": "旅館"}),
    ),
    "naha_city": ("那覇市", "CC-BY-4.0", naha_city),
    "naha_city_lodging": (
        "那覇市", "CC-BY-4.0",
        bodik_permits("那覇市", "沖縄県", {"472018_ryokangyo": "旅館"}, city="那覇市"),
    ),
    "kumamoto_lodging": (
        "熊本県", "CC-BY-4.0",
        bodik_permits("熊本県", "熊本県", {"430005_00338": "旅館"}),
    ),
    "shizuoka_city_permits": (
        "静岡市", "CC-BY",
        bodik_permits("静岡市", "静岡県", {
            "221007_ryokan-20160331": "旅館",
            "221007_kousyuyokujou-20160331": "公衆浴場",
        }, city="静岡市"),
    ),
    "shizuoka_city_theater": (
        "静岡市", "CC-BY",
        bodik_permits("静岡市", "静岡県", {
            "221007_kougyoujou-20160331": "興行場",
        }, city="静岡市"),
    ),
    "shizuoka_city": (
        "静岡市",
        "CC-BY",
        bodik(
            "静岡市",
            "静岡県",
            {
                "221007_riyoujo-20160331": "理容",
                "221007_biyoujo-20160331": "美容",
                "221007_cleaning-20160331": "クリーニング",
            },
        ),
    ),
    "osaka": (
        "大阪府",
        "CC-BY-4.0",
        bodik(
            "大阪府",
            "大阪府",
            {"270008_riyou-ichiran": "理容", "270008_biyou-ichiran": "美容"},
        ),
    ),
    "neyagawa": (
        "寝屋川市",
        "CC-BY-4.0",
        bodik(
            "寝屋川市",
            "大阪府",
            {
                "272159_barber": "理容",
                "272159_hair_dressing": "美容",
                "272159_cleaning": "クリーニング",
            },
        ),
    ),
    "fukuoka_city": (
        "福岡市",
        "CC-BY",
        bodik(
            "福岡市",
            "福岡県",
            {
                "401307_riyousyo_kensakakuninzumi": "理容",
                "401307_biyousyo_kensakakuninzumi": "美容",
                "401307_cleaning": "クリーニング",
            },
        ),
    ),
    "mie": (
        "三重県",
        "CC-BY-4.0",
        bodik(
            "三重県",
            "三重県",
            {"240001_barbar": "理容", "240001_hair_dressing": "美容"},
        ),
    ),
    "yokkaichi": (
        "四日市市",
        "CC-BY-4.0",
        bodik(
            "四日市市",
            "三重県",
            {
                "242021_00111": "理容",
                "242021_00112": "美容",
                "242021_00113": "クリーニング",
            },
            area_code="059",
        ),
    ),
    "otsu": (
        "大津市",
        "CC-BY",
        bodik(
            "大津市",
            "滋賀県",
            {
                "252018_p_9629_1464914587129": "理容",
                "252018_p_6813_1464915761241": "美容",
                "252018_p_9630_1464916253975": "クリーニング",
            },
        ),
    ),
    "funabashi": (
        "船橋市",
        "CC-BY-4.0",
        bodik(
            "船橋市",
            "千葉県",
            {
                "122041_20260401_seikatsueisei-eigyoushisetsu_riyousyo": "理容",
                "122041_20260401_seikatsueisei-eigyoushisetsu_biyousyo": "美容",
                "122041_20260401_seikatsueisei-eigyoushisetsu_kuri-ninngu": "クリーニング",
            },
        ),
    ),
    "meguro": (
        "目黒区",
        "CC-BY-4.0",
        bodik(
            "目黒区",
            "東京都",
            {
                "131105_barber": "理容",
                "131105_hairdressingshop": "美容",
                "131105_cleaning_shop": "クリーニング",
            },
            city="目黒区",
            area_code="03",
        ),
    ),
    "oita": (
        "大分県",
        "CC-BY-4.0",
        bodik(
            "大分県",
            "大分県",
            {
                "440001_riyou_business": "理容",
                "440001_biyou_business": "美容",
                "440001_cleaning_business": "クリーニング",
            },
        ),
    ),
    "oita_city": (
        "大分市",
        "CC-BY-4.0",
        bodik(
            "大分市",
            "大分県",
            {
                "442011_barber_shop": "理容",
                "442011_beauty_salon": "美容",
                "442011_cleaning": "クリーニング",
            },
        ),
    ),
    "nagasaki_city": (
        "長崎市",
        "CC-BY-4.0",
        bodik(
            "長崎市",
            "長崎県",
            {
                "422011_riyosho_all": "理容",
                "422011_biyosho_all": "美容",
                "422011_cleners_all": "クリーニング",
            },
        ),
    ),
    "kitakyushu": (
        "北九州市",
        "CC-BY",
        bodik(
            "北九州市",
            "福岡県",
            {
                "401005_riyosyoichian": "理容",
                "401005_biyosyoichiran": "美容",
            },
            city="北九州市",
        ),
    ),
    "toyonaka": ("豊中市", "CC-BY-4.0", toyonaka),
    "maebashi": ("前橋市", "CC-BY-2.1-JP", maebashi),
    "toyota": (
        "豊田市",
        "CC-BY-4.0",
        bodik_grouped(
            "豊田市",
            "愛知県",
            "232114_environmental_health_service_facility",
            {
                "理容所施設一覧.xlsx": "理容",
                "美容所施設一覧.xlsx": "美容",
                "クリーニング所施設一覧.xlsx": "クリーニング",
                "旅館業施設一覧.xlsx": "旅館",
                "公衆浴場施設一覧.xlsx": "公衆浴場",
                "興行場施設一覧.xlsx": "興行場",
            },
        ),
    ),
    "yokosuka": (
        "横須賀市",
        "CC-BY-4.0",
        bodik_grouped(
            "横須賀市",
            "神奈川県",
            "142018_00_19_environmental_sanitation_facilities",
            {
                "理容所一覧": "理容",
                "美容所一覧": "美容",
                "クリーニング所（一般店）一覧": "クリーニング",
                "クリーニング所（取次店）一覧": "クリーニング",
            },
        ),
    ),
    "kazuno": (
        "鹿角市",
        "CC-BY-4.0",
        bodik(
            "鹿角市",
            "秋田県",
            {
                "052094_13111": "理容",
                "052094_13110": "美容",
                "052094_13107": "クリーニング",
                "052094_13051": "クリーニング",
            },
            city="鹿角市",
        ),
    ),
    "hokkaido_kushiro": (
        "北海道（釧路保健所）", "CC-BY-4.0",
        hokkaido(
            "釧路保健所", "https://www.kushiro.pref.hokkaido.lg.jp/hk/hgc/seikatuweb/kannkyouweb/261641.html",
            heading="生活衛生関係施設の一覧", exclude_unverified_operator_addresses=True,
        ),
    ),
    "hokkaido_urakawa": (
        "北海道（浦河保健所）", "CC-BY-4.0",
        hokkaido(
            "浦河保健所", "https://www.hidaka.pref.hokkaido.lg.jp/hk/hgc/sisetuitiran.html",
            exclude_unverified_operator_addresses=True,
        ),
    ),
    "hokkaido_yakumo": (
        "北海道（八雲保健所）", "CC-BY-4.0",
        hokkaido(
            "八雲保健所", "https://www.oshima.pref.hokkaido.lg.jp/hk/ykh/eiseilist.html",
            sheet_names=("理", "美", "ク", "旅", "公", "興"), exclude_unverified_operator_addresses=True,
        ),
    ),
    "hokkaido_chitose": (
        "北海道", "Hokkaido-Attribution",
        hokkaido("千歳保健所", "https://www.ishikari.pref.hokkaido.lg.jp/hk/cth/sisetujyouhou.html"),
    ),
    "hokkaido_esashi": (
        "北海道", "CC-BY-4.0",
        hokkaido("江差保健所", "https://www.hiyama.pref.hokkaido.lg.jp/hk/hgc/eisei/dog/eigyou.html"),
    ),
    "hokkaido_kutchan": (
        "北海道", "CC-BY-4.0",
        hokkaido("倶知安保健所", "https://www.shiribeshi.pref.hokkaido.lg.jp/hk/hgc/sisetuitiran.html"),
    ),
    "hokkaido_iwanai": (
        "北海道", "Hokkaido-Attribution",
        hokkaido("岩内保健所", "https://www.shiribeshi.pref.hokkaido.lg.jp/hk/ith/iwanaisisetu.html"),
    ),
    "hokkaido_fukagawa": (
        "北海道", "CC-BY-4.0",
        hokkaido("深川保健所", "https://www.sorachi.pref.hokkaido.lg.jp/hk/fth/shisetsuichiran.html"),
    ),
    "hokkaido_rumoi": (
        "北海道", "CC-BY-4.0",
        hokkaido("留萌保健所", "https://www.rumoi.pref.hokkaido.lg.jp/hk/hgc/seikatsueiseisisetsuichiran.html"),
    ),
    "hokkaido_wakkanai": (
        "北海道", "CC-BY-4.0",
        hokkaido("稚内保健所", "https://www.souya.pref.hokkaido.lg.jp/hk/hgc/kankyou/shisetsu.html"),
    ),
    "hokkaido_shizunai": (
        "北海道", "CC-BY-4.0",
        hokkaido("静内保健所", "https://www.hidaka.pref.hokkaido.lg.jp/hk/sth/shisetsuichiran.html"),
    ),
    "hokkaido_nemuro": (
        "北海道", "CC-BY-4.0",
        hokkaido("根室保健所", "https://www.nemuro.pref.hokkaido.lg.jp/hk/hgc/topmenu9.html"),
    ),
    "hokkaido_nakashibetsu": (
        "北海道", "CC-BY-4.0",
        hokkaido("中標津保健所", "https://www.nemuro.pref.hokkaido.lg.jp/hk/nth/kyokaichiran.html"),
    ),
    "sapporo_city": (
        "札幌市", "CC-BY-4.0",
        lambda: linked_files(
            "https://ckan.pf-sapporo.jp/dataset/sapporo_environmental_hygiene_services",
            {
                "理容": "-riyo-", "美容": "-biyo-", "クリーニング": "-cleaning-",
                "旅館": "-ryokan-", "公衆浴場": "-koyoku-", "興行場": "-kogyojyo-",
            },
            "札幌市", "北海道", city="札幌市", include_address_detail=True,
        ),
    ),
    "morioka_city": (
        "盛岡市", "CC-BY-4.0",
        lambda: linked_files(
            "https://www.city.morioka.iwate.jp/kenko_fukushi/hokenjo/shokuhineisei/seikatsueisei/1034998.html",
            {
                "理容": "_riyou_", "美容": "_biyou_", "クリーニング": "_cleaning_",
                "旅館": "_ryokan_", "公衆浴場": "_kousyuuyokuzyou_", "興行場": "_kougyou_",
            },
            "盛岡市", "岩手県",
        ),
    ),
    "akita_city": (
        "秋田市", "CC-BY-4.0",
        lambda: [
            *linked_files(
                "https://www.city.akita.lg.jp/kurashi/kenko/1005367/1012953/1027245.html",
                {"理容": "理容師法", "美容": "美容師法"},
                "秋田市", "秋田県",
            ),
            *linked_files(
                "https://www.city.akita.lg.jp/kurashi/kenko/1005367/1012953/1020120.html",
                {"旅館": "旅館"}, "秋田市", "秋田県", date_in_file=True,
                headers={"business_form": ("営業種別",)},
            ),
        ],
    ),
    "fukushima_city": (
        "福島市", "CC-BY-2.1-JP",
        lambda: linked_files(
            "https://www.city.fukushima.fukushima.jp/soshiki/2/1005/1/1/5/1_1/index.html",
            {
                "理容": "nendomatsuriyou", "美容": "nendomatsubiyou", "クリーニング": "nendomatsucleaning",
                "旅館": "nendomatsuryokan", "興行場": "nendomatsukougyoujou",
            },
            "福島市", "福島県", "福島市",
        ),
    ),
    "iwaki_city": (
        "いわき市", "CC-BY-4.0",
        lambda: linked_files(
            "https://www.city.iwaki.lg.jp/www/contents/1780984436063/index.html",
            {None: "ribiyoujo_ichiran"},
            "いわき市", "福島県", include_address_detail=True,
        ),
    ),
    "mito_city": (
        "水戸市", "CC-BY-4.0",
        lambda: linked_files(
            "https://www.city.mito.lg.jp/site/opendata-portal/117495.html",
            [
                ("理容", "施設一覧（理容所）"),
                ("美容", "施設一覧（美容所）"),
                ("クリーニング", "クリーニング所・一般"),
                ("クリーニング", "クリーニング所・取次店"),
                ("旅館", "施設一覧（旅館業）"),
                ("公衆浴場", "施設一覧（公衆浴場）"),
                ("興行場", "施設一覧（興行場）"),
            ],
            "水戸市", "茨城県",
            headers={"address": ("所在地_住所",), "phone": ("所在地_電話番号",)},
        ),
    ),
    "utsunomiya_city": (
        "宇都宮市", "CC-BY",
        lambda: [
            item
            for package, kind in (("riyoujoichiran", "理容"), ("ubiyouzyo", "美容"))
            for item in linked_files(
                f"https://catalog.city.utsunomiya.tochigi.jp/dataset/{package}",
                {kind: r"/download/.*\.csv$"}, "宇都宮市", "栃木県", city="宇都宮市",
            )
        ],
    ),
    "utsunomiya_permits": ("宇都宮市", "CC-BY", utsunomiya_permits),
    "hachioji_city": (
        "八王子市", "CC-BY",
        lambda: linked_files(
            "https://www.city.hachioji.tokyo.jp/kurashi/hoken/007/018/003/p035140.html",
            {None: "現在営業中環境衛生施設"},
            "八王子市", "東京都",
        ),
    ),
    "kawasaki_city": (
        "川崎市", "CC-BY-4.0",
        lambda: linked_files(
            "https://www.city.kawasaki.jp/350/page/0000120745.html",
            {
                "理容": "理容所一覧", "美容": "美容所一覧", "クリーニング": "クリーニング所一覧",
                "旅館": "旅館業一覧", "公衆浴場": "公衆浴場一覧", "興行場": "興行場一覧",
            },
            "川崎市", "神奈川県", "川崎市", include_address_detail=True,
        ),
    ),
    "fujisawa_city": ("藤沢市", "CC-BY-4.0", fujisawa),
    "toyama_prefecture": ("富山県", "CC0-1.0", toyama_prefecture),
    "toyama_city": (
        "富山市", "CC-BY",
        lambda: [
            item
            for code, kind in (
                ("02", "理容"), ("03", "美容"), ("06", "クリーニング"), ("04", "公衆浴場"), ("05", "旅館"),
            )
            for item in linked_files(
                f"https://opdt.city.toyama.lg.jp/dataset/seikatsu-eisei{code}",
                {kind: r"/download/.*\.xlsx$"}, "富山市", "富山県",
            )
        ],
    ),
    "nagano_city": (
        "長野市", "CC-BY-4.0",
        lambda: linked_files(
            "https://www.city.nagano.nagano.jp/n023500/contents/p004876.html",
            {
                "理容": "_riyoujyo_", "美容": "_biyoujyo_", "クリーニング": "_kuriningu_",
                "旅館": "_ryokangyou_", "公衆浴場": "_kousyuyokujyou_", "興行場": "_kougyoujo_",
            },
            "長野市", "長野県",
        ),
    ),
    "kyoto_city": ("京都市", "CC-BY-4.0", kyoto_city),
    "suita": (
        "吹田市", "CC-BY-4.0",
        lambda: linked_files(
            "https://www.city.suita.osaka.jp/shisei/1018811/1017120/1017164/1017170.html",
            {k: f"{k}所確認施設一覧" for k in KINDS}, "吹田市", "大阪府", "吹田市",
        ),
    ),
    "hyogo": (
        "兵庫県", "CC-BY-2.1-JP",
        lambda: linked_files(
            "https://web.pref.hyogo.lg.jp/kf14/kankyoueigyoushisetsu_list.html",
            {
                "理容": "_barbershop_all", "美容": "_beauty_salon_all", "クリーニング": "_cleaningbusiness_all",
                "旅館": "_hotel_all",
            },
            "兵庫県", "兵庫県",
        ),
    ),
    "kobe": (
        "神戸市", "CC-BY",
        lambda: linked_files(
            "https://catalog.city.kobe.lg.jp/dataset/6359-7-2-0-3-1d5b2e5dd4d08682-13735f433d37638d",
            {
                "理容": r"_riyousho\.csv", "美容": r"_biyousho\.csv", "クリーニング": r"_cleaning\.csv",
                "旅館": r"_ryokan\.csv",
            },
            "神戸市", "兵庫県", "神戸市", include_address_detail=True, area_code="078",
        ),
    ),
    "nara_city": (
        "奈良市", "CC-BY-2.1-JP",
        lambda: linked_files(
            "https://www.city.nara.lg.jp/soshiki/97/9688.html",
            {k: f"{k}所検査確認施設一覧.*CSV" for k in KINDS}, "奈良市", "奈良県", "奈良市",
        ),
    ),
    "shimane": ("島根県", "CC-BY", lambda: shimane_registers(False)),
    "matsue": ("松江市", "PDL-1.0", lambda: shimane_registers(True)),
    "fukuyama": (
        "福山市", "CC-BY",
        lambda: [
            *linked_files(
                "https://data.city.fukuyama.hiroshima.jp/dataset/licensed_env",
                {None: r"riyoushobiyousho\.csv", "クリーニング": r"kuri-ninngu\.csv"},
                "福山市", "広島県", "福山市",
            ),
            *linked_files(
                "https://data.city.fukuyama.hiroshima.jp/dataset/licensed_env",
                {
                    "旅館": r"/ryokanngyou\.csv", "公衆浴場": r"/koushuuyokujou\.csv",
                    "興行場": r"/kougyoujou\.csv",
                },
                "福山市", "広島県", "福山市", use_industry_as_form=True,
            ),
        ],
    ),
    "ehime": ("愛媛県", "CC-BY-4.0", ehime),
    "matsuyama": (
        "松山市", "CC-BY-4.0",
        lambda: [
            file for kind, slug in (
                ("理容", "riyoushozensisetu"), ("美容", "biyoushozensisetu"), ("クリーニング", "cleaningzensisetu"),
                ("旅館", "ryokanzensisetu"), ("公衆浴場", "kouyokuzensisetu"), ("興行場", "kougyouzyou"),
            )
            for file in linked_files(
                f"https://www.city.matsuyama.ehime.jp/shisei/opendata/metadata/{slug}.html",
                {kind: r"\.xls"}, "松山市", "愛媛県", "松山市", include_address_detail=True, area_code="089",
            )
        ],
    ),
    "kochi_city": ("高知市", "CC-BY-4.0", kochi_city),
    "chiyoda": (
        "千代田区", "CC-BY-2.1-JP", partial(chiyoda.files, page_links, to_date, phone_number)
    ),
    "bunkyo": ("文京区", "CC-BY-4.0", partial(tokyo_registers, "文京区", "131059")),
    "ota": ("大田区", "CC-BY-4.0", partial(tokyo_registers, "大田区", "131113")),
    "shibuya": ("渋谷区", "CC-BY-4.0", partial(tokyo_registers, "渋谷区", "131130")),
    "toshima": ("豊島区", "CC-BY-4.0", partial(tokyo_registers, "豊島区", "131164")),
    "arakawa": ("荒川区", "CC-BY-4.0", partial(tokyo_registers, "荒川区", "131181")),
    "katsushika": ("葛飾区", "CC-BY-4.0", partial(tokyo_registers, "葛飾区", "131229")),
    "minato": ("港区", "CC-BY-4.0", minato),
    "taito": (
        "台東区",
        "CC-BY-4.0",
        ward_registers(
            "台東区",
            "https://www.city.taito.lg.jp/kenchiku/jutaku/eisei/shisetsuichiran.html",
            {"理容": r"riyou_all\.csv", "美容": r"biyou_all\.csv", "クリーニング": r"cleaning_all\.csv",
             "旅館": r"ryokan_all\.csv"},
        ),
    ),
    "shinagawa": (
        "品川区",
        "CC-BY-4.0",
        ward_registers(
            "品川区",
            "https://www.city.shinagawa.tokyo.jp/kenko/eisei/1003133/1010002.html",
            {kind: f"{name}一覧" for kind, name in KINDS.items()} | LODGING_REGISTERS,
        ),
    ),
    "setagaya": (
        "世田谷区",
        "CC-BY-4.0",
        ward_registers(
            "世田谷区",
            "https://www.city.setagaya.lg.jp/02245/3224.html",
            {"理容": "理容所一覧", "美容": "美容所一覧", "クリーニング": "クリーニング一覧"} | LODGING_REGISTERS,
        ),
    ),
    "nakano": ("中野区", "CC-BY-4.0", nakano),
    "edogawa": (
        "江戸川区",
        "CC-BY-2.1-JP",
        ward_registers(
            "江戸川区",
            "https://www.city.edogawa.tokyo.jp/e055/kenko/eisei/kankyo/open_data.html",
            {kind: f"{name}施設一覧" for kind, name in KINDS.items()}
            | {"旅館": "旅館業施設一覧", "公衆浴場": "公衆浴場施設一覧", "興行場": "興行場施設一覧"},
            headers={"business_form": ("施設（種類）",)},
        ),
    ),
    "osaka_lodging": (
        "大阪府", "CC-BY-4.0",
        bodik_permits("大阪府", "大阪府", {"270008_ryokan": "旅館"}),
    ),
    "neyagawa_lodging": (
        "寝屋川市", "CC-BY-4.0",
        bodik_permits(
            "寝屋川市", "大阪府", {"272159_ryokan": "旅館"}, city="寝屋川市",
            headers={"business_form": ("営業種別",), "address_detail": ("方書",)},
        ),
    ),
    "yokkaichi_lodging": (
        "四日市市", "CC-BY-4.0",
        bodik_permits(
            "四日市市", "三重県", {"242021_00114": "旅館"}, city="四日市市",
            area_code="059", headers={"business_form": ("業態",)},
        ),
    ),
    "otsu_permits": (
        "大津市", "CC-BY",
        bodik_permits("大津市", "滋賀県", {
            "252018_p_56091": "旅館",
            "252018_p_6814_1468218575630": "興行場",
        }, city="大津市"),
    ),
    "funabashi_permits": (
        "船橋市", "CC-BY-4.0",
        bodik_permits("船橋市", "千葉県", {
            "122041_20260401_seikatsueisei-eigyoushisetsu_ryokann": "旅館",
            "122041_20260401_seikatsueisei-eigyoushisetsu_kousyuuyokujyou": "公衆浴場",
            "122041_20260401_seikatsueisei-eigyoushisetsu_kougyoujyou": "興行場",
        }, city="船橋市"),
    ),
    "meguro_theater": (
        "目黒区", "CC-BY-4.0",
        bodik_permits(
            "目黒区", "東京都", {
                "131105_entertainment_place": "興行場",
                "131105_ryokan": "旅館",
                "131105_publicbath": "公衆浴場",
            }, city="目黒区", area_code="03",
        ),
    ),
    "yokosuka_lodging": (
        "横須賀市", "CC-BY-4.0",
        bodik_grouped(
            "横須賀市", "神奈川県", "142018_00_19_environmental_sanitation_facilities",
            {"旅館業一覧": "旅館"}, headers={"address": ("町名", "番地")},
        ),
    ),
} | {
    f"{source_id}_lodging": (
        ward, "CC-BY-4.0", partial(tokyo_registers, ward, code, TOKYO_LODGING)
    )
    for source_id, ward, code in (
        ("chiyoda", "千代田区", "131016"),
        ("bunkyo", "文京区", "131059"),
        ("koto", "江東区", "131083"),
        ("ota", "大田区", "131113"),
        ("shibuya", "渋谷区", "131130"),
        ("toshima", "豊島区", "131164"),
        ("arakawa", "荒川区", "131181"),
        ("itabashi", "板橋区", "131199"),
        ("nerima", "練馬区", "131202"),
        ("katsushika", "葛飾区", "131229"),
    )
}


def download_lists() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    rows, sources = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for source_id, (publisher, license_id, files) in SOURCES.items():
            listed = files()
            if not listed:
                raise SystemExit(f"{source_id}: 一覧のファイルが見つからない")
            count = 0
            for i, (url, page, reader) in enumerate(listed):
                suffix = Path(urlsplit(url).path).suffix.lower()
                if source_id in ("kyoto_city", "shimane", "matsue"):
                    suffix = ".xlsx"
                path = Path(tmp) / f"{source_id}_{i}{suffix}"
                tables.pace_bodik(url)
                if source_id == "shizuoka_prefecture":
                    time.sleep(4)
                    source = fetch_file(url, path, user_agent=USER_AGENT, timeout=120, retries=0)
                elif source_id == "kyoto_city":
                    source = fetch_kyoto_file(url, path)
                elif source_id in SNAPSHOTS:
                    source = fetch_snapshot(source_id, url, path)
                else:
                    source = fetch_file(url, path, user_agent=USER_AGENT, timeout=120)
                sources.append(
                    {
                        **source,
                        "page_url": page,
                        "paths": [str(OUTPUT / "facility.parquet")],
                    }
                )
                for n, row in enumerate(reader(path), 1):
                    rows.append(
                        {c: None for c in COLUMNS}
                        | row
                        | {
                            "source_id": source_id,
                            "publisher": publisher,
                            "license_id": license_id,
                            "source_url": url,
                            "source_sha256": source["sha256"],
                            "source_row": n,
                        }
                    )
                    count += 1
            logger.info("%s: %d files, %d rows", source_id, len(listed), count)
            if count == 0:
                raise SystemExit(f"{source_id}: 行が読めない")

    lines = OUTPUT / "facility.jsonl"
    lines.write_text(
        "".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows)
    )
    con = duckdb.connect()
    con.execute(
        f"copy (select * from read_json('{lines}', format = 'newline_delimited', columns = {COLUMNS})) "
        f"to '{OUTPUT / 'facility.parquet'}'"
    )
    con.close()
    lines.unlink()
    write_source_files(sources, OUTPUT / "source_file.parquet")
