from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .managers import (
    normalize_email_address,
    normalize_phone_number,
)
from .models import User


class ManiLoadUserCreationForm(forms.ModelForm):
    """
    Custom admin form for creating ManiLoad users.
    """

    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput,
        strip=False,
    )

    password2 = forms.CharField(
        label="Confirm password",
        widget=forms.PasswordInput,
        strip=False,
    )

    class Meta:
        model = User
        fields = (
            "phone_number",
            "email",
            "first_name",
            "last_name",
        )

    def clean_phone_number(self):
        return normalize_phone_number(
            self.cleaned_data.get("phone_number")
        )

    def clean_email(self):
        return normalize_email_address(
            self.cleaned_data.get("email")
        )

    def clean(self):
        cleaned_data = super().clean()

        phone_number = cleaned_data.get("phone_number")
        email = cleaned_data.get("email")

        if not phone_number and not email:
            raise forms.ValidationError(
                "Enter a phone number or email address."
            )

        password1 = cleaned_data.get("password1")
        password2 = cleaned_data.get("password2")

        if password1 and password2:
            if password1 != password2:
                self.add_error(
                    "password2",
                    "The passwords do not match.",
                )
            else:
                try:
                    validate_password(
                        password1,
                        user=User(
                            phone_number=phone_number,
                            email=email,
                            first_name=cleaned_data.get(
                                "first_name", ""
                            ),
                            last_name=cleaned_data.get(
                                "last_name", ""
                            ),
                        ),
                    )
                except ValidationError as error:
                    self.add_error("password1", error)

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)

        user.set_password(
            self.cleaned_data["password1"]
        )

        if commit:
            user.save()
            self.save_m2m()

        return user


class ManiLoadUserChangeForm(forms.ModelForm):
    """
    Custom admin form for editing ManiLoad users.
    """

    class Meta:
        model = User
        fields = (
            "phone_number",
            "email",
            "first_name",
            "last_name",
            "is_active",
            "is_staff",
            "is_superuser",
            "groups",
            "user_permissions",
        )

    def clean_phone_number(self):
        return normalize_phone_number(
            self.cleaned_data.get("phone_number")
        )

    def clean_email(self):
        return normalize_email_address(
            self.cleaned_data.get("email")
        )

    def clean(self):
        cleaned_data = super().clean()

        phone_number = cleaned_data.get("phone_number")
        email = cleaned_data.get("email")

        if not phone_number and not email:
            raise forms.ValidationError(
                "Enter a phone number or email address."
            )

        return cleaned_data
