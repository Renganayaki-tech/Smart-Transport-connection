from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated

from django.shortcuts import get_object_or_404
from django.utils import timezone

from .models import Business
from .serializers import (
    BusinessSerializer,
    BusinessDirectorySerializer,
)

from django.db.models import Q


class BusinessCreateView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):

        serializer = BusinessSerializer(
            data=request.data
        )

        if serializer.is_valid():

            business = serializer.save(
                owner=request.user
            )

            return Response(
                {
                    "message": "Business created successfully.",
                    "business": BusinessSerializer(business).data,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )


class BusinessListView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        businesses = Business.objects.filter(
            owner=request.user,
            is_active=True
        )

        serializer = BusinessSerializer(
            businesses,
            many=True
        )

        return Response(
            {
                "businesses": serializer.data
            },
            status=status.HTTP_200_OK,
        )

class BusinessDirectoryView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        search_query = request.query_params.get(
            "search",
            ""
        ).strip()

        businesses = Business.objects.filter(
            is_active=True
        )

        if search_query:
            businesses = businesses.filter(
                Q(business_name__icontains=search_query)
                | Q(city__icontains=search_query)
            )

        businesses = businesses.order_by(
            "business_name"
        )

        serializer = BusinessDirectorySerializer(
            businesses,
            many=True
        )

        return Response(
            {
                "businesses": serializer.data
            },
            status=status.HTTP_200_OK,
        )

class BusinessDetailView(APIView):

    permission_classes = [IsAuthenticated]

    def get_business(self, request, business_id):

        return get_object_or_404(
            Business,
            id=business_id,
            owner=request.user,
            is_active=True
        )

    def get(self, request, business_id):

        business = self.get_business(
            request,
            business_id
        )

        serializer = BusinessSerializer(business)

        return Response(
            {
                "business": serializer.data
            },
            status=status.HTTP_200_OK,
        )

    def put(self, request, business_id):

        business = self.get_business(
            request,
            business_id
        )

        serializer = BusinessSerializer(
            business,
            data=request.data
        )

        if serializer.is_valid():

            serializer.save()

            return Response(
                {
                    "message": "Business updated successfully.",
                    "business": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    def patch(self, request, business_id):

        business = self.get_business(
            request,
            business_id
        )

        serializer = BusinessSerializer(
            business,
            data=request.data,
            partial=True
        )

        if serializer.is_valid():

            serializer.save()

            return Response(
                {
                    "message": "Business updated successfully.",
                    "business": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    def delete(self, request, business_id):

        business = self.get_business(
            request,
            business_id
        )

        business.is_active = False

        business.updated_at = timezone.now()

        business.save(
            update_fields=[
                "is_active",
                "updated_at",
            ]
        )

        return Response(
            {
                "message": "Business deactivated successfully."
            },
            status=status.HTTP_200_OK,
        )
