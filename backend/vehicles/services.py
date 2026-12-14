from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from drivers.models import DriverBusiness, DriverProfile
from trips.eligibility import validate_vehicle_for_business

from .models import Vehicle, VehicleAssignment


@transaction.atomic
def create_vehicle_assignment(owner, vehicle_id, driver_business_id):
    """Business Owner approves one verified vehicle for an active driver."""
    try:
        association = (
            DriverBusiness.objects.select_for_update()
            .select_related("business", "driver")
            .get(
                id=driver_business_id,
                business__owner=owner,
            )
        )
    except DriverBusiness.DoesNotExist:
        raise ValidationError(
            "Driver-business association was not found for this business owner."
        )

    if association.status != DriverBusiness.AssociationStatus.ACTIVE:
        raise ValidationError(
            "Approve the driver-business association before assigning a vehicle."
        )

    try:
        vehicle = Vehicle.objects.select_for_update().get(id=vehicle_id)
        driver = DriverProfile.objects.select_for_update().get(
            id=association.driver_id
        )
    except Vehicle.DoesNotExist:
        raise ValidationError("Selected vehicle was not found.")
    except DriverProfile.DoesNotExist:
        raise ValidationError("Selected driver was not found.")

    validate_vehicle_for_business(vehicle, association.business, driver)

    if VehicleAssignment.objects.filter(
        driver_business=association,
        status=VehicleAssignment.Status.ACTIVE,
    ).exists():
        raise ValidationError(
            "This driver already has an active vehicle for this business. "
            "End the current assignment before assigning another vehicle."
        )

    assignment = VehicleAssignment(
        vehicle=vehicle,
        driver_business=association,
        status=VehicleAssignment.Status.ACTIVE,
        requested_by=owner,
        approved_by=owner,
        approved_at=timezone.now(),
    )

    try:
        assignment.full_clean()
        assignment.save()
    except IntegrityError:
        raise ValidationError(
            "An active vehicle assignment already exists for this driver and business."
        )

    return assignment


@transaction.atomic
def end_vehicle_assignment(owner, assignment_id, reason):
    """End an active assignment owned by the requesting Business Owner."""
    try:
        assignment = (
            VehicleAssignment.objects.select_for_update()
            .select_related("driver_business__business", "vehicle")
            .get(
                id=assignment_id,
                driver_business__business__owner=owner,
            )
        )
    except VehicleAssignment.DoesNotExist:
        raise ValidationError("Vehicle assignment was not found.")

    if assignment.status != VehicleAssignment.Status.ACTIVE:
        raise ValidationError("Only an active vehicle assignment can be ended.")

    from trips.models import Trip

    has_active_trip = Trip.objects.filter(
        vehicle_assignment=assignment,
        status__in=[Trip.Status.ASSIGNED, Trip.Status.IN_PROGRESS],
    ).exists()
    if has_active_trip:
        raise ValidationError(
            "This vehicle assignment cannot be ended while it has an assigned or in-progress trip."
        )

    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise ValidationError("Provide a reason for ending this assignment.")

    assignment.status = VehicleAssignment.Status.ENDED
    assignment.ended_at = timezone.now()
    assignment.status_reason = cleaned_reason
    assignment.full_clean()
    assignment.save(
        update_fields=["status", "ended_at", "status_reason", "updated_at"]
    )
    return assignment


def synchronize_vehicle_document_status(vehicle, reset_on_upload=False, reviewed_document=None):
    """Synchronize every vehicle's status with its latest mandatory documents.

    RC and Insurance are mandatory for both ownership types. Permit is optional.
    """
    from django.utils import timezone
    from .models import Vehicle, VehicleDocument

    required_types = [VehicleDocument.DocumentType.RC, VehicleDocument.DocumentType.INSURANCE]
    latest_by_type = {}
    for document_type in required_types:
        latest_by_type[document_type] = (
            VehicleDocument.objects.filter(vehicle=vehicle, document_type=document_type)
            .order_by("-uploaded_at", "-pk").first()
        )

    rejected = next((doc for doc in latest_by_type.values() if doc and doc.verification_status == VehicleDocument.VerificationStatus.REJECTED), None)
    if rejected:
        vehicle.verification_status = Vehicle.VerificationStatus.REJECTED
        # Use reviewer metadata from the document review when available. A document
        # rejection can exist without reviewer metadata in older records, so the
        # derived business-vehicle status must not crash the vehicle-list API.
        reviewer = (
            reviewed_document.verified_by if reviewed_document and reviewed_document.verified_by_id
            else rejected.verified_by if rejected.verified_by_id
            else None
        )
        review_time = (
            reviewed_document.verified_at if reviewed_document and reviewed_document.verified_at
            else rejected.verified_at if rejected.verified_at
            else timezone.now()
        )
        vehicle.reviewed_at = review_time
        vehicle.reviewed_by = reviewer
        vehicle.verification_reason = rejected.rejection_reason or f"Latest {rejected.get_document_type_display()} document was rejected."
        vehicle.save(update_fields=["verification_status", "reviewed_at", "reviewed_by", "verification_reason", "updated_at"])
        return vehicle

    today = timezone.localdate()
    documents_incomplete = any(
        doc is None
        or doc.verification_status != VehicleDocument.VerificationStatus.VERIFIED
        or (doc.expiry_date is not None and doc.expiry_date < today)
        or (doc.document_type == VehicleDocument.DocumentType.INSURANCE and not doc.expiry_date)
        for doc in latest_by_type.values()
    )

    if reset_on_upload or documents_incomplete:
        vehicle.verification_status = Vehicle.VerificationStatus.PENDING
        vehicle.reviewed_at = None
        vehicle.reviewed_by = None
        vehicle.verification_reason = ""
        vehicle.save(update_fields=["verification_status", "reviewed_at", "reviewed_by", "verification_reason", "updated_at"])
        return vehicle

    # Ownership changes who may use the vehicle, not how its mandatory
    # registration documents are verified. Both ownership types follow the
    # same document-derived status rule.
    vehicle.verification_status = Vehicle.VerificationStatus.VERIFIED
    vehicle.reviewed_at = (
        reviewed_document.verified_at if reviewed_document and reviewed_document.verified_at
        else latest_by_type[VehicleDocument.DocumentType.INSURANCE].verified_at
        or latest_by_type[VehicleDocument.DocumentType.RC].verified_at
        or timezone.now()
    )
    vehicle.reviewed_by = (
        reviewed_document.verified_by if reviewed_document and reviewed_document.verified_by_id
        else latest_by_type[VehicleDocument.DocumentType.INSURANCE].verified_by
        if latest_by_type[VehicleDocument.DocumentType.INSURANCE].verified_by_id
        else latest_by_type[VehicleDocument.DocumentType.RC].verified_by
    )
    vehicle.verification_reason = ""
    vehicle.save(update_fields=["verification_status", "reviewed_at", "reviewed_by", "verification_reason", "updated_at"])
    return vehicle
