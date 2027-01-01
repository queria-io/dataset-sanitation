import functools
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import TestCase
from unittest.mock import patch

from pipelines import geocode

# 25 件ずつ 40 バッチ。1 バッチの失敗は 5% の内側、3 バッチは外側
ADDRESSES = [f"東京都千代田区{i}" for i in range(25 * 40)]
SLOW = {ADDRESSES[0]}


class Geocoder(BaseHTTPRequestHandler):
    """SLOW の所在地を含むバッチだけ、クライアントの読み取りの待ち時間より遅く応える。"""

    slow = SLOW

    def do_POST(self):
        addresses = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["addresses"]
        if self.slow & set(addresses):
            time.sleep(1)
        body = json.dumps(
            {"results": [{"address": a, "results": [{"latitude": 35.0, "longitude": 139.0}]} for a in addresses]}
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    # 並行する接続を受けきれるように、待ち行列の既定の 5 を広げる
    request_queue_size = 64


class GeocodeTimeoutTests(TestCase):
    @patch.dict("os.environ", {"QUERIA_GEOCODE_OFFLINE": "1"})
    def test_offline(self):
        with patch.object(geocode, "request") as request:
            rows = geocode.geocode(["a", "b"])
            request.assert_not_called()
            self.assertEqual(rows.schema, geocode.SCHEMA)
            self.assertEqual(rows["address"].to_pylist(), ["a", "b"])
            self.assertEqual(rows["latitude"].null_count, 2)

    def serve(self, slow: set[str]):
        handler = type("Handler", (Geocoder,), {"slow": slow})
        server = Server(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        # 読み取りのタイムアウトを短くし、再試行は 1 回だけにする
        quick = functools.partial(geocode.request, timeout=0.3, retries=1, backoff=0)
        for target, value in (
            ("ENDPOINT", f"http://127.0.0.1:{server.server_port}/v1/forward/batch"),
            ("INTERVAL", 0),
            ("request", quick),
        ):
            patcher = patch.object(geocode, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_timed_out_batch_counts_as_failed(self):
        self.serve(SLOW)
        with patch.object(geocode.queria_token, "geocoder_token", lambda: "test", create=True):
            table = geocode.geocode(ADDRESSES).to_pylist()
        self.assertEqual([r["address"] for r in table], ADDRESSES)
        without = [r["address"] for r in table if r["latitude"] is None]
        self.assertEqual(without, ADDRESSES[:25])

    def test_stops_when_timeouts_exceed_the_limit(self):
        self.serve({ADDRESSES[0], ADDRESSES[25], ADDRESSES[50]})
        with patch.object(geocode.queria_token, "geocoder_token", lambda: "test", create=True):
            with self.assertRaisesRegex(RuntimeError, "3/40"):
                geocode.geocode(ADDRESSES)
