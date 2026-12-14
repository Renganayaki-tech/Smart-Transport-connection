from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.parsers import (
    JSONParser,
    FormParser,
    MultiPartParser,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Expense

from .serializers import (
    OwnerExpenseCreateSerializer,
    DriverExpenseCreateSerializer,
    ExpenseSerializer,
    ExpenseListQuerySerializer,
    ExpenseRejectSerializer,
    ExpenseCancelSerializer,
    ExpenseReimbursementCreateSerializer,
    ExpenseReimbursementSerializer,
    DriverExpenseClaimCreateSerializer,
    ExpenseClaimSerializer,
)
from .services import (
    create_owner_expense,
    submit_driver_expense,
    reject_driver_expense,
    approve_driver_expense,
    get_expense_for_receipt_download,
    cancel_owner_expense,
    record_expense_reimbursement,
    submit_driver_expense_claim,
    review_driver_expense_claim,
)

from django.http import FileResponse
from rest_framework.exceptions import NotFound



class OwnerExpenseCreateView(APIView):

    permission_classes = [IsAuthenticated]

    parser_classes = [
        JSONParser,
        FormParser,
        MultiPartParser,
    ]

    def post(self, request):

        # 1. Validate incoming request data.
        serializer = OwnerExpenseCreateSerializer(
            data=request.data,
            context={"request": request},
        )

        serializer.is_valid(raise_exception=True)

        # 2. Extract validated business and trip objects.
        data = serializer.validated_data

        business = data["business"]
        trip = data.get("trip")

        # 3. Call the business service.
        try:
            expense = create_owner_expense(
                owner=request.user,
                business_id=business.id,
                trip_id=trip.id if trip else None,
                category=data["category"],
                amount=data["amount"],
                expense_date=data["expense_date"],
                description=data["description"],
                payment_method=data["payment_method"],
                paid_by=data["paid_by"],
                receipt=data.get("receipt"),
            )

        except DjangoValidationError as exc:

            if hasattr(exc, "message_dict"):
                detail = exc.message_dict
            else:
                detail = exc.messages

            raise DRFValidationError(detail)

        # 4. Serialize the created expense.
        response_serializer = ExpenseSerializer(expense)

        # 5. Return HTTP 201 Created.
        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )

    def get(self, request):

        # 1. Validate URL query parameters.
        query_serializer = ExpenseListQuerySerializer(
            data=request.query_params,
        )

        query_serializer.is_valid(raise_exception=True)

        filters = query_serializer.validated_data

        # 2. Retrieve only expenses belonging to this owner.
        # No active-business filter: historical records remain visible.
        expenses = (
            Expense.objects
            .filter(
                business__owner=request.user,
            )
            .select_related(
                "business",
                "trip",
                "submitted_by",
                "reviewed_by",
                "withdrawn_by",
                "cancelled_by",
            )
            .order_by(
                "-expense_date",
                "-created_at",
            )
        )

        # 3. Apply optional business filter.
        if "business" in filters:
            expenses = expenses.filter(
                business_id=filters["business"],
            )

        # 4. Apply optional status filter.
        if "status" in filters:
            expenses = expenses.filter(
                status=filters["status"],
            )

        # 5. Apply optional date filters.
        if "start_date" in filters:
            expenses = expenses.filter(
                expense_date__gte=filters["start_date"],
            )

        if "end_date" in filters:
            expenses = expenses.filter(
                expense_date__lte=filters["end_date"],
            )

        # 6. Convert database objects into response data.
        response_serializer = ExpenseSerializer(
            expenses,
            many=True,
        )

        # 7. Return HTTP 200 OK.
        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK,
        )
        
        
class DriverExpenseSubmitView(APIView):

    permission_classes = [IsAuthenticated]

    parser_classes = [
        JSONParser,
        FormParser,
        MultiPartParser,
    ]

    def post(self, request):

        serializer = DriverExpenseCreateSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data

        try:
            expense = submit_driver_expense(
                driver_user=request.user,
                trip_id=data["trip"].id,
                category=data["category"],
                amount=data["amount"],
                expense_date=data["expense_date"],
                description=data["description"],
                payment_method=data["payment_method"],
                receipt=data.get("receipt"),
            )

        except DjangoValidationError as exc:
            raise DRFValidationError(exc.messages)

        response_serializer = ExpenseSerializer(expense)

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class OwnerExpenseCancelView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, expense_id):
        serializer = ExpenseCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            expense = cancel_owner_expense(
                owner=request.user,
                expense_id=expense_id,
                reason=serializer.validated_data["reason"],
            )
        except DjangoValidationError as exc:
            raise DRFValidationError(
                getattr(exc, "message_dict", None) or exc.messages
            )

        response_serializer = ExpenseSerializer(expense)

        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK,
        )
        
class OwnerExpenseReimbursementView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, expense_id):
        serializer = ExpenseReimbursementCreateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        try:
            reimbursement = record_expense_reimbursement(
                owner=request.user,
                expense_id=expense_id,
                **serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise DRFValidationError(
                getattr(exc, "message_dict", None) or exc.messages
            )

        response_serializer = ExpenseReimbursementSerializer(
            reimbursement
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )

class OwnerExpenseRejectView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, expense_id):

        # 1. Validate the rejection reason.
        serializer = ExpenseRejectSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        # 2. Extract the validated reason.
        reason = serializer.validated_data[
            "rejection_reason"
        ]

        # 3. Call the business service.
        try:
            expense = reject_driver_expense(
                owner=request.user,
                expense_id=expense_id,
                reason=reason,
            )

        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                detail = exc.message_dict
            else:
                detail = exc.messages

            raise DRFValidationError(detail)

        # 4. Serialize the updated expense.
        response_serializer = ExpenseSerializer(expense)

        # 5. Return HTTP 200 OK.
        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK,
        )



class OwnerExpenseApproveView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, expense_id):

        # 1. Call the approval service.
        try:
            expense = approve_driver_expense(
                owner=request.user,
                expense_id=expense_id,
            )

        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                detail = exc.message_dict
            else:
                detail = exc.messages

            raise DRFValidationError(detail)

        # 2. Serialize the updated expense.
        response_serializer = ExpenseSerializer(expense)

        # 3. Return HTTP 200 OK.
        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK,
        )



class ExpenseReceiptDownloadView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request, expense_id):

        # 1. Check whether this user is allowed to access the receipt.
        try:
            expense = get_expense_for_receipt_download(
                user=request.user,
                expense_id=expense_id,
            )

        except DjangoValidationError:
            # Hide whether the expense exists from unauthorized users.
            raise NotFound("Receipt not found.")

        # 2. Get the receipt file.
        receipt = expense.receipt

        # 3. Check whether the file physically exists in private storage.
        if not receipt.storage.exists(receipt.name):
            raise NotFound("Receipt not found.")

        # 4. Open the file in read-binary mode.
        file_handle = receipt.open("rb")

        # 5. Extract a safe filename from the stored file path.
        import os
        filename = os.path.basename(receipt.name)

        # 6. Stream the file as a download.
        response = FileResponse(
            file_handle,
            as_attachment=True,
            filename=filename,
            content_type="application/octet-stream",
        )

        # 7. Prevent browsers from interpreting the file as another content type.
        response["X-Content-Type-Options"] = "nosniff"

        return response


class DriverExpenseListView(APIView):
    """Return only expenses submitted by the authenticated driver."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        expenses = (
            Expense.objects.filter(submitted_by=request.user)
            .select_related("business", "trip", "submitted_by", "reviewed_by")
            .order_by("-expense_date", "-created_at")
        )
        serializer = ExpenseSerializer(expenses, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class DriverExpenseClaimSubmitView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def post(self, request):
        serializer = DriverExpenseClaimCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            claim, expenses = submit_driver_expense_claim(
                driver_user=request.user, trip_id=data["trip"],
                expense_date=data["expense_date"], payment_method=data["payment_method"],
                items=data["items"], receipt=data.get("receipt"),
            )
        except DjangoValidationError as exc:
            raise DRFValidationError(getattr(exc, "message_dict", None) or exc.messages)
        return Response(ExpenseClaimSerializer(claim).data, status=status.HTTP_201_CREATED)


class DriverExpenseClaimListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .models import ExpenseClaim
        claims = (ExpenseClaim.objects.filter(submitted_by=request.user)
                  .select_related("business", "trip", "submitted_by", "reviewed_by")
                  .prefetch_related("items", "items__reimbursements")
                  .order_by("-created_at"))
        return Response(ExpenseClaimSerializer(claims, many=True).data, status=status.HTTP_200_OK)


class OwnerExpenseClaimListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .models import ExpenseClaim
        claims = (ExpenseClaim.objects.filter(business__owner=request.user)
                  .select_related("business", "trip", "submitted_by", "reviewed_by")
                  .prefetch_related("items", "items__reimbursements")
                  .order_by("-created_at"))
        return Response(ExpenseClaimSerializer(claims, many=True).data, status=status.HTTP_200_OK)


class OwnerExpenseClaimReviewView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, claim_id, decision):
        if decision not in ("approve", "reject"):
            raise DRFValidationError({"decision": "Choose approve or reject."})
        reason = request.data.get("rejection_reason", "")
        try:
            claim = review_driver_expense_claim(owner=request.user, claim_id=claim_id,
                                               decision=decision, reason=reason)
        except DjangoValidationError as exc:
            raise DRFValidationError(getattr(exc, "message_dict", None) or exc.messages)
        return Response(ExpenseClaimSerializer(claim).data, status=status.HTTP_200_OK)
