import re

from django.contrib.auth.base_user import BaseUserManager
from django.core.exceptions import ValidationError
from django.core.validators import validate_email


def normalize_phone_number(phone_number):
    """
    Normalize and validate an international phone number.

    Example:
        +91 98765-43210 -> +919876543210
    """

    if phone_number is None:
        return None

    if not isinstance(phone_number, str):
        raise ValidationError("Phone number must be text.")

    phone_number = re.sub(r"[\s\-()]", "", phone_number)

    if not phone_number:
        return None

    if not re.fullmatch(r"\+[1-9]\d{7,14}", phone_number):
        raise ValidationError(
            "Enter a valid phone number with country code. "
            "Example: +919876543210"
        )

    return phone_number


def normalize_email_address(email):
    """
    Normalize and validate an email address.
    """

    if not email:
        return None

    if not isinstance(email, str):
        raise ValidationError("Email address must be text.")

    email = email.strip().lower()

    if not email:
        return None

    validate_email(email)

    return email


class UserManager(BaseUserManager):
    """
    Custom manager for ManiLoad users.

    Supports:
    - Phone-only accounts
    - Email-only accounts
    - Phone and email accounts
    """

    use_in_migrations = True

    def _create_user(
        self,
        phone_number=None,
        email=None,
        password=None,
        **extra_fields
    ):
        phone_number = normalize_phone_number(phone_number)
        email = normalize_email_address(email)

        if not phone_number and not email:
            raise ValueError(
                "A phone number or email address is required."
            )

        user = self.model(
            phone_number=phone_number,
            email=email,
            **extra_fields
        )

        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()

        user.save(using=self._db)

        return user

    def create_user(
        self,
        phone_number=None,
        email=None,
        password=None,
        **extra_fields
    ):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("is_active", True)

        if extra_fields["is_staff"] is not False:
            raise ValueError(
                "Normal users cannot be staff users."
            )

        if extra_fields["is_superuser"] is not False:
            raise ValueError(
                "Normal users cannot be superusers."
            )

        return self._create_user(
            phone_number=phone_number,
            email=email,
            password=password,
            **extra_fields
        )

    def create_superuser(
        self,
        phone_number=None,
        email=None,
        password=None,
        **extra_fields
    ):
        if not password:
            raise ValueError(
                "A superuser must have a password."
            )

        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields["is_staff"] is not True:
            raise ValueError(
                "A superuser must have is_staff=True."
            )

        if extra_fields["is_superuser"] is not True:
            raise ValueError(
                "A superuser must have is_superuser=True."
            )

        if extra_fields["is_active"] is not True:
            raise ValueError(
                "A superuser must be active."
            )

        return self._create_user(
            phone_number=phone_number,
            email=email,
            password=password,
            **extra_fields
        )
