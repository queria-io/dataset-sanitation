{# 名称・所在地の続く空白を 1 つにする。電話番号は数字とハイフンだけにする #}

select
    source_id,
    publisher,
    facility_type,
    business_type,
    business_form,
    trim(regexp_replace(name, '[\s　]+', ' ', 'g')) as name,
    trim(regexp_replace(address, '[\s　]+', ' ', 'g')) as address,
    nullif(regexp_replace(phone, '[^0-9-]', '', 'g'), '') as phone,
    permit_number,
    confirmed_date,
    jurisdiction,
    as_of_date,
    license_id,
    source_url,
    source_sha256,
    source_row
from {{ ref('raw_facility') }}
where name is not null and address is not null
