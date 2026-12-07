{# 食品営業施設（食品衛生法の営業許可・営業届出）の一覧。1 行が配布元の一覧の 1 行。座標と市区町村コードは所在地から geocoder で求めたもの #}

select
    f.source_id,
    f.publisher,
    f.business_type,
    f.business_form,
    f.name,
    f.address,
    f.phone,
    g.latitude,
    g.longitude,
    left(g.lg_code, 5) as city_code,
    g.match_level as geocoding_level,
    f.permit_number,
    f.confirmed_date as permit_date,
    f.jurisdiction,
    f.as_of_date,
    f.license_id,
    f.source_url,
    s.page_url as source_page_url,
    f.source_sha256,
    f.source_row
from {{ ref('stg_facility') }} as f
left join {{ ref('stg_source_file') }} as s on s.sha256 = f.source_sha256
left join {{ ref('int_geocode') }} as g on g.address = f.address
where f.facility_type = '食品営業施設'
order by f.source_id, f.source_url, f.source_row
