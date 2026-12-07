{# 所在地ごとの geocoder の結果 (data/geocode.parquet、pipelines/geocode.py が書く) #}

select * from read_parquet('data/geocode.parquet')
