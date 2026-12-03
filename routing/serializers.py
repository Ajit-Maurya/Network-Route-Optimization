from decimal import Decimal

from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import Node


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
