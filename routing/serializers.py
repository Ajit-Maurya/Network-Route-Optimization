import datetime
from decimal import Decimal

from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import Edge, Node, RouteQuery


class StrictCharField(serializers.CharField):
    """CharField that rejects numbers instead of silently converting 123 to "123"."""

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class NodeSerializer(serializers.ModelSerializer):
    name = StrictCharField(
        max_length=100,
        validators=[
            UniqueValidator(
                queryset=Node.objects.all(), message="A node with this name already exists."
            )
        ],
    )

    class Meta:
        model = Node
        fields = ["id", "name"]


class StrictDecimalField(serializers.DecimalField):
    """DecimalField that only accepts JSON numbers, not strings like "12.5" or booleans."""

    def to_internal_value(self, data):
        if isinstance(data, bool) or not isinstance(data, (int, float)):
            self.fail("invalid")
        return super().to_internal_value(data)


class EdgeCreateSerializer(serializers.Serializer):
    source = StrictCharField(max_length=100)
    destination = StrictCharField(max_length=100)
    # Matches the DECIMAL(10, 3) column: up to 7 integer digits and 3 decimal places.
    latency = StrictDecimalField(
        max_digits=10,
        decimal_places=3,
        min_value=Decimal("0.001"),
        coerce_to_string=False,
    )


class RouteRequestSerializer(serializers.Serializer):
    source = StrictCharField(max_length=100)
    destination = StrictCharField(max_length=100)


class ISODateTimeField(serializers.Field):
    """Accepts an ISO 8601 datetime (``Z``/offset/naive-as-UTC) or a plain ``YYYY-MM-DD`` date.

    A plain date means the whole day: midnight when used as a lower bound, the last
    microsecond of the day when ``end_of_day`` is set (an upper bound).
    """

    default_error_messages = {
        "invalid": "Enter a valid ISO 8601 date or datetime, e.g. 2026-02-20 or 2026-02-20T14:32:00Z."
    }

    def __init__(self, *, end_of_day=False, **kwargs):
        super().__init__(**kwargs)
        self.end_of_day = end_of_day

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        value = data.strip()
        try:
            day = parse_date(value)
            if day is not None:
                time = datetime.time.max if self.end_of_day else datetime.time.min
                return datetime.datetime.combine(day, time, tzinfo=datetime.timezone.utc)
            moment = parse_datetime(value)
        except ValueError:
            self.fail("invalid")
        if moment is None:
            self.fail("invalid")
        if timezone.is_naive(moment):
            moment = moment.replace(tzinfo=datetime.timezone.utc)
        return moment


class HistoryQuerySerializer(serializers.Serializer):
    """Validates the query string of GET /routes/history. Every parameter is optional."""

    DEFAULT_LIMIT = 100
    MAX_LIMIT = 1000

    source = StrictCharField(max_length=100, required=False)
    destination = StrictCharField(max_length=100, required=False)
    limit = serializers.IntegerField(
        min_value=1, max_value=MAX_LIMIT, required=False, default=DEFAULT_LIMIT
    )
    date_from = ISODateTimeField(required=False)
    date_to = ISODateTimeField(required=False, end_of_day=True)

    def validate(self, attrs):
        date_from, date_to = attrs.get("date_from"), attrs.get("date_to")
        if date_from and date_to and date_from > date_to:
            raise serializers.ValidationError("date_from must not be after date_to.")
        return attrs


class RouteQuerySerializer(serializers.ModelSerializer):
    total_latency = serializers.FloatField(allow_null=True)

    class Meta:
        model = RouteQuery
        fields = [
            "id",
            "source",
            "destination",
            "total_latency",
            "path",
            "created_at",
            "status",
            "error",
        ]


class EdgeSerializer(serializers.ModelSerializer):
    """Read-only view of a stored edge, with the node names in stored (canonical) order."""

    source = serializers.CharField(source="node_a.name", read_only=True)
    destination = serializers.CharField(source="node_b.name", read_only=True)
    latency = serializers.FloatField(read_only=True)

    class Meta:
        model = Edge
        fields = ["id", "source", "destination", "latency"]
