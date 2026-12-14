from decimal import Decimal
from django.db.models import Sum
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from businesses.models import Business
from trips.models import Trip
from drivers.models import DriverProfile, DriverBusiness

from .models import (
    Expense,
    ExpenseAuditLog,
    ExpenseReimbursement,
)


@transaction.atomic
def create_owner_expense(
    *,
    owner,
    business_id,
    category,
    amount,
    expense_date,
    description,
    payment_method,
    paid_by,
    trip_id=None,
    receipt=None,
):
    """
    Create an expense recorded by a business owner.

    Owner-created expenses are approved immediately.
    """

    # 1. Find an active business belonging to this owner.
    business = (
        Business.objects
        .select_for_update()
        .filter(
            id=business_id,
            owner=owner,
            is_active=True,
        )
        .first()
    )

    if business is None:
        raise ValidationError(
            "Business not found or you do not have permission."
        )

    # 2. If a trip is supplied, verify that it belongs
    #    to the selected business.
    trip = None

    if trip_id is not None:
        trip = (
            Trip.objects
            .select_for_update()
            .filter(
                id=trip_id,
                business=business,
            )
            .first()
        )

        if trip is None:
            raise ValidationError(
                "The selected trip does not belong to this business."
            )

    # 3. Record the approval details.
    approval_time = timezone.now()

    # 4. Create the expense as already approved.
    expense = Expense.objects.create(
        business=business,
        trip=trip,
        category=category,
        amount=amount,
        expense_date=expense_date,
        description=description,
        payment_method=payment_method,
        paid_by=paid_by,
        submitted_by=owner,
        status=Expense.Status.APPROVED,
        reviewed_by=owner,
        reviewed_at=approval_time,
        receipt=receipt,
    )

    # 5. Record the event in the audit history.
    ExpenseAuditLog.objects.create(
        expense=expense,
        action=ExpenseAuditLog.Action.APPROVED,
        performed_by=owner,
        previous_status=None,
        new_status=Expense.Status.APPROVED,
        reason="Expense created and approved by business owner.",
    )

    # 6. Return the newly created expense.
    return expense


@transaction.atomic
def submit_driver_expense(
    *,
    driver_user,
    trip_id,
    category,
    amount,
    expense_date,
    description,
    payment_method,
    receipt=None,
):
    """
    Submit a trip expense on behalf of the authenticated driver.

    Driver-submitted expenses remain PENDING until the business
    owner reviews and approves or rejects them.

    The driver identity is obtained from driver_user.
    No driver ID is accepted from the frontend.
    """

    # 1. Make sure the caller is authenticated.
    if not driver_user or not driver_user.is_authenticated:
        raise ValidationError(
            "Authentication is required to submit an expense."
        )

    # 2. Lock and retrieve the trip.
    try:
        trip = (
            Trip.objects
            .select_for_update()
            .select_related("business")
            .get(id=trip_id)
        )
    except Trip.DoesNotExist:
        raise ValidationError(
            "Trip not found."
        )

    # 3. Find and lock the driver profile belonging to this user.
    try:
        driver = (
            DriverProfile.objects
            .select_for_update()
            .get(user=driver_user)
        )
    except DriverProfile.DoesNotExist:
        raise ValidationError(
            "Your account does not have a driver profile."
        )

    # 4. Check whether the driver is active.
    if not driver.is_active:
        raise ValidationError(
            "Inactive drivers cannot submit expenses."
        )

    # 5. Check document verification and registration readiness.
    if not driver.is_registration_ready:
        raise ValidationError(
            "Your driving licence and identity document "
            "must be verified before submitting expenses."
        )

    # 6. Make sure this driver is assigned to the selected trip.
    if trip.driver_id != driver.id:
        raise ValidationError(
            "You can submit expenses only for trips assigned to you."
        )

    # 7. Lock and verify the driver's active business association.
    association = (
        DriverBusiness.objects
        .select_for_update()
        .filter(
            business_id=trip.business_id,
            driver_id=driver.id,
            status=DriverBusiness.AssociationStatus.ACTIVE,
        )
        .first()
    )

    if association is None:
        raise ValidationError(
            "You must have an active association with this business "
            "to submit trip expenses."
        )

    # 8. Apply cancellation-date rules.
    if trip.status == Trip.Status.CANCELLED:

        # Historical cancelled trips have no reliable
        # cancellation date. Owner recording is required.
        if trip.cancelled_at is None:
            raise ValidationError(
                "This is a historical cancelled trip without a "
                "cancellation timestamp. Please ask the business "
                "owner to record this expense manually."
            )

        # Convert cancellation time into the project's local
        # calendar date (Asia/Kolkata).
        cancellation_date = timezone.localtime(
            trip.cancelled_at
        ).date()

        # Expenses after the cancellation date are not accepted.
        if expense_date > cancellation_date:
            raise ValidationError(
                "The expense date cannot be after the trip's "
                "cancellation date."
            )

    # 9. Create the expense as PENDING.
    expense = Expense.objects.create(
        business=trip.business,
        trip=trip,
        category=category,
        amount=amount,
        expense_date=expense_date,
        description=description,
        payment_method=payment_method,
        paid_by=Expense.PaidBy.DRIVER,
        submitted_by=driver_user,
        status=Expense.Status.PENDING,
        receipt=receipt,
    )

    # 10. Record the submission in the audit history.
    ExpenseAuditLog.objects.create(
        expense=expense,
        action=ExpenseAuditLog.Action.SUBMITTED,
        performed_by=driver_user,
        previous_status=None,
        new_status=Expense.Status.PENDING,
        reason="Expense submitted by assigned driver.",
    )

    # 11. Return the submitted expense.
    return expense

def _get_pending_expense_for_owner(*, owner, expense_id):
    """
    Retrieve a pending expense belonging to an active business
    owned by the authenticated user.

    Lock order:
    1. Business
    2. Expense
    """

    # 1. Verify authentication.
    if not owner or not owner.is_authenticated:
        raise ValidationError(
            "Authentication is required to review expenses."
        )

    # 2. Find the expense's business ID.
    # This initial lookup does not modify any data.
    business_id = (
        Expense.objects
        .filter(id=expense_id)
        .values_list("business_id", flat=True)
        .first()
    )

    if business_id is None:
        raise ValidationError(
            "Expense not found or you do not have permission."
        )

    # 3. Lock an active business belonging to this owner.
    business = (
        Business.objects
        .select_for_update()
        .filter(
            id=business_id,
            owner=owner,
            is_active=True,
        )
        .first()
    )

    if business is None:
        raise ValidationError(
            "Expense not found or you do not have permission."
        )

    # 4. Lock the expense after locking its business.
    expense = (
        Expense.objects
        .select_for_update()
        .filter(
            id=expense_id,
            business=business,
        )
        .first()
    )

    if expense is None:
        raise ValidationError(
            "Expense not found or you do not have permission."
        )

    # 5. Only pending expenses can be reviewed.
    if expense.status != Expense.Status.PENDING:
        raise ValidationError(
            "Only pending expenses can be reviewed."
        )

    return expense


@transaction.atomic
def approve_driver_expense(*, owner, expense_id):
    """
    Approve a pending driver-submitted expense.

    Only the owner of the active business can approve it.
    """

    # 1. Retrieve and lock the eligible expense.
    expense = _get_pending_expense_for_owner(
        owner=owner,
        expense_id=expense_id,
    )

    if expense.claim_id:
        raise ValidationError("This item belongs to a trip claim. Review the entire claim instead.")

    # 2. Record the review details.
    expense.status = Expense.Status.APPROVED
    expense.reviewed_by = owner
    expense.reviewed_at = timezone.now()
    expense.rejection_reason = ""

    # 3. Save the approved expense.
    expense.save()

    # 4. Record the approval in the audit history.
    ExpenseAuditLog.objects.create(
        expense=expense,
        action=ExpenseAuditLog.Action.APPROVED,
        performed_by=owner,
        previous_status=Expense.Status.PENDING,
        new_status=Expense.Status.APPROVED,
        reason="Driver expense approved by business owner.",
    )

    return expense


@transaction.atomic
def reject_driver_expense(*, owner, expense_id, reason):
    """
    Reject a pending driver-submitted expense.

    A nonblank rejection reason is mandatory.
    """

    # 1. Validate the rejection reason.
    if not isinstance(reason, str) or not reason.strip():
        raise ValidationError(
            "A rejection reason is required."
        )

    # 2. Retrieve and lock the eligible expense.
    expense = _get_pending_expense_for_owner(
        owner=owner,
        expense_id=expense_id,
    )

    if expense.claim_id:
        raise ValidationError("This item belongs to a trip claim. Review the entire claim instead.")

    # 3. Record the review details.
    expense.status = Expense.Status.REJECTED
    expense.reviewed_by = owner
    expense.reviewed_at = timezone.now()
    expense.rejection_reason = reason.strip()

    # 4. Save the rejected expense.
    expense.save()

    # 5. Record the rejection in the audit history.
    ExpenseAuditLog.objects.create(
        expense=expense,
        action=ExpenseAuditLog.Action.REJECTED,
        performed_by=owner,
        previous_status=Expense.Status.PENDING,
        new_status=Expense.Status.REJECTED,
        reason=reason.strip(),
    )

    return expense
@transaction.atomic
def cancel_owner_expense(*, owner, expense_id, reason):
    """
    Allow a business owner to cancel a pending or approved expense.
    Expenses with reimbursement records cannot be cancelled.
    """

    # 1. Validate authentication.
    if not owner or not owner.is_authenticated:
        raise ValidationError(
            "Authentication is required to cancel an expense."
        )

    # 2. Validate cancellation reason.
    if not isinstance(reason, str) or not reason.strip():
        raise ValidationError(
            "A cancellation reason is required."
        )

    # 3. Find the business ID.
    business_id = (
        Expense.objects
        .filter(id=expense_id)
        .values_list("business_id", flat=True)
        .first()
    )

    if business_id is None:
        raise ValidationError(
            "Expense not found or you do not have permission."
        )

    # 4. Lock the business and verify ownership.
    business = (
        Business.objects
        .select_for_update()
        .filter(
            id=business_id,
            owner=owner,
        )
        .first()
    )

    if business is None:
        raise ValidationError(
            "Expense not found or you do not have permission."
        )

    # 5. Lock the expense.
    expense = (
        Expense.objects
        .select_for_update()
        .filter(
            id=expense_id,
            business=business,
        )
        .first()
    )

    if expense is None:
        raise ValidationError(
            "Expense not found or you do not have permission."
        )

    # 6. Only pending and approved expenses can be cancelled.
    if expense.status not in (
        Expense.Status.PENDING,
        Expense.Status.APPROVED,
    ):
        raise ValidationError(
            "Only pending or approved expenses can be cancelled."
        )

    # 7. Prevent cancellation if reimbursement exists.
    has_reimbursement = ExpenseReimbursement.objects.filter(
        expense=expense,
    ).exists()

    if has_reimbursement:
        raise ValidationError(
            "This expense cannot be cancelled because reimbursement "
            "has already been recorded."
        )

    # 8. Update cancellation information.
    previous_status = expense.status

    expense.status = Expense.Status.CANCELLED
    expense.cancelled_by = owner
    expense.cancelled_at = timezone.now()
    expense.cancellation_reason = reason.strip()

    expense.save()

    # 9. Create an audit record.
    ExpenseAuditLog.objects.create(
        expense=expense,
        action=ExpenseAuditLog.Action.CANCELLED,
        performed_by=owner,
        previous_status=previous_status,
        new_status=Expense.Status.CANCELLED,
        reason=reason.strip(),
    )

    return expense

@transaction.atomic
def record_expense_reimbursement(
    *,
    owner,
    expense_id,
    amount,
    payment_date,
    payment_method,
    reference_note="",
):
    """
    Record a full or partial reimbursement for a driver-paid expense.
    Only the business owner can record reimbursement.
    """

    # 1. Validate authentication.
    if not owner or not owner.is_authenticated:
        raise ValidationError(
            "Authentication is required to record reimbursement."
        )

    # 2. Find the business ID.
    business_id = (
        Expense.objects
        .filter(id=expense_id)
        .values_list("business_id", flat=True)
        .first()
    )

    if business_id is None:
        raise ValidationError("Expense not found.")

    # 3. Lock the business and verify ownership.
    business = (
        Business.objects
        .select_for_update()
        .filter(
            id=business_id,
            owner=owner,
        )
        .first()
    )

    if business is None:
        raise ValidationError("Expense not found.")

    # 4. Lock the expense.
    expense = (
        Expense.objects
        .select_for_update()
        .filter(
            id=expense_id,
            business=business,
        )
        .first()
    )

    if expense is None:
        raise ValidationError("Expense not found.")

    # 5. Check eligibility.
    if expense.status != Expense.Status.APPROVED:
        raise ValidationError(
            "Only approved expenses can be reimbursed."
        )

    if expense.paid_by != Expense.PaidBy.DRIVER:
        raise ValidationError(
            "Only driver-paid expenses are eligible for reimbursement."
        )

    # 6. Validate the amount.
    try:
        reimbursement_amount = Decimal(str(amount))
    except (TypeError, ValueError, ArithmeticError):
        raise ValidationError("Enter a valid reimbursement amount.")

    if not reimbursement_amount.is_finite() or reimbursement_amount <= 0:
        raise ValidationError(
            "Reimbursement amount must be greater than zero."
        )

    # 7. Calculate the amount already reimbursed.
    already_reimbursed = (
        ExpenseReimbursement.objects
        .filter(expense=expense)
        .aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    remaining_amount = expense.amount - already_reimbursed

    if reimbursement_amount > remaining_amount:
        raise ValidationError(
            f"Reimbursement exceeds the remaining amount of "
            f"₹{remaining_amount}."
        )

    # 8. Create the immutable reimbursement record.
    reimbursement = ExpenseReimbursement.objects.create(
        expense=expense,
        amount=reimbursement_amount,
        payment_date=payment_date,
        payment_method=payment_method,
        paid_by=owner,
        reference_note=reference_note.strip(),
    )

    # 9. Record the action in the expense audit history.
    ExpenseAuditLog.objects.create(
        expense=expense,
        action=ExpenseAuditLog.Action.REIMBURSEMENT_RECORDED,
        performed_by=owner,
        previous_status=expense.status,
        new_status=expense.status,
        reason=(
            f"Reimbursement of ₹{reimbursement_amount} recorded. "
            f"Payment date: {payment_date}."
        ),
    )

    return reimbursement

def get_expense_for_receipt_download(user, expense_id):

    # 1. Find the expense.
    expense = (
        Expense.objects
        .select_related(
            "business",
            "submitted_by",
        )
        .filter(id=expense_id)
        .first()
    )

    # 2. Hide unavailable expenses.
    if not expense or not expense.receipt:
        raise ValidationError(
            "Receipt not found."
        )

    # 3. Allow the owner of the business.
    if expense.business.owner_id == user.id:
        return expense

    # 4. Check whether the requester is the original submitter.
    if expense.submitted_by_id == user.id:

        # 5. The submitting driver's profile must be active.
        try:
            driver_profile = user.driver_profile

        except DriverProfile.DoesNotExist:
            raise ValidationError(
                "Receipt not found."
            )

        if driver_profile.is_active:
            return expense

    # 6. Deny all other users.
    raise ValidationError(
        "Receipt not found."
    )
    
def get_total_approved_trip_expenses(*, trip):
    """
    Return the total of approved expenses linked to a trip.
    """

    result = Expense.objects.filter(
        trip=trip,
        status=Expense.Status.APPROVED,
    ).aggregate(
        total=Sum("amount")
    )

    return result["total"] or Decimal("0.00")

@transaction.atomic
def submit_driver_expense_claim(*, driver_user, trip_id, expense_date, payment_method, items, receipt=None):
    """Create a single trip claim and its expense lines atomically."""
    if not items:
        raise ValidationError("A claim must contain at least one expense item.")
    trip = Trip.objects.select_for_update().select_related("business").filter(id=trip_id).first()
    if trip is None:
        raise ValidationError("Trip not found.")
    from .models import ExpenseClaim
    claim = ExpenseClaim.objects.create(
        business=trip.business, trip=trip, submitted_by=driver_user,
        expense_date=expense_date, payment_method=payment_method,
        status=ExpenseClaim.Status.PENDING,
    )
    created = []
    for index, item in enumerate(items):
        expense = submit_driver_expense(
            driver_user=driver_user, trip_id=trip_id, category=item["category"],
            amount=item["amount"], expense_date=expense_date,
            description=item.get("description", ""), payment_method=payment_method,
            receipt=receipt if index == 0 else None,
        )
        expense.claim = claim
        expense.save(update_fields=["claim", "updated_at"])
        created.append(expense)
    return claim, created


@transaction.atomic
def review_driver_expense_claim(*, owner, claim_id, decision, reason=""):
    """Owner approves/rejects all pending lines within one atomic claim review."""
    from .models import ExpenseClaim
    claim = (ExpenseClaim.objects.select_for_update().select_related("business")
             .filter(id=claim_id, business__owner=owner, business__is_active=True).first())
    if claim is None:
        raise ValidationError("Claim not found or you do not have permission.")
    if claim.status != ExpenseClaim.Status.PENDING:
        raise ValidationError("Only pending claims can be reviewed.")
    expenses = list(claim.items.select_for_update().filter(status=Expense.Status.PENDING).order_by("created_at"))
    if not expenses:
        raise ValidationError("This claim has no pending expense items.")
    if decision == "reject" and not str(reason).strip():
        raise ValidationError("A rejection reason is required.")
    now = timezone.now()
    for expense in expenses:
        previous = expense.status
        expense.status = Expense.Status.APPROVED if decision == "approve" else Expense.Status.REJECTED
        expense.reviewed_by = owner
        expense.reviewed_at = now
        expense.rejection_reason = "" if decision == "approve" else str(reason).strip()
        expense.save()
        ExpenseAuditLog.objects.create(
            expense=expense, action=(ExpenseAuditLog.Action.APPROVED if decision == "approve" else ExpenseAuditLog.Action.REJECTED),
            performed_by=owner, previous_status=previous, new_status=expense.status,
            reason=("Driver expense claim approved by business owner." if decision == "approve" else str(reason).strip()),
        )
    claim.status = ExpenseClaim.Status.APPROVED if decision == "approve" else ExpenseClaim.Status.REJECTED
    claim.reviewed_by = owner
    claim.reviewed_at = now
    claim.rejection_reason = "" if decision == "approve" else str(reason).strip()
    claim.save(update_fields=["status", "reviewed_by", "reviewed_at", "rejection_reason", "updated_at"])
    return claim
