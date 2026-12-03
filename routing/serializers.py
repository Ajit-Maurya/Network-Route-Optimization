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
