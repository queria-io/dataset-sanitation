"""施設の所在地を Queria の geocoder（https://geocoder.queria.io）で座標と市区町村コードにする。

所在地ごとに 1 回だけ問い合わせ、25 件ずつの一括変換（POST /v1/forward/batch）で呼ぶ。
API キーは環境変数 QUERIA_API_KEY で渡す。

dbt の intermediate のモデル int_geocode から呼ぶ。
"""

import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request

import pyarrow as pa
from shared.fetch import request

logger = logging.getLogger("pipelines")

USER_AGENT = "dataset-sanitation (+https://github.com/queria-io/dataset-sanitation)"
ENDPOINT = "https://geocoder.queria.io/v1/forward/batch"
BATCH = 25
# 無料のキーは 1 分に 300 回まで。送り出しの間隔でこれを守り、応答待ちは並行させる
INTERVAL = 60 / 280
WORKERS = 8
SCHEMA = pa.schema(
    [
        ("address", pa.string()),
        ("latitude", pa.float64()),
        ("longitude", pa.float64()),
        ("lg_code", pa.string()),
        ("match_level", pa.string()),
        ("coordinates_level", pa.string()),
    ]
)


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


def geocode(addresses: list[str]) -> pa.Table:
    key = os.environ.get("QUERIA_API_KEY")
    if not key:
        raise RuntimeError("QUERIA_API_KEY が無い（geocoder の API キー）")
    chunks = [addresses[i : i + BATCH] for i in range(0, len(addresses), BATCH)]
    with ThreadPoolExecutor(WORKERS) as pool:
        futures = []
        for chunk in chunks:
            futures.append(pool.submit(batch, chunk, key))
            time.sleep(INTERVAL)
        rows = [row for f in futures for row in f.result()]
    logger.info(
        "geocode: %d addresses, %d with coordinates",
        len(rows),
        sum(r["latitude"] is not None for r in rows),
    )
    return pa.Table.from_pylist(rows, schema=SCHEMA)
