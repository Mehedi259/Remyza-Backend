from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.throttling import ScopedRateThrottle

from accounts.choices import OTPPurpose
from accounts.models import OTPVerification, User
from accounts.services import OTPDeliveryError, send_registration_otp_sms
from accounts.views import (
    AdminProfileAPIView,
    AdminLoginAPIView,
    AdminUserDetailAPIView,
    AdminUserExportCSVAPIView,
    AdminUserListAPIView,
    ChangePasswordAPIView,
    ClientSignupAPIView,
    ClientSendOTPAPIView,
    ClientVerifyOTPAPIView,
    CurrentUserAPIView,
    CurrentUserCheseraNumberAPIView,
    CurrentUserPlanAndProgressAPIView,
    PasswordResetConfirmAPIView,
    PasswordResetRequestAPIView,
    PasswordResetVerifyAPIView,
)
from business.models import Organization
from common.choices import Status
from core.models import BusinessType
from credits.models import CreditSettings, TrialClaim
from credits.services.trial import grant_starter_credits
from crm.models import Lead
from subscription.models import StoreProduct, UserSubscription
from sentdm.choices import SentDMCampaignStatus, SentDMMessageDirection, SentDMProfileStatus, SentDMWhatsAppConnectionSource, SentDMWhatsAppConnectionStatus
from sentdm.models import SentDMCampaign, SentDMMessage, SentDMProfile


class AdminPasswordResetAPIViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin = User.objects.create_user(
            phone_number="+15550001111",
            email="admin@example.com",
            password="OldStrongPass123!",
            is_staff=True,
            user_type="ADMIN",
            status=Status.ACTIVE,
        )

    @patch("accounts.views.send_password_reset_otp_email")
    def test_admin_can_complete_email_password_reset_once(self, mocked_send):
        request = self.factory.post(
            "/api/v1/admin/auth/password-reset/request/",
            {"email": "ADMIN@example.com"},
            format="json",
        )
        response = PasswordResetRequestAPIView.as_view()(request)
        self.assertEqual(response.status_code, 200)
        otp = OTPVerification.objects.get(user=self.admin, purpose=OTPPurpose.PASSWORD_RESET)
        mocked_send.assert_called_once_with(email="admin@example.com", otp=otp.otp_code)

        request = self.factory.post(
            "/api/v1/admin/auth/password-reset/verify/",
            {"email": "admin@example.com", "otp": otp.otp_code},
            format="json",
        )
        response = PasswordResetVerifyAPIView.as_view()(request)
        self.assertEqual(response.status_code, 200)
        token = response.data["reset_token"]

        payload = {
            "reset_token": token,
            "new_password": "NewStrongPass456!",
            "confirm_new_password": "NewStrongPass456!",
        }
        response = PasswordResetConfirmAPIView.as_view()(
            self.factory.post("/api/v1/admin/auth/password-reset/confirm/", payload, format="json")
        )
        self.assertEqual(response.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password("NewStrongPass456!"))

        replay = PasswordResetConfirmAPIView.as_view()(
            self.factory.post("/api/v1/admin/auth/password-reset/confirm/", payload, format="json")
        )
        self.assertEqual(replay.status_code, 400)

    @patch("accounts.views.send_password_reset_otp_email")
    def test_unknown_email_returns_generic_success_without_sending(self, mocked_send):
        response = PasswordResetRequestAPIView.as_view()(
            self.factory.post(
                "/api/v1/admin/auth/password-reset/request/",
                {"email": "missing@example.com"},
                format="json",
            )
        )
        self.assertEqual(response.status_code, 200)
        mocked_send.assert_not_called()



class ClientSignupAPIViewTests(TestCase):
    def setUp(self):
        self.sms_patcher = patch("accounts.views.send_registration_otp_sms")
        self.mock_send_registration_otp = self.sms_patcher.start()
        self.addCleanup(self.sms_patcher.stop)
        self.factory = APIRequestFactory()
        self.payload = {
            "full_name": "Test Agent",
            "email": "agent@example.com",
            "phone_number": "+15558880000",
            "city": "Austin",
            "country": "United States",
            "country_code": "+1",
        }

    def test_signup_creates_unverified_user_and_registration_otp(self):
        request = self.factory.post("/api/v1/client/auth/signup/", self.payload, format="json")

        response = ClientSignupAPIView.as_view()(request)

        self.assertEqual(response.status_code, 201)
        user = User.objects.get(phone_number=self.payload["phone_number"])
        self.assertEqual(user.full_name, "Test Agent")
        self.assertEqual(user.email, "agent@example.com")
        self.assertEqual(user.city, "Austin")
        self.assertEqual(user.country, "United States")
        self.assertEqual(user.country_code, "+1")
        self.assertFalse(user.is_phone_verified)
        self.assertTrue(
            OTPVerification.objects.filter(
                user=user,
                phone_number=self.payload["phone_number"],
                purpose=OTPPurpose.REGISTER,
                is_used=False,
            ).exists()
        )
        self.assertEqual(response.data["data"]["user"]["city"], "Austin")
        self.assertEqual(response.data["data"]["user"]["country"], "United States")
        self.mock_send_registration_otp.assert_called_once()

    def test_signup_updates_existing_unverified_user_and_resends_otp(self):
        user = User.objects.create(
            phone_number=self.payload["phone_number"],
            full_name="Old Name",
            email="old@example.com",
            is_phone_verified=False,
        )
        request = self.factory.post("/api/v1/client/auth/signup/", self.payload, format="json")

        response = ClientSignupAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.full_name, "Test Agent")
        self.assertEqual(user.email, "agent@example.com")
        self.assertEqual(user.city, "Austin")
        self.assertEqual(response.data["data"]["is_new_user"], False)
        self.assertEqual(OTPVerification.objects.filter(user=user, purpose=OTPPurpose.REGISTER, is_used=False).count(), 1)

    def test_signup_rejects_verified_phone_number(self):
        User.objects.create(
            phone_number=self.payload["phone_number"],
            email="verified@example.com",
            is_phone_verified=True,
        )
        request = self.factory.post("/api/v1/client/auth/signup/", self.payload, format="json")

        response = ClientSignupAPIView.as_view()(request)

        self.assertEqual(response.status_code, 400)
        self.assertIn("phone_number", response.data)

    def test_signup_cannot_overwrite_staff_account(self):
        admin = User.objects.create(
            phone_number=self.payload["phone_number"],
            email="admin@example.com",
            is_staff=True,
            is_phone_verified=False,
        )
        request = self.factory.post("/api/v1/client/auth/signup/", self.payload, format="json")

        response = ClientSignupAPIView.as_view()(request)

        self.assertEqual(response.status_code, 400)
        self.assertIn("phone_number", response.data)
        admin.refresh_from_db()
        self.assertEqual(admin.email, "admin@example.com")
        self.mock_send_registration_otp.assert_not_called()

    def test_signup_otp_verify_returns_new_profile_fields(self):
        signup_request = self.factory.post("/api/v1/client/auth/signup/", self.payload, format="json")
        ClientSignupAPIView.as_view()(signup_request)
        otp = OTPVerification.objects.get(phone_number=self.payload["phone_number"], purpose=OTPPurpose.REGISTER)
        verify_request = self.factory.post(
            "/api/v1/client/auth/verify-otp/",
            {"phone_number": self.payload["phone_number"], "otp": otp.otp_code},
            format="json",
        )

        response = ClientVerifyOTPAPIView.as_view()(verify_request)

        self.assertEqual(response.status_code, 200)
        user = User.objects.get(phone_number=self.payload["phone_number"])
        self.assertTrue(user.is_phone_verified)
        self.assertEqual(response.data["data"]["user"]["email"], "agent@example.com")
        self.assertEqual(response.data["data"]["user"]["city"], "Austin")
        self.assertEqual(response.data["data"]["user"]["country"], "United States")
        self.assertEqual(response.data["data"]["user"]["country_code"], "+1")


class ClientEmailSignupTests(TestCase):
    def setUp(self):
        cache.clear()
        self.factory = APIRequestFactory()
        self.payload = {
            "full_name": "Email Agent",
            "email": "New.Agent@example.com",
            "phone_number": "+15558887777",
            "city": "Austin",
            "country": "United States",
            "country_code": "+1",
            "verification_channel": "email",
        }
        credit_settings = CreditSettings.get_solo()
        credit_settings.signup_starter_credits_enabled = True
        credit_settings.trial_credits = 5
        credit_settings.save()

    def _signup(self, **overrides):
        return ClientSignupAPIView.as_view()(
            self.factory.post("/api/v1/client/auth/signup/", {**self.payload, **overrides}, format="json")
        )

    def _verify(self, **payload):
        return ClientVerifyOTPAPIView.as_view()(
            self.factory.post("/api/v1/client/auth/verify-otp/", payload, format="json")
        )

    def test_email_signup_sends_no_sms_and_verifies_the_email(self):
        with patch("accounts.views.send_registration_otp_sms") as mocked_sms:
            response = self._signup()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["data"]["delivery_channel"], "email")
        mocked_sms.assert_not_called()
        otp = OTPVerification.objects.get(purpose=OTPPurpose.REGISTER)
        self.assertEqual((otp.email, otp.phone_number), ("new.agent@example.com", ""))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["new.agent@example.com"])
        self.assertIn(otp.otp_code, mail.outbox[0].body)

        response = self._verify(email="new.agent@example.com", otp=otp.otp_code, purpose="REGISTER")

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data["data"])
        self.assertEqual(response.data["message"], "Email verified successfully.")
        user = User.objects.get(phone_number=self.payload["phone_number"])
        self.assertTrue(user.is_email_verified)
        self.assertFalse(user.is_phone_verified)
        self.assertEqual(TrialClaim.objects.filter(user=user).count(), 2)

        # The verified email can now log in.
        response = ClientSendOTPAPIView.as_view()(
            self.factory.post("/api/v1/client/auth/send-otp/", {"email": "new.agent@example.com"}, format="json")
        )
        self.assertEqual(response.status_code, 200)

    def test_register_code_is_not_accepted_as_a_login_code(self):
        self._signup()
        otp = OTPVerification.objects.get(purpose=OTPPurpose.REGISTER)

        self.assertEqual(self._verify(email="new.agent@example.com", otp=otp.otp_code).status_code, 400)

    def test_new_signup_for_the_same_phone_cancels_the_earlier_email_code(self):
        self._signup(email="first@example.com")
        first = OTPVerification.objects.get(email="first@example.com")
        self._signup(email="second@example.com")

        response = self._verify(email="first@example.com", otp=first.otp_code, purpose="REGISTER")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.get(phone_number=self.payload["phone_number"]).is_email_verified)

    def test_new_signup_for_the_same_email_cancels_the_other_accounts_code(self):
        self._signup(phone_number="+15558881234")
        first = OTPVerification.objects.get(purpose=OTPPurpose.REGISTER)
        self._signup()

        response = self._verify(email="new.agent@example.com", otp=first.otp_code, purpose="REGISTER")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(OTPVerification.objects.filter(is_used=False).count(), 1)

    def test_email_verified_account_cannot_be_signed_up_again(self):
        User.objects.create(
            phone_number=self.payload["phone_number"], email="new.agent@example.com", is_email_verified=True
        )

        same_email = self._signup(phone_number="+15558886666")
        same_phone = self._signup(email="other@example.com", verification_channel="sms")

        self.assertIn("email", same_email.data)
        self.assertIn("phone_number", same_phone.data)

    @override_settings(REGISTRATION_OTP_ADMIN_FALLBACK_ENABLED=True)
    def test_failed_email_reports_an_error_and_rolls_back(self):
        with patch("accounts.services.EmailMultiAlternatives.send", side_effect=OSError("SMTP down")):
            response = self._signup()

        self.assertEqual(response.status_code, 503)
        self.assertFalse(User.objects.filter(phone_number=self.payload["phone_number"]).exists())

    def test_same_mailbox_gets_one_trial(self):
        first = User.objects.create(phone_number="+15550000001", email="one@example.com", is_email_verified=True)
        second = User.objects.create(phone_number="+15550000002", email="One@example.com", is_email_verified=True)

        self.assertIsNotNone(grant_starter_credits(first))
        self.assertIsNone(grant_starter_credits(second))


class ClientSignupAdminOTPFallbackTests(TestCase):
    def setUp(self):
        cache.clear()
        self.factory = APIRequestFactory()
        self.payload = {
            "full_name": "Fallback Agent",
            "email": "fallback@example.com",
            "phone_number": "+15558889999",
            "city": "Austin",
            "country": "United States",
            "country_code": "+1",
        }

    @override_settings(
        SENTDM_SYSTEM_PROFILE_ID="",
        SENTDM_OTP_TEMPLATE_ID="",
        SENTDM_OTP_TEMPLATE_NAME="",
        REGISTRATION_OTP_ADMIN_FALLBACK_ENABLED=True,
    )
    def test_preserves_signup_otp_for_admin_when_temporary_fallback_is_enabled(self):
        request = self.factory.post("/api/v1/client/auth/signup/", self.payload, format="json")

        response = ClientSignupAPIView.as_view()(request)

        self.assertEqual(response.status_code, 201)
        self.assertIn("admin testing", response.data["message"])
        otp = OTPVerification.objects.get(
            phone_number=self.payload["phone_number"],
            purpose=OTPPurpose.REGISTER,
        )
        self.assertTrue(otp.otp_code)
        self.assertFalse(otp.is_used)

    @override_settings(
        SENTDM_SYSTEM_PROFILE_ID="",
        SENTDM_OTP_TEMPLATE_ID="",
        SENTDM_OTP_TEMPLATE_NAME="",
        REGISTRATION_OTP_ADMIN_FALLBACK_ENABLED=False,
    )
    def test_strict_mode_rolls_back_signup_when_sms_is_not_configured(self):
        request = self.factory.post("/api/v1/client/auth/signup/", self.payload, format="json")

        response = ClientSignupAPIView.as_view()(request)

        self.assertEqual(response.status_code, 503)
        self.assertFalse(User.objects.filter(phone_number=self.payload["phone_number"]).exists())
        self.assertFalse(
            OTPVerification.objects.filter(phone_number=self.payload["phone_number"]).exists()
        )


@override_settings(
    SENTDM_API_KEY="test-key",
    SENTDM_API_BASE="https://api.sent.dm/v3",
    SENTDM_SANDBOX_MODE=True,
    SENTDM_SYSTEM_PROFILE_ID="profile_test",
    SENTDM_OTP_TEMPLATE_ID="template_test",
)
class RegistrationOTPLiveSendTests(TestCase):
    def _send(self):
        with patch("sentdm.client.requests.request") as mocked_request:
            mocked_request.return_value.status_code = 202
            mocked_request.return_value.headers = {}
            mocked_request.return_value.json.return_value = {
                "success": True,
                "data": {"status": "QUEUED", "recipients": [{"message_id": "msg_test"}]},
            }
            send_registration_otp_sms(phone_number="+15558880000", otp="123456", otp_id=1)
        return mocked_request.call_args.kwargs

    @override_settings(SENTDM_OTP_LIVE_ENABLED=True)
    def test_live_otp_skips_sandbox_and_sends_as_the_organization(self):
        kwargs = self._send()

        self.assertNotIn("sandbox", kwargs["json"])
        self.assertNotIn("x-profile-id", kwargs["headers"])
        self.assertEqual(kwargs["json"]["template"]["id"], "template_test")

    @override_settings(SENTDM_OTP_LIVE_ENABLED=False)
    def test_otp_stays_in_sandbox_when_live_sending_is_off(self):
        kwargs = self._send()

        self.assertTrue(kwargs["json"]["sandbox"])
        self.assertEqual(kwargs["headers"]["x-profile-id"], "profile_test")


class ThrottleClientIPTests(TestCase):
    def test_spoofed_forwarded_for_does_not_change_throttle_identity(self):
        request = APIRequestFactory().post("/", HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.9")

        self.assertEqual(ScopedRateThrottle().get_ident(request), "203.0.113.9")


class ClientEmailOTPLoginAPIViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.factory = APIRequestFactory()
        self.user = User.objects.create(
            phone_number="+15558881111",
            email="agent@example.com",
            full_name="Email Agent",
            is_phone_verified=True,
            user_type="CLIENT",
        )

    @patch("accounts.views.send_login_otp_email")
    def test_send_login_otp_uses_registered_email(self, mocked_send):
        request = self.factory.post(
            "/api/v1/client/auth/send-otp/",
            {"email": "Agent@Example.com"},
            format="json",
        )

        response = ClientSendOTPAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        otp = OTPVerification.objects.get(user=self.user, purpose=OTPPurpose.LOGIN)
        self.assertEqual(otp.email, "agent@example.com")
        self.assertEqual(otp.phone_number, "")
        mocked_send.assert_called_once_with(email="agent@example.com", otp=otp.otp_code)
        self.assertEqual(response.data["data"]["delivery_channel"], "email")
        self.assertNotEqual(response.data["data"]["email"], "agent@example.com")

    @patch("accounts.views.send_login_otp_email")
    def test_verify_email_login_otp_returns_tokens(self, mocked_send):
        send_request = self.factory.post(
            "/api/v1/client/auth/send-otp/",
            {"email": "agent@example.com"},
            format="json",
        )
        ClientSendOTPAPIView.as_view()(send_request)
        otp = OTPVerification.objects.get(user=self.user, purpose=OTPPurpose.LOGIN)
        verify_request = self.factory.post(
            "/api/v1/client/auth/verify-otp/",
            {"email": "agent@example.com", "otp": otp.otp_code},
            format="json",
        )

        response = ClientVerifyOTPAPIView.as_view()(verify_request)

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data["data"])
        self.assertIn("refresh", response.data["data"])

    @patch("accounts.views.send_login_otp_email")
    def test_unverified_user_cannot_request_email_login_otp(self, mocked_send):
        self.user.is_phone_verified = False
        self.user.save(update_fields=["is_phone_verified"])
        request = self.factory.post(
            "/api/v1/client/auth/send-otp/",
            {"email": "agent@example.com"},
            format="json",
        )

        response = ClientSendOTPAPIView.as_view()(request)

        self.assertEqual(response.status_code, 400)
        mocked_send.assert_not_called()

    @override_settings(REGISTRATION_OTP_ADMIN_FALLBACK_ENABLED=True)
    @patch("accounts.views.send_login_otp_email", side_effect=OTPDeliveryError("SMTP unavailable"))
    def test_preserves_login_otp_for_admin_when_email_delivery_fails(self, mocked_send):
        request = self.factory.post(
            "/api/v1/client/auth/send-otp/",
            {"email": "agent@example.com"},
            format="json",
        )

        response = ClientSendOTPAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertIn("admin testing", response.data["message"])
        self.assertEqual(response.data["data"]["delivery_channel"], "admin_test_fallback")
        otp = OTPVerification.objects.get(user=self.user, purpose=OTPPurpose.LOGIN)
        self.assertTrue(otp.otp_code)
        self.assertFalse(otp.is_used)
        mocked_send.assert_called_once()

    @override_settings(REGISTRATION_OTP_ADMIN_FALLBACK_ENABLED=False)
    @patch("accounts.views.send_login_otp_email", side_effect=OTPDeliveryError("SMTP unavailable"))
    def test_deletes_login_otp_when_email_delivery_fails_in_strict_mode(self, mocked_send):
        request = self.factory.post(
            "/api/v1/client/auth/send-otp/",
            {"email": "agent@example.com"},
            format="json",
        )

        response = ClientSendOTPAPIView.as_view()(request)

        self.assertEqual(response.status_code, 503)
        self.assertFalse(
            OTPVerification.objects.filter(user=self.user, purpose=OTPPurpose.LOGIN).exists()
        )
        mocked_send.assert_called_once()


class StoreReviewLoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.factory = APIRequestFactory()
        self.reviewer = User.objects.create(
            phone_number="+15558882222",
            email="review@example.com",
            full_name="Store Reviewer",
            is_phone_verified=True,
            user_type="CLIENT",
        )
        self.other = User.objects.create(
            phone_number="+15558883333",
            email="other@example.com",
            full_name="Other Agent",
            is_phone_verified=True,
            user_type="CLIENT",
        )

    def _send(self, email):
        request = self.factory.post("/api/v1/client/auth/send-otp/", {"email": email}, format="json")
        return ClientSendOTPAPIView.as_view()(request)

    def _verify(self, email, otp):
        request = self.factory.post(
            "/api/v1/client/auth/verify-otp/", {"email": email, "otp": otp}, format="json"
        )
        return ClientVerifyOTPAPIView.as_view()(request)

    @override_settings(APP_REVIEW_LOGIN_EMAIL="review@example.com", APP_REVIEW_LOGIN_OTP="246810")
    @patch("accounts.views.send_login_otp_email")
    def test_review_email_gets_fixed_code_without_sending_email(self, mocked_send):
        response = self._send("Review@Example.com")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["delivery_channel"], "email")
        mocked_send.assert_not_called()
        verify = self._verify("review@example.com", "246810")
        self.assertEqual(verify.status_code, 200)
        self.assertIn("access", verify.data["data"])

    @override_settings(APP_REVIEW_LOGIN_EMAIL="review@example.com", APP_REVIEW_LOGIN_OTP="246810")
    @patch("accounts.managers.OTPVerificationManager.generate_otp", return_value="135790")
    @patch("accounts.views.send_login_otp_email")
    def test_other_emails_still_get_a_random_emailed_code(self, mocked_send, _mocked_generate):
        self._send("other@example.com")

        mocked_send.assert_called_once_with(email="other@example.com", otp="135790")
        self.assertEqual(self._verify("other@example.com", "246810").status_code, 400)
        self.assertEqual(self._verify("other@example.com", "135790").status_code, 200)

    @override_settings(APP_REVIEW_LOGIN_EMAIL="review@example.com", APP_REVIEW_LOGIN_OTP="246810")
    @patch("accounts.views.send_login_otp_email")
    def test_review_code_cannot_be_used_without_requesting_it(self, mocked_send):
        self.assertEqual(self._verify("review@example.com", "246810").status_code, 400)

    @override_settings(APP_REVIEW_LOGIN_EMAIL="review@example.com", APP_REVIEW_LOGIN_OTP="")
    @patch("accounts.views.send_login_otp_email")
    def test_disabled_when_code_not_configured(self, mocked_send):
        self._send("review@example.com")

        mocked_send.assert_called_once()

    @override_settings(APP_REVIEW_LOGIN_EMAIL="review@example.com", APP_REVIEW_LOGIN_OTP="12ab")
    @patch("accounts.views.send_login_otp_email")
    def test_disabled_when_code_is_not_six_digits(self, mocked_send):
        self._send("review@example.com")

        mocked_send.assert_called_once()


class AdminEmailLoginAPIViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin = User.objects.create_user(
            phone_number="+15558882222",
            email="admin@example.com",
            password="StrongAdminPass123!",
            is_staff=True,
            user_type="ADMIN",
        )

    def test_admin_logs_in_with_email_and_password(self):
        request = self.factory.post(
            "/api/v1/admin/auth/login/",
            {"email": "ADMIN@example.com", "password": "StrongAdminPass123!"},
            format="json",
        )

        response = AdminLoginAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data["data"])
        self.assertEqual(response.data["data"]["user"]["email"], "admin@example.com")

    def test_non_staff_cannot_use_admin_login(self):
        self.admin.is_staff = False
        self.admin.save(update_fields=["is_staff"])
        request = self.factory.post(
            "/api/v1/admin/auth/login/",
            {"email": "admin@example.com", "password": "StrongAdminPass123!"},
            format="json",
        )

        response = AdminLoginAPIView.as_view()(request)

        self.assertEqual(response.status_code, 400)

class CurrentUserAPIViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create(
            phone_number="+15551112222",
            email="original@example.com",
            full_name="Original Name",
            city="Austin",
            country="United States",
            country_code="+1",
            is_phone_verified=True,
        )

    def test_patch_keeps_identity_and_system_fields_read_only(self):
        original_last_activity_at = self.user.last_activity_at
        request = self.factory.patch(
            "/api/v1/me/",
            {
                "phone_number": "+15559999999",
                "user_type": "ADMIN",
                "is_phone_verified": False,
                "last_activity_at": "2026-09-12T03:57:26.545Z",
                "email": "updated@example.com",
                "full_name": "Updated Name",
                "city": "Dallas",
                "country": "United States",
                "country_code": "+1",
                "timezone": "America/Chicago",
            },
            format="json",
        )
        force_authenticate(request, user=self.user)

        response = CurrentUserAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone_number, "+15551112222")
        self.assertEqual(self.user.user_type, "CLIENT")
        self.assertTrue(self.user.is_phone_verified)
        self.assertEqual(self.user.last_activity_at, original_last_activity_at)
        self.assertEqual(self.user.email, "updated@example.com")
        self.assertEqual(self.user.full_name, "Updated Name")
        self.assertEqual(self.user.city, "Dallas")
        self.assertEqual(self.user.timezone, "America/Chicago")
        self.assertEqual(response.data["data"]["phone_number"], "+15551112222")
        self.assertEqual(response.data["data"]["user_type"], "CLIENT")
        self.assertTrue(response.data["data"]["is_phone_verified"])
        self.assertEqual(response.data["data"]["timezone"], "America/Chicago")

    def test_current_user_includes_read_only_created_at(self):
        request = self.factory.patch("/api/v1/me/", {"created_at": "2001-01-01T00:00:00Z"}, format="json")
        force_authenticate(request, user=self.user)

        response = CurrentUserAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.created_at.year, 2001)
        self.assertIn("created_at", response.data["data"])
        self.assertTrue(response.data["data"]["created_at"].startswith(str(self.user.created_at.year)))

    def test_patch_rejects_invalid_timezone(self):
        request = self.factory.patch(
            "/api/v1/me/",
            {"timezone": "Not/A_Timezone"},
            format="json",
        )
        force_authenticate(request, user=self.user)

        response = CurrentUserAPIView.as_view()(request)

        self.assertEqual(response.status_code, 400)
        self.assertIn("timezone", response.data)


class ChangePasswordAPIViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create(
            phone_number="+15556667777",
            email="password@example.com",
            full_name="Password User",
        )
        self.user.set_password("OldPass123!")
        self.user.save(update_fields=["password"])

    def test_authenticated_user_can_change_password(self):
        request = self.factory.post(
            "/api/v1/me/password/change/",
            {
                "current_password": "OldPass123!",
                "new_password": "NewPass123!",
                "confirm_new_password": "NewPass123!",
            },
            format="json",
        )
        force_authenticate(request, user=self.user)

        response = ChangePasswordAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewPass123!"))
        self.assertIsNotNone(self.user.last_password_changed_at)

    def test_change_password_rejects_wrong_current_password(self):
        request = self.factory.post(
            "/api/v1/me/password/change/",
            {
                "current_password": "WrongPass123!",
                "new_password": "NewPass123!",
                "confirm_new_password": "NewPass123!",
            },
            format="json",
        )
        force_authenticate(request, user=self.user)

        response = ChangePasswordAPIView.as_view()(request)

        self.assertEqual(response.status_code, 400)
        self.assertIn("current_password", response.data)

    def test_change_password_rejects_mismatch(self):
        request = self.factory.post(
            "/api/v1/me/password/change/",
            {
                "current_password": "OldPass123!",
                "new_password": "NewPass123!",
                "confirm_new_password": "DifferentPass123!",
            },
            format="json",
        )
        force_authenticate(request, user=self.user)

        response = ChangePasswordAPIView.as_view()(request)

        self.assertEqual(response.status_code, 400)
        self.assertIn("confirm_new_password", response.data)


class AdminProfileAPIViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin = User.objects.create(
            phone_number="+15557770000",
            email="admin-profile@example.com",
            full_name="Admin Profile",
            is_staff=True,
            user_type="ADMIN",
        )

    def test_admin_can_get_own_profile(self):
        request = self.factory.get("/api/v1/admin/profile/")
        force_authenticate(request, user=self.admin)

        response = AdminProfileAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["phone_number"], "+15557770000")
        self.assertEqual(response.data["data"]["full_name"], "Admin Profile")

    def test_admin_can_patch_profile_but_not_phone_number(self):
        request = self.factory.patch(
            "/api/v1/admin/profile/",
            {
                "full_name": "Updated Admin",
                "email": "updated-admin@example.com",
                "phone_number": "+15559999999",
            },
            format="json",
        )
        force_authenticate(request, user=self.admin)

        response = AdminProfileAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.full_name, "Updated Admin")
        self.assertEqual(self.admin.email, "updated-admin@example.com")
        self.assertEqual(self.admin.phone_number, "+15557770000")
        self.assertEqual(response.data["data"]["phone_number"], "+15557770000")


class CurrentUserCheseraNumberAPIViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create(phone_number="+15556660001", email="number@example.com")
        self.organization = Organization.objects.create(owner=self.user, name="Number Realty")

    def call_endpoint(self):
        request = self.factory.get("/api/v1/me/chesera-number/")
        force_authenticate(request, user=self.user)
        return CurrentUserCheseraNumberAPIView.as_view()(request)

    def test_returns_pending_when_no_chesera_number_is_assigned(self):
        response = self.call_endpoint()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])
        self.assertFalse(response.data["data"]["assigned"])
        self.assertIsNone(response.data["data"]["phone_number"])
        self.assertEqual(response.data["data"]["number_assignment_status"], "pending")
        self.assertEqual(response.data["data"]["provider"], "sentdm")
        self.assertFalse(response.data["data"]["sms_rcs_active"])
        self.assertIsNone(response.data["data"]["qr_payload"])
        self.assertIsNone(response.data["data"]["qr_code_base64"])

    def test_returns_assigned_chesera_number_from_sentdm_profile(self):
        SentDMProfile.objects.create(
            user=self.user,
            organization=self.organization,
            profile_id="profile_number_assigned",
            name="Number Sender",
            status=SentDMProfileStatus.APPROVED,
            phone_number="+15559990000",
        )

        response = self.call_endpoint()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["data"]["assigned"])
        self.assertEqual(response.data["data"]["phone_number"], "+15559990000")
        self.assertEqual(response.data["data"]["number_assignment_status"], "assigned")
        self.assertEqual(response.data["data"]["profile_id"], "profile_number_assigned")
        self.assertEqual(response.data["data"]["profile_status"], SentDMProfileStatus.APPROVED)
        self.assertTrue(response.data["data"]["sms_rcs_active"])
        self.assertEqual(response.data["data"]["qr_payload"], "sms:+15559990000")
        self.assertTrue(response.data["data"]["qr_code_base64"].startswith("data:image/png;base64,"))
        self.assertEqual(response["Cache-Control"], "private, max-age=3600")

class CurrentUserPlanAndProgressAPIViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create(phone_number="+15559990001", email="progress@example.com")
        self.organization = Organization.objects.create(
            owner=self.user,
            name="Progress Realty",
            sentdm_expected_daily_volume=0,
        )

    def complete_sentdm_compliance(self):
        self.organization.sentdm_legal_name = "Progress Realty LLC"
        self.organization.sentdm_tax_id = "12-3456789"
        self.organization.sentdm_tax_id_type = "EIN"
        self.organization.sentdm_entity_type = "PRIVATE_PROFIT"
        self.organization.sentdm_brand_street = "123 Main Street"
        self.organization.sentdm_brand_city = "Austin"
        self.organization.sentdm_brand_state = "TX"
        self.organization.sentdm_brand_postal_code = "78701"
        self.organization.sentdm_vertical = "REAL_ESTATE"
        self.organization.sentdm_authorized_rep_name = "Progress Agent"
        self.organization.sentdm_authorized_rep_title = "Owner"
        self.organization.sentdm_authorized_rep_email = "owner@progressrealty.example"
        self.organization.sentdm_authorized_rep_phone = "+15559990001"
        self.organization.sentdm_support_email = "support@progressrealty.example"
        self.organization.sentdm_support_phone = "+15559990002"
        self.organization.sentdm_privacy_policy_url = "https://progressrealty.example/privacy"
        self.organization.sentdm_terms_url = "https://progressrealty.example/terms"
        self.organization.sentdm_opt_in_url = "https://progressrealty.example/contact"
        self.organization.sentdm_opt_in_description = "Leads submit the website contact form and agree to receive replies about their inquiry."
        self.organization.sentdm_opt_in_method = "subscriber_initiated"
        self.organization.sentdm_sms_disclaimer_text = "Progress Realty: Message and data rates may apply. Message frequency varies. Reply HELP for help or STOP to opt out."
        self.organization.sentdm_privacy_policy_no_mobile_sharing = True
        self.organization.sentdm_messaging_use_case = "Customer care replies for opted-in real estate leads."
        self.organization.sentdm_messaging_use_case_us = "CUSTOMER_CARE"
        self.organization.sentdm_sample_message_1 = "Hi Alex! This is the assistant for Progress Realty. Thanks for reaching out about your home search. Reply STOP to opt out."
        self.organization.sentdm_sample_message_2 = "Progress Realty: We received your property question and can help with next steps. Reply STOP to opt out."
        self.organization.sentdm_sample_message_3 = "Progress Realty: Thanks for your message about a showing. Reply STOP to opt out."
        self.organization.sentdm_opt_in_confirmation_message = "Progress Realty: Thanks for opting in. Reply STOP to opt out."
        self.organization.sentdm_opt_out_confirmation_message = "Progress Realty: You have been unsubscribed and will no longer receive messages."
        self.organization.sentdm_help_response_message = "Progress Realty: Contact support@progressrealty.example for help. Reply STOP to opt out."
        self.organization.sentdm_expected_daily_volume = 25
        self.organization.save()

    def test_returns_iap_and_sentdm_progress_without_twilio_requirements(self):
        UserSubscription.objects.create(
            user=self.user,
            organization=self.organization,
            product_id="chesera.monthly",
            plan_type="monthly",
            medium="apple",
            transaction_id="txn_progress",
            is_subscription_active=True,
            verified_at=timezone.now(),
            start_date=timezone.now(),
            expiry_date=timezone.now() + timedelta(days=30),
            expires_at=timezone.now() + timedelta(days=30),
        )
        request = self.factory.get("/api/v1/me/plan-and-progress/")
        force_authenticate(request, user=self.user)

        response = CurrentUserPlanAndProgressAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["data"]["has_active_subscription"])
        self.assertEqual(response.data["data"]["plan_type"], "monthly")
        self.assertEqual(response.data["data"]["organization"]["sentdm_expected_daily_volume"], 0)
        step_titles = [step["title"] for step in response.data["data"]["progress"]["steps"]]
        self.assertIn("Sent.dm Sender Profile Created", step_titles)
        self.assertIn("10DLC Campaign Submitted", step_titles)

    def test_free_user_gets_dashboard_only_activation_status(self):
        request = self.factory.get("/api/v1/me/plan-and-progress/")
        force_authenticate(request, user=self.user)

        response = CurrentUserPlanAndProgressAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["data"]["has_active_subscription"])
        self.assertEqual(response.data["data"]["messaging_activation"]["status"], "subscription_required")
        self.assertEqual(
            response.data["data"]["messaging_activation"]["message"],
            "Messaging activates after a paid subscription is active.",
        )
        self.assertFalse(response.data["data"]["messaging_activation"]["sms_rcs"]["active"])
        self.assertEqual(response.data["data"]["whatsapp"]["status"], "not_connected")

    def test_paid_user_with_profile_but_no_number_gets_inventory_delay_message(self):
        UserSubscription.objects.create(
            user=self.user,
            organization=self.organization,
            product_id="chesera.monthly",
            plan_type="monthly",
            medium="apple",
            transaction_id="txn_progress_pending_number",
            is_subscription_active=True,
            verified_at=timezone.now(),
            start_date=timezone.now(),
            expiry_date=timezone.now() + timedelta(days=30),
            expires_at=timezone.now() + timedelta(days=30),
        )
        self.complete_sentdm_compliance()
        SentDMProfile.objects.create(
            user=self.user,
            organization=self.organization,
            profile_id="profile_progress_pending_number",
            name="Progress Sender Pending Number",
            status=SentDMProfileStatus.PROCESSING,
            phone_number="",
        )
        request = self.factory.get("/api/v1/me/plan-and-progress/")
        force_authenticate(request, user=self.user)

        response = CurrentUserPlanAndProgressAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["number_assignment_status"], "pending")
        self.assertEqual(response.data["data"]["sentdm_number"]["status"], "pending")
        self.assertEqual(response.data["data"]["sentdm_number"]["number_assignment_status"], "pending")
        self.assertEqual(
            response.data["data"]["sentdm_number"]["message"],
            "Messaging activation is in progress. Number assignment may take additional time if local inventory is unavailable.",
        )
        self.assertEqual(
            response.data["data"]["messaging_activation"]["sms_rcs"]["number_assignment_status"],
            "pending",
        )

    def test_paid_user_with_active_sentdm_sms_and_optional_whatsapp_not_connected(self):
        UserSubscription.objects.create(
            user=self.user,
            organization=self.organization,
            product_id="chesera.monthly",
            plan_type="monthly",
            medium="apple",
            transaction_id="txn_progress_active",
            is_subscription_active=True,
            verified_at=timezone.now(),
            start_date=timezone.now(),
            expiry_date=timezone.now() + timedelta(days=30),
            expires_at=timezone.now() + timedelta(days=30),
        )
        profile = SentDMProfile.objects.create(
            user=self.user,
            organization=self.organization,
            profile_id="profile_progress_active",
            name="Progress Sender",
            status=SentDMProfileStatus.APPROVED,
            phone_number="+15559990000",
            whatsapp_connection_source=SentDMWhatsAppConnectionSource.INHERITED,
            whatsapp_connection_status=SentDMWhatsAppConnectionStatus.NOT_CONNECTED,
        )
        self.organization.sentdm_legal_name = "Progress Realty LLC"
        self.organization.sentdm_tax_id = "12-3456789"
        self.organization.sentdm_vertical = "REAL_ESTATE"
        self.organization.sentdm_tax_id_type = "EIN"
        self.organization.sentdm_entity_type = "PRIVATE_PROFIT"
        self.organization.sentdm_brand_street = "123 Main Street"
        self.organization.sentdm_brand_city = "Austin"
        self.organization.sentdm_brand_state = "TX"
        self.organization.sentdm_brand_postal_code = "78701"
        self.organization.sentdm_authorized_rep_name = "Progress Agent"
        self.organization.sentdm_authorized_rep_title = "Owner"
        self.organization.sentdm_authorized_rep_email = "owner@progressrealty.example"
        self.organization.sentdm_authorized_rep_phone = "+15559990001"
        self.organization.sentdm_support_email = "support@progressrealty.example"
        self.organization.sentdm_support_phone = "+15559990002"
        self.organization.sentdm_privacy_policy_url = "https://progressrealty.example/privacy"
        self.organization.sentdm_terms_url = "https://progressrealty.example/terms"
        self.organization.sentdm_opt_in_url = "https://progressrealty.example/contact"
        self.organization.sentdm_opt_in_description = "Leads submit the website contact form and agree to receive replies about their inquiry."
        self.organization.sentdm_messaging_use_case = "Customer care replies for opted-in real estate leads."
        self.organization.sentdm_opt_in_method = "subscriber_initiated"
        self.organization.sentdm_sms_disclaimer_text = "Progress Realty: Message and data rates may apply. Message frequency varies. Reply HELP for help or STOP to opt out."
        self.organization.sentdm_privacy_policy_no_mobile_sharing = True
        self.organization.sentdm_messaging_use_case_us = "CUSTOMER_CARE"
        self.organization.sentdm_sample_message_1 = "Hi Alex! This is the assistant for Progress Realty. Thanks for reaching out about your home search. Reply STOP to opt out."
        self.organization.sentdm_sample_message_2 = "Progress Realty: We received your property question and can help with next steps. Reply STOP to opt out."
        self.organization.sentdm_sample_message_3 = "Progress Realty: Thanks for your message about a showing. Reply STOP to opt out."
        self.organization.sentdm_opt_in_confirmation_message = "Progress Realty: Thanks for opting in. Reply STOP to opt out."
        self.organization.sentdm_opt_out_confirmation_message = "Progress Realty: You have been unsubscribed and will no longer receive messages."
        self.organization.sentdm_help_response_message = "Progress Realty: Contact support@progressrealty.example for help. Reply STOP to opt out."
        self.organization.sentdm_expected_daily_volume = 25
        self.organization.save()
        SentDMCampaign.objects.create(
            profile=profile,
            organization=self.organization,
            campaign_id="campaign_progress_active",
            name="Progress Campaign",
            status=SentDMCampaignStatus.ACTIVE,
            submitted_to_tcr=True,
        )
        request = self.factory.get("/api/v1/me/plan-and-progress/")
        force_authenticate(request, user=self.user)

        response = CurrentUserPlanAndProgressAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["messaging_activation"]["status"], "active")
        self.assertEqual(response.data["data"]["messaging_activation"]["message"], "Messaging active.")
        self.assertEqual(response.data["data"]["number_assignment_status"], "assigned")
        self.assertEqual(response.data["data"]["messaging_activation"]["sms_rcs"]["number_assignment_status"], "assigned")
        self.assertTrue(response.data["data"]["sentdm_number"]["assigned"])
        self.assertEqual(response.data["data"]["sentdm_number"]["phone_number"], "+15559990000")
        self.assertEqual(response.data["data"]["whatsapp"]["source"], "inherited")
        self.assertFalse(response.data["data"]["whatsapp"]["active"])
        self.assertEqual(response.data["data"]["sentdm_profile"]["is_agent_whatsapp_active"], False)


class AdminUserManagementAPIViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin = User.objects.create(
            phone_number="+15550000000",
            email="admin@example.com",
            full_name="Admin User",
            is_staff=True,
        )
        self.user = User.objects.create(
            phone_number="+15550000001",
            email="agent@example.com",
            full_name="Agent One",
            status=Status.ACTIVE,
        )
        self.blocked_user = User.objects.create(
            phone_number="+15550000002",
            email="blocked@example.com",
            full_name="Blocked Agent",
            status=Status.INACTIVE,
        )
        self.organization = Organization.objects.create(
            owner=self.user,
            name="Agent One Realty",
            email="team@agentone.example",
        )
        self.business_type = BusinessType.objects.create(name="Real Estate", slug="real-estate")
        self.organization.business_type = self.business_type
        self.organization.save(update_fields=["business_type", "updated_at"])
        self.user.last_activity_at = timezone.now() - timedelta(hours=2)
        self.user.save(update_fields=["last_activity_at", "updated_at"])
        self.store_product = StoreProduct.objects.create(
            code="test_pro_monthly",
            kind="subscription",
            reference_price_usd="99.00",
        )
        UserSubscription.objects.create(
            user=self.user,
            organization=self.organization,
            product_id="chesera.pro",
            plan_type="pro",
            medium="apple",
            transaction_id="txn-admin-user-list",
            is_subscription_active=True,
            store_product=self.store_product,
            entitlement_state="active",
            verified_at=timezone.now(),
            expiry_date=timezone.now() + timedelta(days=30),
        )
        Lead.objects.create(
            organization=self.organization,
            contact_number="+15551112222",
            full_name="Lead One",
        )
        profile = SentDMProfile.objects.create(
            user=self.user,
            organization=self.organization,
            profile_id="profile_admin_user_list",
            name="Admin User List Profile",
            phone_number="+15559990000",
        )
        SentDMMessage.objects.create(
            organization=self.organization,
            profile=profile,
            sent_message_id="msg_admin_user_list",
            direction=SentDMMessageDirection.OUTBOUND,
            to_number="+15551112222",
            body="Hello",
        )

    def test_admin_user_list_returns_summary_paginated_rows_and_counts(self):
        request = self.factory.get("/api/v1/admin/users/?page_size=10")
        force_authenticate(request, user=self.admin)

        response = AdminUserListAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["summary"]["total_users"], 2)
        self.assertEqual(response.data["data"]["summary"]["total_active"], 1)
        self.assertEqual(response.data["data"]["summary"]["total_blocked"], 1)
        self.assertEqual(response.data["data"]["count"], 2)
        self.assertEqual(len(response.data["data"]["results"]), 2)
        rows_by_id = {row["user_id"]: row for row in response.data["data"]["results"]}
        row = rows_by_id[self.user.id]
        self.assertEqual(row["business_name"], "Agent One Realty")
        self.assertEqual(row["messages_sent_count"], 1)
        self.assertEqual(row["leads_count"], 1)
        self.assertEqual(row["plan"], "pro")

    def test_admin_user_list_filters_search_and_active_status(self):
        request = self.factory.get("/api/v1/admin/users/?search=Agent One Realty&is_active=true")
        force_authenticate(request, user=self.admin)

        response = AdminUserListAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["count"], 1)
        self.assertEqual(response.data["data"]["results"][0]["user_id"], self.user.id)

    def test_admin_user_detail_returns_subscription_and_organization(self):
        request = self.factory.get(f"/api/v1/admin/users/{self.user.id}/")
        force_authenticate(request, user=self.admin)

        response = AdminUserDetailAPIView.as_view()(request, user_id=self.user.id)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["organization"]["name"], "Agent One Realty")
        self.assertEqual(response.data["data"]["business_type"], "Real Estate")
        self.assertEqual(response.data["data"]["chesera_number"], "+15559990000")
        self.assertEqual(response.data["data"]["last_active"], "2h ago")
        self.assertGreaterEqual(response.data["data"]["days_active"], 0)
        self.assertEqual(response.data["data"]["response_rate"], 0.0)
        self.assertEqual(response.data["data"]["subscription"]["plan"], "pro")
        self.assertEqual(response.data["data"]["subscription"]["price"], "$99.00/month")
        self.assertEqual(response.data["data"]["messages_sent_count"], 1)

    def test_admin_can_toggle_user_active_status(self):
        request = self.factory.patch(
            f"/api/v1/admin/users/{self.user.id}/",
            {"is_active": False},
            format="json",
        )
        force_authenticate(request, user=self.admin)

        response = AdminUserDetailAPIView.as_view()(request, user_id=self.user.id)

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.status, Status.INACTIVE)
        self.assertFalse(response.data["data"]["is_active"])

    def test_admin_can_delete_user(self):
        request = self.factory.delete(f"/api/v1/admin/users/{self.blocked_user.id}/")
        force_authenticate(request, user=self.admin)

        response = AdminUserDetailAPIView.as_view()(request, user_id=self.blocked_user.id)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(id=self.blocked_user.id).exists())

    def test_admin_can_export_users_csv_with_selected_columns_and_delimiter(self):
        request = self.factory.get(
            "/api/v1/admin/users/export/?delimiter=semicolon&columns=user_id,business_name,business_type,chesera_number"
        )
        force_authenticate(request, user=self.admin)

        response = AdminUserExportCSVAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn("chesera-users.csv", response["Content-Disposition"])
        content = response.content.decode()
        self.assertIn("User ID;Business Name;Business Type;Chesera Number", content)
        self.assertIn("Agent One Realty;Real Estate;+15559990000", content)
