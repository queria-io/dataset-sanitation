-- 1 行が配布元の一覧の 1 行。同じファイルの同じ行が 2 回入っていないこと
select source_url, source_row, count(*) as n
from {{ ref('facilities') }}
group by all
having count(*) > 1
