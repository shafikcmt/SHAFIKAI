from django.urls import path

from . import api

urlpatterns = [
    path("billing/", api.billing_overview, name="billing"),
    path("billing/checkout/", api.checkout, name="billing-checkout"),
]
