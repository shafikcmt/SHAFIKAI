from django.urls import path

from . import dev_views, views

urlpatterns = [
    path("billing/", views.BillingView.as_view()),
    path("billing/checkout/", views.CheckoutView.as_view()),
    path("billing/trial/", views.TrialView.as_view()),
    path("billing/cancel/", views.CancelView.as_view()),
    path("billing/dev-simulate/", dev_views.SimulatePaymentView.as_view()),
]
