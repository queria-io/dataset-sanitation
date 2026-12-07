{# 所在地ごとの geocoder の結果 #}

select address, latitude, longitude, lg_code, match_level
from {{ ref('raw_geocode') }}
