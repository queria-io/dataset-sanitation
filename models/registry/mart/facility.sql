{# 理容所・美容所・クリーニング所の一覧。1 行が配布元の一覧の 1 行 #}

select
    f.source_id,
    f.publisher,
    f.facility_type,
    f.business_form,
    f.name,
    f.address,
    f.phone,
    f.permit_number,
    f.confirmed_date,
    f.jurisdiction,
    f.as_of_date,
    f.license_id,
    f.source_url,
    s.page_url as source_page_url,
    f.source_sha256,
    f.source_row
from {{ ref('stg_facility') }} as f
left join {{ ref('stg_source_file') }} as s on s.sha256 = f.source_sha256
order by f.source_id, f.source_url, f.source_row
