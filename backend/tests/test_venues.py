import pytest

from app.venues.registry import (
    VENUES,
    DataSource,
    SourceConfidence,
    get_venue,
    primary_venue_for_source,
    venues_for_source,
)


def test_codes_unique():
    codes = [v.code for v in VENUES]
    assert len(codes) == len(set(codes))


def test_bybit_data_is_shown_under_best_matching_indian_venue():
    assert primary_venue_for_source(DataSource.BYBIT).code == "coinswitch"


def test_bybit_venues_ordered_by_confidence():
    codes = [v.code for v in venues_for_source(DataSource.BYBIT)]
    assert codes[0] == "coinswitch"
    assert set(codes) == {"coinswitch", "shark_exchange", "coindcx"}


def test_delta_is_direct_not_proxy():
    delta = get_venue("delta_india")
    assert delta.source_confidence is SourceConfidence.DIRECT
    assert not delta.is_proxy


def test_proxy_venues_are_flagged():
    for code in ("coinswitch", "shark_exchange", "coindcx"):
        assert get_venue(code).is_proxy


def test_shark_has_no_xaut_options():
    assert "XAUT" not in get_venue("shark_exchange").option_underlyings


def test_unknown_venue():
    with pytest.raises(KeyError):
        get_venue("nope")


async def test_venues_endpoint(client):
    r = await client.get("/api/v1/venues")
    assert r.status_code == 200
    by_code = {v["code"]: v for v in r.json()}
    assert by_code["coinswitch"]["data_source"] == "bybit"
    assert "Bybit" not in by_code["coinswitch"]["data_source_label"]
    assert "Bybit" not in r.text
    assert by_code["coinswitch"]["is_proxy"] is True
    assert by_code["delta_india"]["is_proxy"] is False


async def test_primary_endpoint(client):
    r = await client.get("/api/v1/venues/primary/bybit")
    assert r.status_code == 200
    assert r.json()["display_name"] == "CoinSwitch"
    assert (await client.get("/api/v1/venues/primary/nope")).status_code == 422
