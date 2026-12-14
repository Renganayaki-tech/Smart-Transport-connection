from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Trip
from vehicles.models import Vehicle
from drivers.models import DriverProfile, DriverBusiness

from .eligibility import (
    get_active_vehicle_assignment,
    validate_vehicle_for_business,
)

from financials.models import (
    Commission,
    DriverPayment,
    FinancialAuditLog,
)


@transaction.atomic
def assign_trip(
    owner,
    trip_id,
    vehicle_id,
    driver_id,
    commissions=None,
    driver_payment_data=None,
):
    """
    Assign or reassign a vehicle and driver.

    Commission terms are saved only during initial assignment.
    Driver compensation is optional.

    When replacing a driver with an existing unpaid compensation
    arrangement, new compensation must be explicitly supplied.
    """

    from financials.services import write_financial_audit

    # 1. Lock the trip first.
    try:
        trip = (
            Trip.objects.select_for_update()
            .select_related("business")
            .get(id=trip_id, business__owner=owner)
        )
    except Trip.DoesNotExist:
        raise ValidationError(
            "Trip not found or you do not have permission to access it."
        )

    if trip.status not in [Trip.Status.DRAFT, Trip.Status.ASSIGNED]:
        raise ValidationError(
            "Only Draft or Assigned trips can be assigned."
        )

    if not trip.business.is_active:
        raise ValidationError("This business is inactive.")

    is_initial_assignment = trip.status == Trip.Status.DRAFT

    driver_is_changing = (
        not is_initial_assignment and trip.driver_id != driver_id
    )

    # 2. Lock and validate vehicle.
    try:
        vehicle = Vehicle.objects.select_for_update().get(id=vehicle_id)
    except Vehicle.DoesNotExist:
        raise ValidationError("Selected vehicle was not found.")

    # Ownership and individual vehicle/driver eligibility are checked after
    # the driver and active business association have been loaded.

    # 3. Lock and validate driver.
    try:
        driver = DriverProfile.objects.select_for_update().get(id=driver_id)
    except DriverProfile.DoesNotExist:
        raise ValidationError("Selected driver was not found.")

    if not driver.is_active:
        raise ValidationError("Selected driver is inactive.")

    if not driver.is_registration_ready:
        raise ValidationError(
            "Driver registration is not complete or verified."
        )

    # 4. Lock and validate driver-business association.
    try:
        association = (
            DriverBusiness.objects.select_for_update().get(
                business_id=trip.business_id,
                driver_id=driver.id,
            )
        )
    except DriverBusiness.DoesNotExist:
        raise ValidationError(
            "Driver does not have an association with this business."
        )

    if association.status != DriverBusiness.AssociationStatus.ACTIVE:
        raise ValidationError(
            "Driver does not have an active association with this business."
        )

    # 5. Validate the selected vehicle only, including the driver's exact
    # verified DL class and the vehicle's latest required documents.
    validate_vehicle_for_business(vehicle, trip.business, driver)
    # Active driver-business association plus vehicle ownership, verification,
    # document, licence, and scheduling checks authorize assignment.
    # No separate VehicleAssignment approval record is required for this trip.
    vehicle_assignment = None

    # 6. Check vehicle scheduling conflicts.
    vehicle_has_conflict = Trip.objects.filter(
        vehicle_id=vehicle.id,
        status__in=[Trip.Status.ASSIGNED, Trip.Status.IN_PROGRESS],
        planned_start_datetime__lt=trip.planned_end_datetime,
        planned_end_datetime__gt=trip.planned_start_datetime,
    ).exclude(id=trip.id).exists()

    if vehicle_has_conflict:
        raise ValidationError(
            "This vehicle is already assigned to another trip "
            "during the selected time."
        )

    # 6. Check driver scheduling conflicts.
    driver_has_conflict = Trip.objects.filter(
        driver_id=driver.id,
        status__in=[Trip.Status.ASSIGNED, Trip.Status.IN_PROGRESS],
        planned_start_datetime__lt=trip.planned_end_datetime,
        planned_end_datetime__gt=trip.planned_start_datetime,
    ).exclude(id=trip.id).exists()

    if driver_has_conflict:
        raise ValidationError(
            "This driver is already assigned to another trip "
            "during the selected time."
        )

    # 7. Lock existing driver payment arrangements.
    arrangements = list(
        DriverPayment.objects.select_for_update()
        .filter(
            trip=trip,
            status=DriverPayment.Status.ACTIVE,
        )
        .order_by("version")
    )

    if len(arrangements) > 1:
        raise ValidationError(
            "Multiple active driver payment arrangements exist. "
            "Please resolve this data inconsistency."
        )

    current_arrangement = arrangements[0] if arrangements else None

    # 8. Protect existing driver payment history.
    if current_arrangement and driver_is_changing:

        if current_arrangement.transactions.exists():
            raise ValidationError(
                "Driver reassignment is not allowed because payments "
                "have already been recorded for the current driver. "
                "Resolve the existing financial obligation first."
            )

        if not driver_payment_data:
            raise ValidationError(
                "Provide the new driver's agreed compensation "
                "when replacing an existing unpaid arrangement."
            )

    # Never silently change the compensation of the same driver.
    if (
        current_arrangement
        and not driver_is_changing
        and driver_payment_data is not None
    ):
        raise ValidationError(
            "An existing driver's compensation cannot be changed "
            "through reassignment. Use a separate authorized "
            "financial adjustment workflow."
        )

    # 9. Save the trip assignment.
    trip.vehicle = vehicle
    trip.driver = driver
    trip.vehicle_assignment = vehicle_assignment
    trip.status = Trip.Status.ASSIGNED

    trip.save(
        update_fields=[
            "vehicle",
            "driver",
            "vehicle_assignment",
            "status",
            "updated_at",
        ]
    )

    # 10. Preserve or replace driver compensation arrangement.
    if current_arrangement and driver_is_changing:

        # Capture the original arrangement before changing it.
        before_data = {
            "status": current_arrangement.status,
            "driver_id": str(current_arrangement.driver_id),
            "version": current_arrangement.version,
            "agreed_amount": str(current_arrangement.agreed_amount),
        }

        current_arrangement.status = DriverPayment.Status.SUPERSEDED
        current_arrangement.save(update_fields=["status"])

        # Audit the superseded arrangement.
        write_financial_audit(
            owner=owner,
            trip=trip,
            action=(
                FinancialAuditLog.Action
                .DRIVER_PAYMENT_ARRANGEMENT_SUPERSEDED
            ),
            target_type=(
                FinancialAuditLog.TargetType.DRIVER_PAYMENT_ARRANGEMENT
            ),
            target_id=current_arrangement.id,
            before_data=before_data,
            after_data={
                "status": current_arrangement.status,
                "driver_id": str(current_arrangement.driver_id),
                "version": current_arrangement.version,
                "agreed_amount": str(current_arrangement.agreed_amount),
            },
            reason=(
                "Driver reassigned before any driver payment "
                "was recorded."
            ),
        )

    should_create_driver_payment = (
        driver_payment_data is not None
        and (
            current_arrangement is None
            or driver_is_changing
        )
    )

    if should_create_driver_payment:

        if not isinstance(driver_payment_data, dict):
            raise ValidationError(
                "Driver payment data must be a dictionary."
            )

        if set(driver_payment_data.keys()) != {"agreed_amount"}:
            raise ValidationError(
                "Driver payment data must contain only agreed_amount."
            )

        try:
            agreed_amount = Decimal(
                str(driver_payment_data["agreed_amount"])
            )
        except (TypeError, ValueError, ArithmeticError):
            raise ValidationError(
                "Enter a valid agreed driver payment amount."
            )

        latest_arrangement = (
            DriverPayment.objects.filter(trip=trip)
            .order_by("-version")
            .first()
        )

        next_version = (
            latest_arrangement.version + 1
            if latest_arrangement
            else 1
        )

        arrangement = DriverPayment(
            trip=trip,
            business=trip.business,
            driver=driver,
            version=next_version,
            agreed_amount=agreed_amount,
            status=DriverPayment.Status.ACTIVE,
            created_by=owner,
        )

        arrangement.full_clean()
        arrangement.save()

        # Audit the newly created driver payment arrangement.
        write_financial_audit(
            owner=owner,
            trip=trip,
            action=(
                FinancialAuditLog.Action
                .DRIVER_PAYMENT_ARRANGEMENT_CREATED
            ),
            target_type=(
                FinancialAuditLog.TargetType.DRIVER_PAYMENT_ARRANGEMENT
            ),
            target_id=arrangement.id,
            after_data={
                "status": arrangement.status,
                "driver_id": str(arrangement.driver_id),
                "version": arrangement.version,
                "agreed_amount": str(arrangement.agreed_amount),
            },
            reason="Driver compensation arrangement created.",
        )

    # 11. Create commission snapshots only during initial assignment.
    if is_initial_assignment:

        if Commission.objects.filter(trip=trip).exists():
            raise ValidationError(
                "Commission records already exist for this Draft trip."
            )

        for commission_data in commissions or []:

            calculation_base = trip.agreed_rent

            if calculation_base <= Decimal("0"):
                raise ValidationError(
                    "A positive agreed rent is required to create a commission."
                )

            method = commission_data["calculation_method"]

            if method == Commission.CalculationMethod.PERCENTAGE:
                percentage = commission_data["percentage_rate"]

                calculated_amount = (
                    calculation_base * percentage / Decimal("100")
                ).quantize(
                    Decimal("0.01"),
                    rounding=ROUND_HALF_UP,
                )

                fixed_amount = None

            elif method == Commission.CalculationMethod.FIXED:
                fixed_amount = commission_data["fixed_amount"]

                if fixed_amount > calculation_base:
                    raise ValidationError(
                        "Fixed commission cannot exceed the agreed rent."
                    )

                calculated_amount = fixed_amount
                percentage = None

            else:
                raise ValidationError(
                    "Invalid commission calculation method."
                )

            commission = Commission(
                trip=trip,
                business=trip.business,
                commission_type=commission_data["commission_type"],
                calculation_method=method,
                percentage_rate=percentage,
                fixed_amount=fixed_amount,
                calculation_base=calculation_base,
                calculated_amount=calculated_amount,
                payer_type=commission_data["payer_type"],
                payer_driver_id=commission_data.get("payer_driver"),
                payer_name=commission_data.get("payer_name", ""),
                recipient_type=commission_data["recipient_type"],
                recipient_name=commission_data.get("recipient_name", ""),
                recipient_contact=commission_data.get(
                    "recipient_contact",
                    "",
                ),
                created_by=owner,
            )

            commission.full_clean()
            commission.save()

            # Audit this commission snapshot.
            # This must remain inside the commission loop.
            write_financial_audit(
                owner=owner,
                trip=trip,
                action=FinancialAuditLog.Action.COMMISSION_CREATED,
                target_type=FinancialAuditLog.TargetType.COMMISSION,
                target_id=commission.id,
                after_data={
                    "commission_type": commission.commission_type,
                    "calculation_method": commission.calculation_method,
                    "calculation_base": str(commission.calculation_base),
                    "calculated_amount": str(commission.calculated_amount),
                    "percentage_rate": (
                        str(commission.percentage_rate)
                        if commission.percentage_rate is not None
                        else None
                    ),
                    "fixed_amount": (
                        str(commission.fixed_amount)
                        if commission.fixed_amount is not None
                        else None
                    ),
                    "payer_type": commission.payer_type,
                    "payer_driver_id": (
                        str(commission.payer_driver_id)
                        if commission.payer_driver_id
                        else None
                    ),
                    "payer_name": commission.payer_name,
                    "recipient_type": commission.recipient_type,
                    "recipient_name": commission.recipient_name,
                    "status": commission.status,
                },
                reason=(
                    "Commission snapshot created during "
                    "initial trip assignment."
                ),
            )

    # On reassignment, existing commission snapshots remain unchanged.
    return trip



@transaction.atomic
def transition_trip_status(owner, trip_id, new_status):
    """
    Change a trip's status only when the requested transition
    is allowed.

    Cancellation is permitted only before the trip starts.
    Completed and Cancelled trips are final.
    """

    # 1. Lock the trip first.
    try:
        trip = (
            Trip.objects.select_for_update()
            .select_related("business")
            .get(
                id=trip_id,
                business__owner=owner,
            )
        )
    except Trip.DoesNotExist:
        raise ValidationError(
            "Trip not found or you do not have permission to access it."
        )

    allowed_transitions = {
        Trip.Status.DRAFT: [
            Trip.Status.CANCELLED,
        ],
        Trip.Status.ASSIGNED: [
            Trip.Status.IN_PROGRESS,
            Trip.Status.CANCELLED,
        ],
        Trip.Status.IN_PROGRESS: [
            Trip.Status.COMPLETED,
        ],
        Trip.Status.COMPLETED: [],
        Trip.Status.CANCELLED: [],
    }

    permitted_statuses = allowed_transitions[trip.status]

    if new_status not in permitted_statuses:

        if trip.status in [
            Trip.Status.COMPLETED,
            Trip.Status.CANCELLED,
        ]:
            raise ValidationError(
                "Completed and Cancelled trips cannot be changed."
            )

        if (
            trip.status == Trip.Status.IN_PROGRESS
            and new_status == Trip.Status.CANCELLED
        ):
            raise ValidationError(
                "A trip cannot be cancelled after the vehicle has started."
            )

        raise ValidationError(
            f"Transition from {trip.get_status_display()} "
            f"to {dict(Trip.Status.choices).get(new_status, new_status)} "
            f"is not allowed."
        )

    # 2. Revalidate and lock resources before starting the trip.
    if new_status == Trip.Status.IN_PROGRESS:

        if not trip.vehicle_id or not trip.driver_id:
            raise ValidationError(
                "A vehicle and driver must be assigned before starting."
            )

        if not trip.business.is_active:
            raise ValidationError(
                "This business is inactive."
            )

        # Lock the vehicle.
        try:
            vehicle = (
                Vehicle.objects.select_for_update()
                .get(id=trip.vehicle_id)
            )
        except Vehicle.DoesNotExist:
            raise ValidationError(
                "Assigned vehicle was not found."
            )

        if not vehicle.is_active:
            raise ValidationError("The assigned vehicle is inactive.")

        # Lock the driver.
        try:
            driver = (
                DriverProfile.objects.select_for_update()
                .get(id=trip.driver_id)
            )
        except DriverProfile.DoesNotExist:
            raise ValidationError(
                "Assigned driver was not found."
            )

        if not driver.is_active:
            raise ValidationError(
                "The assigned driver is inactive."
            )

        if not driver.is_registration_ready:
            raise ValidationError(
                "Driver registration is not complete or verified."
            )

        # Lock and validate the driver-business association.
        try:
            association = (
                DriverBusiness.objects.select_for_update()
                .get(
                    business_id=trip.business_id,
                    driver_id=driver.id,
                )
            )
        except DriverBusiness.DoesNotExist:
            raise ValidationError(
                "Driver does not have an association with this business."
            )

        if association.status != DriverBusiness.AssociationStatus.ACTIVE:
            raise ValidationError(
                "Driver does not have an active association with this business."
            )

        validate_vehicle_for_business(vehicle, trip.business, driver)

    # 3. Save the status transition.
    trip.status = new_status

    update_fields = [
        "status",
        "updated_at",
    ]   

    # Record completion time only when completing the trip.
    if new_status == Trip.Status.COMPLETED:
        trip.completed_at = timezone.now()
        update_fields.append("completed_at")

    # Record the actual cancellation time only when cancelling.
    if new_status == Trip.Status.CANCELLED:
        trip.cancelled_at = timezone.now()
        update_fields.append("cancelled_at")

    trip.save(update_fields=update_fields)

    # 4. Update commission lifecycle and audit history
    #    in the same database transaction.
    if new_status in [
        Trip.Status.COMPLETED,
        Trip.Status.CANCELLED,
    ]:

        # Local import avoids loading financial services
        # when this module is first imported.
        from financials.services import write_financial_audit

        commissions = Commission.objects.select_for_update().filter(
            trip=trip,
            status=Commission.Status.PENDING,
        ).order_by("id")

        commission_time = timezone.now()

        for commission in commissions:

            # Capture the original commission details.
            before_data = {
                "status": commission.status,
                "calculated_amount": str(commission.calculated_amount),
                "commission_type": commission.commission_type,
            }

            # Update the commission lifecycle.
            if new_status == Trip.Status.COMPLETED:
                commission.status = Commission.Status.EARNED
                commission.earned_at = commission_time

                audit_action = (
                    FinancialAuditLog.Action.COMMISSION_EARNED
                )
                reason = "Trip completed successfully."

            else:
                commission.status = Commission.Status.CANCELLED
                commission.earned_at = None

                audit_action = (
                    FinancialAuditLog.Action.COMMISSION_CANCELLED
                )
                reason = "Trip cancelled before completion."

            # Validate commission before saving.
            commission.full_clean()

            commission.save(
                update_fields=[
                    "status",
                    "earned_at",
                ]
            )

            # Create an audit record for this commission.
            write_financial_audit(
                owner=owner,
                trip=trip,
                action=audit_action,
                target_type=FinancialAuditLog.TargetType.COMMISSION,
                target_id=commission.id,
                before_data=before_data,
                after_data={
                    "status": commission.status,
                    "calculated_amount": str(
                        commission.calculated_amount
                    ),
                    "commission_type": commission.commission_type,
                    "earned_at": (
                        commission.earned_at.isoformat()
                        if commission.earned_at
                        else None
                    ),
                },
                reason=reason,
            )

    return trip
