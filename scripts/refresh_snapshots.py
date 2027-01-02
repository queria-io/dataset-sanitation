"""港区・中野区・愛知県・姫路市の一覧を日本から取得し、assets.queria.io に置く。

配布元のサーバーから GitHub Actions では取得できないので、ビルドはここで置いたファイルを読む。
日本の回線から `uv run python scripts/refresh_snapshots.py --upload` で実行し、出力された日付を
pipelines/lists.py の SNAPSHOTS に書いて PR にする。
同じ名前で上書きすると CDN が古い中身を返し続けるので、名前には取得した日付を入れる。
アップロードは Cloudflare の公式 CLI（cf）で行う。目録（.json）は最後に置く。
"""

import argparse
import json
import mimetypes
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shared.fetch import fetch_file  # noqa: E402

from pipelines.lists import USER_AGENT, aichi_files, himeji_files, minato_files, nakano_files  # noqa: E402

BUCKET = "queria-assets"
PREFIX = "sanitation"
LISTINGS = {
    "minato": minato_files,
    "nakano": nakano_files,
    "aichi_prefecture": aichi_files,
    "himeji_city": himeji_files,
}


def cf_env() -> dict:
    # cf は複数のアカウントに入っていると非対話で止まるので、バケットを持つアカウントを環境変数で渡す
    if not os.environ.get("CLOUDFLARE_ACCOUNT_ID"):
        raise SystemExit("CLOUDFLARE_ACCOUNT_ID が無い（assets.queria.io のバケットを持つ Cloudflare のアカウント ID）")
    return dict(os.environ)


def exists(key: str) -> bool:
    """バケットに key があるか。CDN を通さずに確かめる（無い URL を CDN に聞くと 404 がキャッシュされる）"""
    result = subprocess.run(
        ["cf", "r2", "objects", "get", key, "--bucket-name", BUCKET],
        capture_output=True,
        env=cf_env(),
    )
    if result.returncode == 0:
        return True
    if b"does not exist" in result.stderr:
        return False
    raise SystemExit(f"{key}: 有無を確かめられない\n{result.stderr.decode(errors='replace')}")


def put(key: str, path: Path, content_type: str) -> None:
    subprocess.run(
        [
            "cf", "r2", "objects", "put", key,
            "--bucket-name", BUCKET,
            "--file", str(path),
            "--content-type", content_type,
        ],
        check=True,
        env=cf_env(),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sources", nargs="*", default=list(LISTINGS), help="・".join(LISTINGS))
    parser.add_argument("--upload", action="store_true", help="assets.queria.io に置く")
    parser.add_argument("--out", default="data/snapshots", help="書き出し先のディレクトリ")
    args = parser.parse_args()

    if args.upload:
        cf_env()  # 取得の前に、置けるかを確かめる
    stamp = date.today().strftime("%Y%m%d")
    for source_id in args.sources:
        name = f"{source_id}-{stamp}"
        out_dir = Path(args.out) / name
        out_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for url, page, kind, as_of in LISTINGS[source_id]():
            file_name = Path(urlsplit(url).path).name
            row = fetch_file(url, out_dir / file_name, user_agent=USER_AGENT, timeout=180)
            as_of_date = as_of.isoformat() if as_of else None
            files.append({"name": file_name, "page_url": page, "kind": kind, "as_of_date": as_of_date, **row})
            print(f"{source_id}: {file_name} {row['bytes']} bytes")
        manifest = Path(args.out) / f"{name}.json"
        manifest.write_text(
            json.dumps({"source_id": source_id, "files": files}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        if not args.upload:
            print(f"置くときは --upload を付ける（{PREFIX}/{name}.json）")
            continue
        keys = [f"{PREFIX}/{name}.json", *(f"{PREFIX}/{name}/{f['name']}" for f in files)]
        if found := [k for k in keys if exists(k)]:
            raise SystemExit(f"既に置いてあるので上書きしない: {', '.join(found)}（翌日以降に取り直す）")
        for f in files:
            # 中身は配布元のファイルのまま置くので、文字コードは決め打ちしない
            put(f"{PREFIX}/{name}/{f['name']}", out_dir / f["name"], mimetypes.guess_type(f["name"])[0] or "application/octet-stream")
        put(f"{PREFIX}/{name}.json", manifest, "application/json")
        print(f"置いた: https://assets.queria.io/{PREFIX}/{name}.json")
    print(f'pipelines/lists.py の SNAPSHOTS を "{stamp}" にする')


if __name__ == "__main__":
    main()
