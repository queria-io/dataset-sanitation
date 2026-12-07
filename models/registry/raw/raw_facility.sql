{# 取得した一覧の行 (data/facility.parquet、pipelines/lists.py が書く)。配布元ごとの列を 1 つの形にそろえたもの #}

select * from read_parquet('data/facility.parquet')
