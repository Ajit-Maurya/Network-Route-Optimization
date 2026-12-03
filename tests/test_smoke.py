import pytest
from django.db import connection


@pytest.mark.django_db
def test_db_connection_is_mysql_and_answers_select_1():
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        assert cursor.fetchone() == (1,)
    assert connection.vendor == "mysql"
