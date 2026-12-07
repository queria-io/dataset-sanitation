"""施設の所在地を Queria の geocoder（https://geocoder.queria.io）で座標と市区町村コードにする。

所在地ごとに 1 回だけ問い合わせ、25 件ずつの一括変換（POST /v1/forward/batch）で呼ぶ。
API キーは環境変数 QUERIA_API_KEY で渡す。

出力: data/geocode.parquet（address・latitude・longitude・lg_code・match_level・coordinates_level）
"""

import json
import logging
import os
import time
from pathlib import Path
from urllib.request import Request

import duckdb

from shared.fetch import request

logger = logging.getLogger("pipelines")

USER_AGENT = "dataset-sanitation (+https://github.com/queria-io/dataset-sanitation)"
ENDPOINT = "https://geocoder.queria.io/v1/forward/batch"
BATCH = 25
# 無料のキーは 1 分に 300 回まで
INTERVAL = 60 / 280
COLUMNS = {
    "address": "VARCHAR",
    "latitude": "DOUBLE",
    "longitude": "DOUBLE",
    "lg_code": "VARCHAR",
    "match_level": "VARCHAR",
    "coordinates_level": "VARCHAR",
}


def batch(addresses: list[str], key: str) -> list[dict]:
    body = json.dumps({"addresses": addresses}).encode()
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT} | (
        {"Authorization": f"Bearer {key}"} if key else {}
    )
    items = request(
        Request(ENDPOINT, data=body, headers=headers), lambda r: json.load(r)["results"]
    )
    rows = []
    for item in items:
        best = (item.get("results") or [{}])[0]
        rows.append(
            {
                "address": item["address"],
                "latitude": best.get("lat"),
                "longitude": best.get("lng"),
                "lg_code": best.get("lg_code"),
                "match_level": best.get("match_level"),
                "coordinates_level": best.get("coordinates_level"),
            }
        )
    return rows


def geocode(facility: Path, output: Path) -> None:
    key = os.environ.get("QUERIA_API_KEY")
    if not key:
        raise RuntimeError("QUERIA_API_KEY が無い（geocoder の API キー）")
    addresses = [
        r[0]
        for r in duckdb.sql(
            f"select distinct address from '{facility}' where address is not null"
        ).fetchall()
    ]
    rows = []
    for start in range(0, len(addresses), BATCH):
        rows += batch(addresses[start : start + BATCH], key)
        time.sleep(INTERVAL)
    logger.info(
        "geocode: %d addresses, %d with coordinates",
        len(rows),
        sum(r["latitude"] is not None for r in rows),
    )
    lines = output.with_suffix(".jsonl")
    lines.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    con = duckdb.connect()
    con.execute(
        f"copy (select * from read_json('{lines}', format = 'newline_delimited', columns = {COLUMNS})) to '{output}'"
    )
    con.close()
    lines.unlink()
