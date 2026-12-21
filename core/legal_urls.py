from django.urls import path

from .legal_views import (
    DeleteAccountPageView,
    PrivacyPolicyPageView,
    SupportPageView,
    TermsPageView,
)

urlpatterns = [
    path("legal/privacy/", PrivacyPolicyPageView.as_view(), name="legal-privacy"),
    path("legal/terms/", TermsPageView.as_view(), name="legal-terms"),
    path("legal/delete-account/", DeleteAccountPageView.as_view(), name="legal-delete-account"),
    path("support/", SupportPageView.as_view(), name="support"),
]
