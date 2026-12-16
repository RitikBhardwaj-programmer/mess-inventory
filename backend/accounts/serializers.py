from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from accounts.models import User
from accounts.services import LAST_ADMIN, is_last_active_admin
from catalog.models import Mess


class UserSerializer(serializers.ModelSerializer):
    """What the API shows about a user. Never add `password` or `session_version`."""

    mess_name = serializers.CharField(source="mess.name", allow_null=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "role",
            "mess",
            "mess_name",
            "is_active",
            "must_change_password",
            "date_joined",
        ]
        read_only_fields = fields


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(trim_whitespace=False, max_length=128)

    def validate_email(self, value):
        # The login limit counts per email with Python's lower(), but the account is found with
        # PostgreSQL's UPPER(), which reads some other letters as ASCII ones (U+017F as S). No
        # account has such an address, so it gets the same answer as any malformed one.
        if not value.isascii():
            raise serializers.ValidationError(self.fields["email"].error_messages["invalid"])
        return value


class ChangePasswordSerializer(serializers.Serializer):
    """Context `user` is the logged-in user."""

    current_password = serializers.CharField(trim_whitespace=False, max_length=128)
    new_password = serializers.CharField(trim_whitespace=False, max_length=128)

    def validate_new_password(self, value):
        try:
            password_validation.validate_password(value, self.context["user"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        return value

    def validate(self, attrs):
        if attrs["new_password"] == attrs["current_password"]:
            raise serializers.ValidationError(
                {"new_password": ["The new password must differ from the current one."]}
            )
        return attrs


class _RoleAndMessSerializer(serializers.ModelSerializer):
    """`role` and `mess` are declared, so DRF adds no uniqueness checks of its own for the
    "one active manager" constraints: accounts/services.py reports those from the database."""

    role = serializers.ChoiceField(choices=User.Role.choices)
    mess = serializers.PrimaryKeyRelatedField(
        queryset=Mess.objects.filter(is_active=True), allow_null=True, required=False
    )

    def validate(self, attrs):
        role = attrs.get("role", getattr(self.instance, "role", None))
        mess = attrs.get("mess", getattr(self.instance, "mess", None))
        if role == User.Role.MESS_MANAGER and mess is None:
            raise serializers.ValidationError({"mess": ["A Mess Manager needs a mess."]})
        if role != User.Role.MESS_MANAGER and mess is not None:
            raise serializers.ValidationError({"mess": ["Only a Mess Manager has a mess."]})
        return attrs


class AdminCreateUserSerializer(_RoleAndMessSerializer):
    class Meta:
        model = User
        fields = ["email", "first_name", "last_name", "role", "mess"]
        # The stock history shows who did what by name.
        extra_kwargs = {"first_name": {"required": True, "allow_blank": False}}


class AdminEditUserSerializer(_RoleAndMessSerializer):
    """Only these fields can change here. The email identifies the account for good; status
    and password have their own endpoints. Anything else in the request is ignored.

    The instance must come from `services.lock_user`."""

    class Meta:
        model = User
        fields = ["first_name", "last_name", "role", "mess"]
        extra_kwargs = {"first_name": {"allow_blank": False}}

    def validate_role(self, value):
        if value != User.Role.ADMIN and is_last_active_admin(self.instance):
            raise serializers.ValidationError(LAST_ADMIN)
        return value

    def update(self, instance, validated_data):
        if validated_data.get("role", instance.role) != User.Role.ADMIN:
            # Left over from `createsuperuser`; no code reads them, but a former Admin must
            # not keep them.
            instance.is_staff = instance.is_superuser = False
        return super().update(instance, validated_data)
