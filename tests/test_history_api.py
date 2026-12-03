from datetime import datetime, timezone
from decimal import Decimal

import pytest

from routing.models import RouteQuery
from tests.helpers import assert_error

pytestmark = pytest.mark.django_db

URL = "/routes/history"


def at(day, hour=0, minute=0, second=0, month=2):
    return datetime(2026, month, day, hour, minute, second, tzinfo=timezone.utc)


def make_query(source="A", destination="D", status="success", at=None, **overrides):
    """Create a history row; `at` overrides the auto-set created_at."""
    fields = {"total_latency": Decimal("23.4"), "path": [source, destination], "error": None}
    if status != "success":
        fields.update(total_latency=None, path=None, error="something went wrong")
    fields.update(overrides)
    row = RouteQuery.objects.create(source=source, destination=destination, status=status, **fields)
    if at is not None:
        RouteQuery.objects.filter(pk=row.pk).update(created_at=at)
    return row


def get_history(client, **params):
    return client.get(URL, params)


def ids(response):
    return [item["id"] for item in response.json()]


# --- shape and ordering ---------------------------------------------------------------


def test_history_empty_returns_empty_list(api_client):
    response = get_history(api_client)

    assert response.status_code == 200
    assert response.json() == []


def test_history_returns_fields(api_client):
    row = make_query("A", "D", at=at(20, 14, 32), path=["A", "B", "D"])

    response = get_history(api_client)

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": row.id,
            "source": "A",
            "destination": "D",
            "total_latency": 23.4,
            "path": ["A", "B", "D"],
            "created_at": "2026-02-20T14:32:00Z",
            "status": "success",
            "error": None,
        }
    ]


def test_history_newest_first(api_client):
    middle = make_query(at=at(20, 12))
    newest = make_query(at=at(21, 9))
    oldest = make_query(at=at(19, 18))

    assert ids(get_history(api_client)) == [newest.id, middle.id, oldest.id]


def test_history_same_timestamp_higher_id_first(api_client):
    first = make_query(at=at(20, 12))
    second = make_query(at=at(20, 12))

    assert ids(get_history(api_client)) == [second.id, first.id]


def test_history_includes_failed_queries(api_client):
    make_query("A", "D", "success", at=at(20, 10))
    make_query("A", "E", "no_path", at=at(20, 11))
    make_query("A", "Nope", "error", at=at(20, 12))

    body = get_history(api_client).json()

    assert [item["status"] for item in body] == ["error", "no_path", "success"]
    failed = body[0]
    assert failed["total_latency"] is None and failed["path"] is None
    assert failed["error"] == "something went wrong"


def test_history_is_a_single_query(api_client, django_assert_num_queries):
    for _ in range(5):
        make_query()

    with django_assert_num_queries(1):
        get_history(api_client)


def test_history_unsupported_method_405(api_client):
    assert_error(api_client.post(URL, {}, format="json"), 405)


# --- source / destination filters -----------------------------------------------------


def test_history_filter_source(api_client):
    wanted = make_query("A", "D")
    make_query("B", "C")

    assert ids(get_history(api_client, source="A")) == [wanted.id]


def test_history_filter_destination(api_client):
    make_query("A", "D")
    wanted = make_query("B", "C")

    assert ids(get_history(api_client, destination="C")) == [wanted.id]


def test_history_filter_source_and_destination(api_client):
    first = make_query("A", "D", at=at(20, 10))
    make_query("A", "C", at=at(20, 11))
    make_query("B", "D", at=at(20, 12))
    second = make_query("A", "D", at=at(20, 13))

    assert ids(get_history(api_client, source="A", destination="D")) == [second.id, first.id]


def test_history_filter_is_case_sensitive(api_client):
    make_query("ServerA", "D")

    assert get_history(api_client, source="servera").json() == []
    assert len(get_history(api_client, source="ServerA").json()) == 1


def test_history_unknown_filter_ignored(api_client):
    make_query()
    make_query()

    response = get_history(api_client, colour="blue")

    assert response.status_code == 200
    assert len(response.json()) == 2


# --- limit ------------------------------------------------------------------------------


def test_history_limit(api_client):
    oldest = make_query(at=at(18))
    middle = make_query(at=at(19))
    newest = make_query(at=at(20))

    response = get_history(api_client, limit=2)

    assert ids(response) == [newest.id, middle.id]
    assert oldest.id not in ids(response)


@pytest.mark.parametrize("limit", ["0", "-1", "abc", "1.5", "", "1001"])
def test_history_limit_invalid_400(api_client, limit):
    message = assert_error(get_history(api_client, limit=limit), 400)

    assert "limit" in message


def test_history_limit_max_accepted(api_client):
    make_query()

    assert get_history(api_client, limit=1000).status_code == 200


def test_history_default_limit_is_100(api_client):
    RouteQuery.objects.bulk_create(
        [RouteQuery(source="A", destination="D", status="no_path") for _ in range(101)]
    )

    assert len(get_history(api_client).json()) == 100


# --- date filters -----------------------------------------------------------------------


def test_history_date_from(api_client):
    make_query(at=at(19, 23, 59, 59))
    wanted = make_query(at=at(20, 0, 0, 1))

    assert ids(get_history(api_client, date_from="2026-02-20T00:00:00Z")) == [wanted.id]


def test_history_date_to(api_client):
    wanted = make_query(at=at(20, 10))
    make_query(at=at(20, 10, 0, 1))

    assert ids(get_history(api_client, date_to="2026-02-20T10:00:00Z")) == [wanted.id]


def test_history_date_bounds_are_inclusive(api_client):
    start = make_query(at=at(20, 9))
    end = make_query(at=at(20, 17))

    response = get_history(api_client, date_from="2026-02-20T09:00:00Z", date_to="2026-02-20T17:00:00Z")

    assert sorted(ids(response)) == sorted([start.id, end.id])


def test_history_date_range(api_client):
    make_query(at=at(18))
    inside = make_query(at=at(20))
    make_query(at=at(22))

    response = get_history(api_client, date_from="2026-02-19T00:00:00Z", date_to="2026-02-21T00:00:00Z")

    assert ids(response) == [inside.id]


def test_history_date_only_values_cover_whole_days(api_client):
    before = make_query(at=at(19, 23, 59))
    first = make_query(at=at(20, 0, 0))
    last = make_query(at=at(21, 23, 59, 59))
    after = make_query(at=at(22, 0, 0))

    response = get_history(api_client, date_from="2026-02-20", date_to="2026-02-21")

    assert sorted(ids(response)) == sorted([first.id, last.id])
    assert before.id not in ids(response) and after.id not in ids(response)


def test_history_date_with_utc_offset(api_client):
    wanted = make_query(at=at(20, 14, 30))
    make_query(at=at(20, 14, 29))

    # 20:00 at +05:30 is 14:30 UTC.
    assert ids(get_history(api_client, date_from="2026-02-20T20:00:00+05:30")) == [wanted.id]


def test_history_naive_datetime_treated_as_utc(api_client):
    wanted = make_query(at=at(20, 14, 30))
    make_query(at=at(20, 14, 29))

    assert ids(get_history(api_client, date_from="2026-02-20T14:30:00")) == [wanted.id]


@pytest.mark.parametrize("param", ["date_from", "date_to"])
@pytest.mark.parametrize("value", ["garbage", "2026-13-45", "2026-02-30", "20/02/2026", ""])
def test_history_date_invalid_400(api_client, param, value):
    message = assert_error(get_history(api_client, **{param: value}), 400)

    assert param in message


def test_history_date_from_after_to_400(api_client):
    message = assert_error(
        get_history(api_client, date_from="2026-02-21T00:00:00Z", date_to="2026-02-20T00:00:00Z"), 400
    )

    assert "date_from" in message


# --- everything together ------------------------------------------------------------------


def test_history_all_filters_together(api_client):
    make_query("A", "D", at=at(19, 12))  # too early
    make_query("A", "D", at=at(23, 12))  # too late
    make_query("B", "D", at=at(20, 12))  # wrong source
    make_query("A", "C", at=at(20, 13))  # wrong destination
    older = make_query("A", "D", at=at(20, 10))
    newer = make_query("A", "D", at=at(21, 10))

    response = get_history(
        api_client,
        source="A",
        destination="D",
        date_from="2026-02-20",
        date_to="2026-02-21",
        limit=1,
    )
    assert ids(response) == [newer.id]

    response = get_history(
        api_client, source="A", destination="D", date_from="2026-02-20", date_to="2026-02-21", limit=5
    )
    assert ids(response) == [newer.id, older.id]
