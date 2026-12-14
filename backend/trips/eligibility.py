"""Centralized driver, vehicle and assignment eligibility checks."""

from django.core.exceptions import ValidationError
from django.utils import timezone

from drivers.models import DriverDocument, DriverBusiness
from vehicles.models import Vehicle, VehicleAssignment, VehicleDocument



def validate_driver_vehicle_licence(driver, vehicle):
    """
    Require a current, verified Driving Licence.

    If the vehicle has a required licence class, the driver's
    verified licence must contain that exact class.
    If no class is configured, do not reject the vehicle for that reason.
    """
    required_class = (vehicle.required_licence_class or "").strip().upper()

    licence = (
        DriverDocument.objects
        .filter(
            driver=driver,
            document_type=DriverDocument.DocumentType.DRIVING_LICENCE,
        )
        .order_by("-uploaded_at", "-pk")
        .first()
    )

    if (
        not licence
        or licence.verification_status
        != DriverDocument.VerificationStatus.VERIFIED
    ):
        raise ValidationError(
            "The driver's latest Driving Licence is not verified."
        )

    today = timezone.localdate()

    if not licence.expiry_date or licence.expiry_date < today:
        raise ValidationError(
            "The driver's Driving Licence is expired or has no verified expiry date."
        )

    # Check licence class only when the vehicle has one configured.
    if required_class:
        verified_classes = {
            str(code).strip().upper()
            for code in (licence.licence_classes or [])
            if str(code).strip()
        }

        if required_class not in verified_classes:
            raise ValidationError(
                "Driver's verified Driving Licence is not compatible with this vehicle. "
                f"Required class: {required_class}."
            )



def validate_vehicle_documents(vehicle):
    """Check the latest required documents for this individual vehicle."""
    today = timezone.localdate()
    required_types = [VehicleDocument.DocumentType.RC]

    # Insurance is a required operating document for a trip.
    required_types.append(VehicleDocument.DocumentType.INSURANCE)

    # Permit is optional. If supplied, it is not part of the mandatory
    # RC/Insurance verification gate and has no expiry-date requirement here.

    for document_type in required_types:
        document = (
            vehicle.documents
            .filter(document_type=document_type)
            .order_by("-uploaded_at", "-pk")
            .first()
        )
        if not document:
            raise ValidationError(
                f"This vehicle is missing its latest {document_type} document."
            )
        if document.verification_status != VehicleDocument.VerificationStatus.VERIFIED:
            raise ValidationError(
                f"The vehicle's latest {document_type} document is not verified."
            )
        if document.expiry_date and document.expiry_date < today:
            raise ValidationError(
                f"The vehicle's {document_type} document has expired."
            )
        if document_type == VehicleDocument.DocumentType.INSURANCE and not document.expiry_date:
            raise ValidationError(
                "The vehicle's Insurance document must have an expiry date."
            )


def validate_vehicle_for_business(vehicle, business, driver):
    """Validate ownership, individual verification and driver compatibility."""
    if not business.is_active:
        raise ValidationError("This business is inactive.")
    if not driver.is_active or not driver.is_registration_ready:
        raise ValidationError("Driver is inactive or not fully verified.")
    if not vehicle.is_active:
        raise ValidationError("Selected vehicle is inactive.")
    if vehicle.verification_status != Vehicle.VerificationStatus.VERIFIED:
        raise ValidationError("Selected vehicle has not been independently verified.")

    is_business_owned = vehicle.business_id == business.id
    is_driver_owned = vehicle.owner_driver_id == driver.id
    if not (is_business_owned or is_driver_owned):
        raise ValidationError(
            "Selected vehicle is neither owned by this business nor by this driver."
        )

    validate_vehicle_documents(vehicle)
    validate_driver_vehicle_licence(driver, vehicle)


def get_active_vehicle_assignment(vehicle, association):
    """Return the exact active approval for this vehicle and driver-business pair."""
    assignment = (
        VehicleAssignment.objects
        .select_for_update()
        .filter(
            vehicle=vehicle,
            driver_business=association,
            status=VehicleAssignment.Status.ACTIVE,
        )
        .first()
    )
    if not assignment:
        raise ValidationError(
            "This vehicle has not been approved for this driver and business."
        )
    return assignment
