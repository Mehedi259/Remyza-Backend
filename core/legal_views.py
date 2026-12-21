"""Public legal and support pages linked from the App Store and Google Play."""

from django.views.generic import TemplateView

SUPPORT_EMAIL = "support@trychesera.com"
LAST_UPDATED = "December 21, 2026"


class LegalPageView(TemplateView):
    page_title = ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            page_title=self.page_title,
            support_email=SUPPORT_EMAIL,
            last_updated=LAST_UPDATED,
        )
        return context


class PrivacyPolicyPageView(LegalPageView):
    template_name = "legal/privacy.html"
    page_title = "Privacy Policy"


class TermsPageView(LegalPageView):
    template_name = "legal/terms.html"
    page_title = "Terms of Use"


class SupportPageView(LegalPageView):
    template_name = "legal/support.html"
    page_title = "Support"


class DeleteAccountPageView(LegalPageView):
    template_name = "legal/delete_account.html"
    page_title = "Delete your account"
