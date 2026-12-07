"""理容所・美容所・クリーニング所の一覧のデータパイプライン。

1. lists: 都道府県・市が公開する一覧を取得し、1 つの形にそろえる
2. dbt: dbt ビルド
"""

import logging

from dbt.cli.main import dbtRunner

from pipelines.lists import download_lists

# dbt を読み込むとルートロガーが先に設定されるので、force で上書きする
logging.basicConfig(level=logging.INFO, format="%(message)s", force=True)
logger = logging.getLogger("pipelines")


def dbt_build():
    dbt = dbtRunner()
    for command in (["deps"], ["build"], ["docs", "generate"]):
        if not dbt.invoke(command).success:
            raise SystemExit(f"dbt {' '.join(command)} failed")


def main():
    logger.info("1/2: lists (都道府県・市の一覧)")
    download_lists()

    logger.info("2/2: dbt build")
    dbt_build()


if __name__ == "__main__":
    main()
