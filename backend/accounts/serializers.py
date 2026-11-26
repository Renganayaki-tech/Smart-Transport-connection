from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError as DjangoValidationError
from django.contrib.auth.password_validation import validate_password

from rest_framework import serializers

from .models import User
from .managers import (
    normalize_phone_number,
    normalize_email_address,
)


class UserRegistrationSerializer(serializers.ModelSerializer):

    password = serializers.CharField(
        write_only=True,
        min_length=8,
        style={"input_type": "password"},
    )

    confirm_password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )

    phone_number = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    email = serializers.EmailField(
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    class Meta:
        model = User
        fields = [
            "id",
            "phone_number",
            "email",
            "password",
            "confirm_password",
        ]
        read_only_fields = ["id"]

    def validate_phone_number(self, value):
        try:
            normalized = normalize_phone_number(value)
        except (ValueError, DjangoValidationError) as error:
            raise serializers.ValidationError(str(error))

        if normalized and User.objects.filter(
            phone_number=normalized
        ).exists():
            raise serializers.ValidationError(
                "This phone number is already registered."
            )

        return normalized

    def validate_email(self, value):
        try:
            normalized = normalize_email_address(value)
        except (ValueError, DjangoValidationError) as error:
            raise serializers.ValidationError(str(error))

        if normalized and User.objects.filter(
            email=normalized
        ).exists():
            raise serializers.ValidationError(
                "This email address is already registered."
            )

        return normalized

    def validate(self, attrs):
        phone_number = attrs.get("phone_number")
        email = attrs.get("email")

        if not phone_number and not email:
            raise serializers.ValidationError({
                "contact": "Provide a phone number or email address."
            })

        password = attrs.get("password")
        confirm_password = attrs.get("confirm_password")

        if password != confirm_password:
            raise serializers.ValidationError({
                "confirm_password": "Passwords do not match."
            })

        try:
            validate_password(password)
        except DjangoValidationError as error:
            raise serializers.ValidationError({
                "password": list(error.messages)
            })

        return attrs

    def create(self, validated_data):
        validated_data.pop("confirm_password")
        password = validated_data.pop("password")

        user = User.objects.create_user(
            password=password,
            **validated_data
        )

        return user


class UserLoginSerializer(serializers.Serializer):

    identifier = serializers.CharField(
        write_only=True,
        trim_whitespace=True,
    )

    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )

    def validate(self, attrs):

        identifier = attrs.get("identifier")
        password = attrs.get("password")

        user = authenticate(
            request=self.context.get("request"),
            username=identifier,
            password=password,
        )

        if user is None:
            raise serializers.ValidationError(
                "Invalid phone number/email or password."
            )

        return {
            "user": user,
        }
