import hmac
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from rest_framework.exceptions import APIException

from sentdm.client import SentDMClient, SentDMClientError


logger = logging.getLogger(__name__)


class OTPDeliveryError(APIException):
    status_code = 503
    default_detail = "We could not deliver the verification code. Please try again shortly."
    default_code = "otp_delivery_failed"


def send_registration_otp_sms(*, phone_number, otp, otp_id):
    profile_id = str(getattr(settings, "SENTDM_SYSTEM_PROFILE_ID", "") or "").strip()
    template_id = str(getattr(settings, "SENTDM_OTP_TEMPLATE_ID", "") or "").strip()
    template_name = str(getattr(settings, "SENTDM_OTP_TEMPLATE_NAME", "") or "").strip()
    # Live OTPs go out from the Sent.dm organization itself: it owns the approved
    # number, campaign and OTP template, which the system profile does not have.
    otp_live = bool(getattr(settings, "SENTDM_OTP_LIVE_ENABLED", False))
    admin_fallback_enabled = bool(
        getattr(settings, "REGISTRATION_OTP_ADMIN_FALLBACK_ENABLED", False)
    )

    def preserve_for_admin_testing(reason):
        if not admin_fallback_enabled:
            raise OTPDeliveryError(reason)
        logger.warning(
            "Registration OTP %s was not delivered by Sent.dm and was preserved "
            "for authorized Django-admin testing: %s",
            otp_id,
            reason,
        )
        return {
            "delivered": False,
            "admin_fallback": True,
            "reason": reason,
        }

    if not profile_id and not otp_live:
        return preserve_for_admin_testing(
            "Signup SMS is temporarily unavailable because the system Sender Profile is not configured."
        )
    if not template_id and not template_name:
        return preserve_for_admin_testing(
            "Signup SMS is temporarily unavailable because the OTP template is not configured."
        )

    try:
        result = SentDMClient().send_template_message(
            to=phone_number,
            template_id=template_id or None,
            template_name=None if template_id else template_name,
            parameters={"code": otp},
            profile_id=None if otp_live else profile_id,
            channels=["sms"],
            idempotency_key=f"chesera-registration-otp-{otp_id}",
            sandbox=False if otp_live else None,
        )
    except (SentDMClientError, ValueError) as exc:
        logger.exception("Sent.dm registration OTP delivery failed for OTP id %s", otp_id)
        if admin_fallback_enabled:
            return preserve_for_admin_testing(str(OTPDeliveryError.default_detail))
        raise OTPDeliveryError() from exc

    data = result.get("data") if isinstance(result, dict) else None
    recipients = (data or {}).get("recipients") or [{}]
    logger.info(
        "Registration OTP %s accepted by Sent.dm (live=%s, message_id=%s)",
        otp_id,
        otp_live,
        recipients[0].get("message_id"),
    )
    return result


def app_review_login_code(email):
    """Return the fixed store-review OTP for the configured review email, else None."""
    review_email = getattr(settings, "APP_REVIEW_LOGIN_EMAIL", "") or ""
    review_otp = getattr(settings, "APP_REVIEW_LOGIN_OTP", "") or ""
    if not review_email or not (len(review_otp) == 6 and review_otp.isdigit()):
        return None
    if not hmac.compare_digest((email or "").strip().lower(), review_email):
        return None
    return review_otp


def send_login_otp_email(*, email, otp):
    _send_client_otp_email(email=email, otp=otp, kind="login", heading="Chesera login verification", action="sign in")


def send_registration_otp_email(*, email, otp):
    _send_client_otp_email(
        email=email, otp=otp, kind="verification", heading="Verify your email", action="finish creating your account"
    )


def _send_client_otp_email(*, email, otp, kind, heading, action):
    subject = f"Your Chesera {kind} code"
    text_body = (
        f"Your Chesera {kind} code is {otp}. It expires in 5 minutes. "
        "Do not share this code. If you did not request it, you can ignore this email."
    )
    html_body = f"""
        <div style="font-family:Arial,sans-serif;max-width:560px;margin:auto;color:#172033">
          <h2 style="margin-bottom:8px">{heading}</h2>
          <p>Use this one-time code to {action}:</p>
          <p style="font-size:30px;font-weight:700;letter-spacing:6px;margin:24px 0">{otp}</p>
          <p>This code expires in 5 minutes. Do not share it with anyone.</p>
          <p style="color:#64748b">If you did not request this code, you can safely ignore this email.</p>
        </div>
    """

    try:
        message = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[email],
        )
        message.attach_alternative(html_body, "text/html")
        sent_count = message.send(fail_silently=False)
        if sent_count != 1:
            raise RuntimeError("Email backend did not confirm delivery acceptance.")
    except Exception as exc:
        logger.exception("Client %s OTP email delivery failed", kind)
        raise OTPDeliveryError() from exc


def send_password_reset_otp_email(*, email, otp):
    subject = "Reset your Chesera password"
    text_body = (
        f"Your Chesera password reset code is {otp}. It expires in 5 minutes. "
        "Do not share this code. If you did not request a password reset, ignore this email."
    )
    html_body = f"""
        <div style="font-family:Arial,sans-serif;max-width:560px;margin:auto;color:#172033">
          <h2 style="margin-bottom:8px">Reset your Chesera password</h2>
          <p>Use this one-time code to continue:</p>
          <p style="font-size:30px;font-weight:700;letter-spacing:6px;margin:24px 0">{otp}</p>
          <p>This code expires in 5 minutes. Do not share it with anyone.</p>
          <p style="color:#64748b">If you did not request this, you can safely ignore this email.</p>
        </div>
    """
    try:
        message = EmailMultiAlternatives(subject=subject, body=text_body, from_email=settings.DEFAULT_FROM_EMAIL, to=[email])
        message.attach_alternative(html_body, "text/html")
        if message.send(fail_silently=False) != 1:
            raise RuntimeError("Email backend did not confirm delivery acceptance.")
    except Exception as exc:
        logger.exception("Password reset OTP email delivery failed")
        raise OTPDeliveryError() from exc
