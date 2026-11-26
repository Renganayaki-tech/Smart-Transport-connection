import uuid

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from .managers import (
    UserManager,
    normalize_email_address,
    normalize_phone_number,
)


class User(AbstractUser):
    """
    Custom User model for ManiLoad.

    Supports phone-only, email-only and combined accounts.
    """

    username = None

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    phone_number = models.CharField(
        max_length=16,
        unique=True,
        null=True,
        blank=True,
    )

    email = models.EmailField(
        unique=True,
        null=True,
        blank=True,
    )

    phone_verified_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    email_verified_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    USERNAME_FIELD = "phone_number"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    (
                        Q(phone_number__isnull=False)
                        & ~Q(phone_number="")
                    )
                    |
                    (
                        Q(email__isnull=False)
                        & ~Q(email="")
                    )
                ),
                name="user_requires_phone_or_email",
            ),
        ]

    def save(self, *args, **kwargs):
        self.phone_number = normalize_phone_number(
            self.phone_number
        )

        self.email = normalize_email_address(
            self.email
        )

        if not self.phone_number and not self.email:
            raise ValidationError(
                "A phone number or email address is required."
            )

        return super().save(*args, **kwargs)

    def __str__(self):
        return (
            self.phone_number
            or self.email
            or str(self.pk)
        )
