"""都道府県・市が公開する理容所・美容所・クリーニング所・旅館業の施設の一覧を取得し、1 つの形にそろえる。

配布元ごとに掲載ページから最新の全件一覧のリンクを読み取り、ファイルを取得して行を取り出す。
開設者の氏名（個人名）は取り込まない。

出力:
- data/facility.parquet（1 行が 1 施設。列は COLUMNS）
- data/source_file.parquet（取得したファイルの記録）
"""

import calendar
import csv
import io
import json
import logging
import re
import tempfile
import zipfile
from collections.abc import Callable, Iterator
from datetime import date, datetime
from html import unescape
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import duckdb
import openpyxl
from shared.fetch import fetch, fetch_file

from pipelines import tables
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

TYPES = {"理容所", "美容所", "クリーニング所"}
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
    r"(明治|大正|昭和|平成|令和|[MTSHR])\s*(\d+|元)\s*[.年]\s*(\d+)\s*[.月]\s*(\d+)"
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
    if m := re.fullmatch(r"(\d{4})[-/年]?(\d{1,2})[-/月]?(\d{1,2})日?", text.strip()):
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

NAGANO_PAGE = (
    "https://www.pref.nagano.lg.jp/shokusei/kenko/shokuhin/seikatsu/opendata.html"
)
NAGANO_KINDS = {"barber": "理容所", "beauty": "美容所", "cleaning": "クリーニング所"}


def nagano() -> list[tuple[str, str, Reader]]:
    """長野県（長野市・松本市を除く）。毎月の CSV（UTF-8）。列の並びは種類ごとに少し違うので位置で読む"""
    links = page_links(NAGANO_PAGE, r"/(\d{8})(barber|beauty|cleaning)\.csv$")
    latest = max(m.group(1) for _, m in links)

    def reader(path: Path) -> Iterator[dict]:
        rows = list(csv.reader(io.StringIO(path.read_bytes().decode("utf-8-sig"))))
        header = rows[0]
        last = len(header) - 1  # 管轄名称
        for r in rows[1:]:
            if len(r) < len(header) or r[2] not in TYPES:
                continue
            address = " ".join(x for x in r[5 : last - 1] if x.strip())
            city = r[4]
            # 所在地に郡名の無い行がある（「宮田村…」）。区市町村の列から郡名を足す
            if (
                "郡" in city
                and not address.startswith(city)
                and address.startswith(city.split("郡", 1)[1])
            ):
                address = city.split("郡", 1)[0] + "郡" + address
            yield {
                "facility_type": r[2],
                "name": r[3],
                "address": f"長野県{address}",
                "confirmed_date": to_date(r[last - 1]),
                "jurisdiction": r[last],
                "as_of_date": to_date(r[1]),
            }

    return [(url, NAGANO_PAGE, reader) for url, m in links if m.group(1) == latest]


YOKOHAMA_PAGE = "https://www.city.yokohama.lg.jp/kurashi/sumai-kurashi/seikatsu/kaiteki/kankyodata.html"


def yokohama() -> list[tuple[str, str, Reader]]:
    """横浜市。種類ごとの zip に区ごとの TSV（UTF-16）。電話番号は市外局番の無い 7 桁"""
    links = page_links(YOKOHAMA_PAGE, r"/(\d{8})(riyou|biyou|cleaning)\.zip$")
    latest = max(m.group(1) for _, m in links)
    as_of = to_date(latest)

    def reader(path: Path) -> Iterator[dict]:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if not info.filename.lower().endswith(".csv"):
                    continue
                text = tables.decode(archive.read(info))
                for r in csv.DictReader(io.StringIO(text), delimiter="\t"):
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
    r"^(理容所|美容所)(?:全)?届出施設一覧表（(令和\d+年\d+月\d+日)現在）$"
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
        (url, page, gifu_reader(kind, jurisdiction, as_of))
        for kind, (as_of, url, page) in best.items()
    ]


def gifu() -> list[tuple[str, str, Reader]]:
    """岐阜県（岐阜市を除く）は年ごとのパッケージ「理容所・美容所届出施設一覧（YYYY）」、岐阜市は 1 つのパッケージ"""
    packages = [
        p["name"]
        for p in ckan_search(GIFU_API, "理容所・美容所届出施設一覧")
        if re.fullmatch(r"理容所・美容所届出施設一覧（\d{4}[）)]", p["title"].strip())
    ]
    latest = sorted(packages)[-2:]  # 年の初めは新しい年のパッケージに全件一覧がまだ無い
    return gifu_latest(latest, "岐阜県") + gifu_latest(["c212016-075"], "岐阜市")


def place(address: str | None, prefecture: str, city: str | None = None) -> str | None:
    """都道府県（と市区町村）の抜けた所在地に足す"""
    if not address or address.startswith(prefecture):
        return address
    if city and not address.startswith(city):
        address = city + address
    return prefecture + address


def phone_number(value, area_code: str | None) -> str | None:
    """市外局番の無い番号（四日市市の「345-2783」）に足す。携帯の番号もそのまま残す"""
    phone = clean(value)
    if phone and area_code and len(re.sub(r"\D", "", phone)) <= 8:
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
) -> Reader:
    """指定した業種を読む。kind が None の場合は行の業種から判定する"""

    def reader(path: Path | zipfile.Path) -> Iterator[dict]:
        for r in tables.records(path):
            name = clean(r.get("name"))
            address = clean(r.get("address"))
            form = clean(r.get("business_form"))
            facility_type = kind
            if facility_type is None:
                industry = clean(r.get("industry")) or ""
                if industry.startswith("クリーニング業"):
                    facility_type = "クリーニング所"
                    form = industry
                elif industry in TYPES:
                    facility_type = industry
            if (
                not name
                or not address
                or address == "移動"
                or not facility_type
                or (form and "無店舗" in form)
            ):
                continue
            detail = clean(r.get("name_detail"))
            if detail and detail != name:
                name = f"{name} {detail}"
            if include_address_detail and (address_detail := clean(r.get("address_detail"))):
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
                KINDS[kind], jurisdiction, prefecture, city=jurisdiction, as_of=as_of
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
            for kind in KINDS.values():
                members = [
                    name
                    for name in archive.namelist()
                    if Path(name).suffix.lower() == ".csv"
                    and re.match(rf"^\d*{kind}施設一覧", Path(name).name)
                ]
                if len(members) != 1:
                    raise SystemExit(f"{package}: {kind}の一覧が一つに定まらない")
                load = table_reader(
                    kind, "前橋市", "群馬県", city="前橋市", as_of=as_of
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


NAGOYA_PAGE = "https://www.city.nagoya.jp/kenkofukushi/eisei/1014926/1015506/1015507.html"
KUMAMOTO_PAGES = {50: "理容所", 51: "美容所", 52: "クリーニング所"}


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
    for page_id, kind in KUMAMOTO_PAGES.items():
        page = f"https://www.city.kumamoto.jp/dynamic/opendata/pub/detail.aspx?c_id=38&id={page_id}"
        as_of, url = latest_city_register(page, kind)
        reader = table_reader(
            kind,
            "熊本市",
            "熊本県",
            area_code="096",
            as_of=as_of,
            include_address_detail=True,
        )
        files.append((url, page, require_facilities(reader, f"熊本市: {kind}")))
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


SOURCES: dict[str, tuple[str, str, Callable[[], list[tuple[str, str, Reader]]]]] = {
    # id: (公開した自治体, ライセンス, 取得するファイルの一覧)
    "nagano": ("長野県", "CC-BY-4.0", nagano),
    "yokohama": ("横浜市", "CC-BY-4.0", yokohama),
    "gifu": ("岐阜県・岐阜市", "CC-BY-2.0", gifu),
    "hamamatsu": ("浜松市", "CC-BY", hamamatsu),
    "nagoya_city": ("名古屋市", "CC-BY-4.0", nagoya),
    "kumamoto_city": ("熊本市", "CC-BY-4.0", kumamoto),
    "osaka_city_lodging": ("大阪市", "CC-BY-4.0", osaka_city_lodging),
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
                path = Path(tmp) / f"{source_id}_{i}{Path(urlsplit(url).path).suffix.lower()}"
                tables.pace_bodik(url)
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
