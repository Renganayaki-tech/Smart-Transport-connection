from rest_framework import serializers

from .models import Business


class BusinessSerializer(serializers.ModelSerializer):

    class Meta:
        model = Business

        fields = [
            "id",
            "business_name",
            "phone_number",
            "email",
            "address",
            "city",
            "state",
            "pincode",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

class BusinessDirectorySerializer(serializers.ModelSerializer):

    class Meta:
        model = Business

        fields = [
            "id",
            "business_name",
            "city",
            "state",
        ]

        read_only_fields = fields