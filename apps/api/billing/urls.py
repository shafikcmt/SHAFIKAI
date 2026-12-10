from django.urls import path

from . import api

urlpatterns = [
    path("sslcommerz/ipn/", api.sslcommerz_ipn, name="sslcommerz-ipn"),
    path("sslcommerz/return/", api.sslcommerz_return, name="sslcommerz-return"),
    path("webhooks/paddle/", api.paddle_webhook, name="paddle-webhook"),
]
