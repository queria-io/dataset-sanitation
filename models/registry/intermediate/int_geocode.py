"""所在地ごとの geocoder の結果（pipelines/geocode.py）。座標と市区町村コードは配布元の値ではなく、所在地から求めた加工の結果"""

from pipelines import geocode


def model(dbt, session):
    addresses = dbt.ref("stg_facility").project("address").distinct().order("address")
    return geocode.geocode([a for (a,) in addresses.fetchall()])
