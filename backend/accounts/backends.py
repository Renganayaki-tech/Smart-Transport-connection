from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import ValidationError

from .managers import (
    normalize_email_address,
    normalize_phone_number,
)


class PhoneOrEmailBackend(ModelBackend):
    """
    Authenticate ManiLoad users using phone number or email.
    """

    def authenticate(
        self,
        request,
        username=None,
        password=None,
        **kwargs
    ):
        identifier = (
            username
            or kwargs.get("phone_number")
            or kwargs.get("email")
        )

        if not identifier or not password:
            return None

        if not isinstance(identifier, str):
            return None

        identifier = identifier.strip()

        if not identifier:
            return None

        User = get_user_model()

        try:
            if "@" in identifier:
                email = normalize_email_address(identifier)

                user = User.objects.get(email=email)

            else:
                phone_number = normalize_phone_number(
                    identifier
                )

                if not phone_number:
                    return None

                user = User.objects.get(
                    phone_number=phone_number
                )

        except (
            User.DoesNotExist,
            ValueError,
            ValidationError,
        ):
            return None

        if (
            user.check_password(password)
            and self.user_can_authenticate(user)
        ):
            return user

        return None
