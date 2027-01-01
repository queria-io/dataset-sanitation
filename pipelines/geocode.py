"""施設の所在地を Queria の geocoder（https://geocoder.queria.io）で座標と市区町村コードにする。

所在地ごとに 1 回だけ問い合わせ、25 件ずつの一括変換（POST /v1/forward/batch）で呼ぶ。
Sync は GitHub OIDC を使う。ローカル実行時だけ QUERIA_API_KEY を使う。

dbt の intermediate のモデル int_geocode から呼ぶ。
"""

import http.client
import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request

import pyarrow as pa
from shared.fetch import request
from shared.scripts import queria_token

logger = logging.getLogger("pipelines")

USER_AGENT = "dataset-sanitation (+https://github.com/queria-io/dataset-sanitation)"
ENDPOINT = "https://geocoder.queria.io/v1/forward/batch"
BATCH = 25
# 無料のキーは 1 分に 300 回まで。送り出しの間隔でこれを守り、応答待ちは並行させる
INTERVAL = 60 / 280
WORKERS = 8
# 再試行しても失敗したバッチの所在地は座標なしにして進む。この割合を超えたら止める
MAX_FAILED = 0.05
SCHEMA = pa.schema(
    [
        ("address", pa.string()),
        ("latitude", pa.float64()),
        ("longitude", pa.float64()),
        ("local_government_code", pa.string()),
        ("match_level", pa.string()),
        ("coordinates_level", pa.string()),
    ]
)


def batch(addresses: list[str]) -> list[dict]:
    body = json.dumps({"addresses": addresses}).encode()
    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
        "Authorization": f"Bearer {queria_token.geocoder_token()}",
    }
    items = request(
        Request(ENDPOINT, data=body, headers=headers), lambda r: json.load(r)["results"]
    )
    rows = []
    for item in items:
        best = (item.get("results") or [{}])[0]
        rows.append(
            {
                "address": item["address"],
                "latitude": best.get("latitude"),
                "longitude": best.get("longitude"),
                "local_government_code": best.get("local_government_code"),
                "match_level": best.get("match_level"),
                "coordinates_level": best.get("coordinates_level"),
            }
        )
    return rows


def settle(future, chunk: list[str]) -> list[dict] | None:
    # 再試行しきって残った通信の失敗を拾う。応答の読み取りで出たタイムアウトや接続断は
    # URLError に包まれずに TimeoutError などの OSError や IncompleteRead で届く
    try:
        return future.result()
    except (OSError, http.client.HTTPException) as error:
        if isinstance(error, HTTPError) and error.code in (401, 403):
            raise RuntimeError(f"Geocoder authorization failed (HTTP {error.code})") from None
        logger.warning("geocode: batch of %d failed (%s)", len(chunk), error)
        return None


def geocode(addresses: list[str]) -> pa.Table:
    if os.environ.get("QUERIA_GEOCODE_OFFLINE") == "1":
        return pa.Table.from_pylist([{"address": a} for a in addresses], schema=SCHEMA)
    if addresses:
        # 認証に失敗したら全バッチをキューに積む前に止める。
        queria_token.geocoder_token()
    chunks = [addresses[i : i + BATCH] for i in range(0, len(addresses), BATCH)]
    with ThreadPoolExecutor(WORKERS) as pool:
        futures = []
        for chunk in chunks:
            futures.append(pool.submit(batch, chunk))
            time.sleep(INTERVAL)
        results = [settle(f, chunk) for f, chunk in zip(futures, chunks)]
    failed = sum(r is None for r in results)
    if failed > len(chunks) * MAX_FAILED:
        raise RuntimeError(f"geocoder のバッチが {failed}/{len(chunks)} 失敗した")
    rows = [
        row
        for r, chunk in zip(results, chunks)
        for row in (r if r is not None else [{"address": a} for a in chunk])
    ]
    logger.info(
        "geocode: %d addresses, %d with coordinates, %d failed batches",
        len(rows),
        sum(r.get("latitude") is not None for r in rows),
        failed,
    )
    return pa.Table.from_pylist(rows, schema=SCHEMA)
