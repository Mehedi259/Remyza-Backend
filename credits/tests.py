from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from accounts.models import User
from credits.choices import CreditBucketSource, EnforcementMode, UsageType
from credits.models import CreditSettings
from credits.services.pricing import sms_segments
from credits.services.trial import grant_starter_credits
from credits.services.wallet import (
    InsufficientCredits,
    get_credit_account,
    grant_credits,
    release_reservation,
    reserve_credits,
    settle_reservation,
)
from credits.views import BillingCatalogAPIView, BillingWalletAPIView
from subscription.models import BillingPlan, StoreProduct
from subscription.models import UserSubscription


class CreditPricingTests(TestCase):
    def test_shared_sms_segmentation_vectors(self):
        self.assertEqual(sms_segments(""), {"encoding": "GSM-7", "units": 0, "segments": 0})
        self.assertEqual(sms_segments("Hello"), {"encoding": "GSM-7", "units": 5, "segments": 1})
        self.assertEqual(sms_segments("a" * 306)["segments"], 2)
        self.assertEqual(sms_segments("a" * 307)["segments"], 3)
        self.assertEqual(sms_segments("\u20ac" * 80), {"encoding": "GSM-7", "units": 160, "segments": 1})
        self.assertEqual(sms_segments("\u20ac" * 81)["segments"], 2)
        self.assertEqual(sms_segments("\U0001f600" * 35), {"encoding": "UCS-2", "units": 70, "segments": 1})
        self.assertEqual(sms_segments("\U0001f600" * 36)["segments"], 2)
        self.assertEqual(sms_segments("a" * 161, "fixed_160")["segments"], 2)

    def test_gsm_and_unicode_segmentation(self):
        self.assertEqual(sms_segments("a" * 160)["segments"], 1)
        self.assertEqual(sms_segments("a" * 161)["segments"], 2)
        self.assertEqual(sms_segments("你" * 70)["segments"], 1)
        self.assertEqual(sms_segments("你" * 71)["segments"], 2)


class CreditWalletTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(phone_number="+15550101010", email="wallet@example.com", is_phone_verified=True)
        self.account = get_credit_account(self.user)
        settings_obj = CreditSettings.get_solo()
        settings_obj.enforcement_mode = EnforcementMode.ENFORCE
        settings_obj.save()

    def test_subscription_credits_are_spent_before_topups(self):
        subscription = grant_credits(
            self.account,
            CreditBucketSource.SUBSCRIPTION,
            5,
            key="grant:sub:test:1",
            expires_at=timezone.now() + timedelta(days=30),
        )
        topup = grant_credits(self.account, CreditBucketSource.TOPUP, 5, key="grant:pack:test:1")
        reservation = reserve_credits(
            self.account,
            6,
            key="send:test:1",
            usage_type=UsageType.SMS_OUTBOUND,
            units=6,
            unit_rate=1,
        )
        settle_reservation(reservation)
        subscription_bucket = subscription.lines.get().bucket
        topup_bucket = topup.lines.get().bucket
        subscription_bucket.refresh_from_db()
        topup_bucket.refresh_from_db()
        self.assertEqual(subscription_bucket.remaining, 0)
        self.assertEqual(topup_bucket.remaining, 4)

    def test_release_restores_the_same_bucket(self):
        grant = grant_credits(self.account, CreditBucketSource.TRIAL, 3, key="trial:test")
        reservation = reserve_credits(self.account, 2, key="send:test:release")
        release_reservation(reservation)
        bucket = grant.lines.get().bucket
        bucket.refresh_from_db()
        self.assertEqual(bucket.remaining, 3)

    def test_insufficient_credits_never_makes_balance_negative(self):
        grant_credits(self.account, CreditBucketSource.TRIAL, 1, key="trial:test:small")
        with self.assertRaises(InsufficientCredits):
            reserve_credits(self.account, 2, key="send:test:too-much")
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, 1)

    def test_shadow_mode_logs_without_debiting(self):
        settings_obj = CreditSettings.get_solo()
        settings_obj.enforcement_mode = EnforcementMode.SHADOW
        settings_obj.save()
        grant = grant_credits(self.account, CreditBucketSource.TRIAL, 2, key="trial:test:shadow")
        txn = reserve_credits(self.account, 5, key="send:test:shadow")
        self.assertEqual(txn.amount, 0)
        self.assertTrue(txn.metadata["shadow"])
        bucket = grant.lines.get().bucket
        bucket.refresh_from_db()
        self.assertEqual(bucket.remaining, 2)


class StarterCreditAndBillingAPITests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create(phone_number="+15550101011", email="starter@example.com", is_phone_verified=True)

    def test_signup_starter_credits_are_off_by_default(self):
        self.assertIsNone(grant_starter_credits(self.user))
        self.assertEqual(get_credit_account(self.user).buckets.count(), 0)

    def test_starter_credits_are_idempotent_when_enabled(self):
        settings_obj = CreditSettings.get_solo()
        settings_obj.signup_starter_credits_enabled = True
        settings_obj.save()
        first = grant_starter_credits(self.user)
        second = grant_starter_credits(self.user)
        self.assertIsNotNone(first)
        self.assertIsNone(second)
        self.assertEqual(get_credit_account(self.user).buckets.count(), 1)

    def test_catalog_and_wallet_return_lead_contract(self):
        catalog_request = self.factory.get("/api/v1/billing/catalog/")
        force_authenticate(catalog_request, user=self.user)
        catalog_response = BillingCatalogAPIView.as_view()(catalog_request)
        self.assertEqual(catalog_response.status_code, 200)
        data = catalog_response.data["data"]
        self.assertEqual(data["unit"], "lead")
        self.assertEqual(data["plan"]["code"], "chesera_pro")
        self.assertEqual(data["plan"]["monthly_credits"], 500)
        self.assertEqual(data["plan"]["features"], ["500 leads every month", "1 phone number", "All features"])
        self.assertEqual(data["plan"]["product"]["google_trial_offer_id"], "free-trial-7d")
        self.assertFalse(data["plan"]["setup_fee"]["enabled"])
        self.assertEqual(
            [(p["code"], p["credits"], p["reference_price_usd"]) for p in data["credit_packs"]],
            [("leads_100", 100, "29.00"), ("leads_500", 500, "99.00"), ("leads_1000", 1000, "179.00")],
        )
        self.assertEqual(data["trial"], {"enabled": True, "credits": 50, "days": 7, "includes_number": False})
        self.assertFalse(data["rollover"]["enabled"])
        self.assertEqual(data["credit_costs"]["sms_outbound_per_segment"], 0)
        self.assertEqual(data["credit_costs"]["sms_inbound_per_message"], 0)
        self.assertFalse(StoreProduct.objects.get(code="pro_setup_fee").is_active)

        wallet_request = self.factory.get("/api/v1/billing/wallet/")
        force_authenticate(wallet_request, user=self.user)
        wallet = BillingWalletAPIView.as_view()(wallet_request).data["data"]
        self.assertEqual(wallet["balance"], 0)
        self.assertEqual(wallet["leads_counted_this_period"], 0)
        self.assertFalse(wallet["trial"]["active"])
        self.assertFalse(wallet["subscription"]["is_trial"])


class SubscriptionPriceLockTests(TestCase):
    def test_existing_subscription_keeps_locked_price_and_credits_after_plan_edit(self):
        user = User.objects.create(phone_number="+15550101999", email="locked@example.com")
        plan = BillingPlan.objects.get(code="chesera_pro")
        product = StoreProduct.objects.get(code="chesera_pro_monthly")
        subscription = UserSubscription.objects.create(
            user=user,
            store_product=product,
            product_id=product.apple_product_id,
            medium="apple",
            transaction_id="locked-price-test",
            verified_at=timezone.now(),
            entitlement_state="active",
            current_period_end=timezone.now() + timedelta(days=30),
            is_subscription_active=True,
            locked_price="99.00",
            locked_currency="USD",
            locked_monthly_credits=1000,
            locked_number_limit=1,
            locked_features=list(plan.features),
        )
        plan.reference_price_usd = "129.00"
        plan.monthly_credits = 800
        plan.save()
        subscription.refresh_from_db()
        self.assertEqual(str(subscription.locked_price), "99.00")
        self.assertEqual(subscription.locked_monthly_credits, 1000)
        self.assertEqual(subscription.locked_number_limit, 1)



class WalletDemoAvailabilityTests(TestCase):
    def test_demo_is_not_advertised_until_demo_endpoints_exist(self):
        from rest_framework.test import APIClient

        from accounts.models import User

        user = User.objects.create(phone_number="+15550007771")
        client = APIClient()
        client.force_authenticate(user)

        response = client.get("/api/v1/billing/wallet/")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertIs(response.json()["data"]["trial"]["demo_available"], False)


class LeadCountingTests(TestCase):
    def setUp(self):
        from crm.models import Lead  # noqa: F401

        self.user = User.objects.create(phone_number="+15550102020", email="leads@example.com", is_phone_verified=True)
        self.account = get_credit_account(self.user)
        settings_obj = CreditSettings.get_solo()
        settings_obj.enforcement_mode = EnforcementMode.ENFORCE
        settings_obj.save()

    def _period(self):
        from credits.services.wallet import current_lead_period

        return current_lead_period(self.user)[0]

    def test_same_person_counts_once_per_period(self):
        from credits.services.wallet import charge_lead, leads_counted_in_period

        grant_credits(self.account, CreditBucketSource.SUBSCRIPTION, 500, key="grant:sub:lead:1",
                      expires_at=timezone.now() + timedelta(days=30))
        period = self._period()
        for _ in range(5):
            covered, _ = charge_lead(self.account, "+15557770001", period_key=period)
            self.assertTrue(covered)
        covered, _ = charge_lead(self.account, "+15557770002", period_key=period)
        self.assertTrue(covered)
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, 498)
        self.assertEqual(leads_counted_in_period(self.account, period), 2)
        # A new billing period counts the same person again.
        charge_lead(self.account, "+15557770001", period_key="p-next")
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, 497)

    def test_monthly_leads_are_used_before_extra_leads(self):
        from credits.services.wallet import charge_lead

        monthly = grant_credits(self.account, CreditBucketSource.SUBSCRIPTION, 1, key="grant:sub:lead:2",
                                expires_at=timezone.now() + timedelta(days=30))
        extra = grant_credits(self.account, CreditBucketSource.TOPUP, 100, key="grant:pack:lead:2")
        period = self._period()
        charge_lead(self.account, "+15557770003", period_key=period)
        charge_lead(self.account, "+15557770004", period_key=period)
        monthly_bucket = monthly.lines.get().bucket
        extra_bucket = extra.lines.get().bucket
        monthly_bucket.refresh_from_db()
        extra_bucket.refresh_from_db()
        self.assertEqual(monthly_bucket.remaining, 0)
        self.assertEqual(extra_bucket.remaining, 99)
        self.assertIsNone(extra_bucket.expires_at)

    def test_new_person_is_not_covered_when_out_of_leads_but_counted_later(self):
        from credits.services.wallet import charge_lead

        period = self._period()
        grant_credits(self.account, CreditBucketSource.SUBSCRIPTION, 1, key="grant:sub:lead:3",
                      expires_at=timezone.now() + timedelta(days=30))
        self.assertTrue(charge_lead(self.account, "+15557770005", period_key=period)[0])
        self.assertFalse(charge_lead(self.account, "+15557770006", period_key=period)[0])
        # Already-counted person keeps working.
        self.assertTrue(charge_lead(self.account, "+15557770005", period_key=period)[0])
        grant_credits(self.account, CreditBucketSource.TOPUP, 100, key="grant:pack:lead:3")
        self.assertTrue(charge_lead(self.account, "+15557770006", period_key=period)[0])
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, 99)

    def test_shadow_mode_covers_without_debiting(self):
        from credits.services.wallet import charge_lead

        settings_obj = CreditSettings.get_solo()
        settings_obj.enforcement_mode = EnforcementMode.SHADOW
        settings_obj.save()
        covered, txn = charge_lead(self.account, "+15557770007", period_key=self._period())
        self.assertTrue(covered)
        self.assertEqual(txn.amount, 0)

    def test_outbound_messages_cost_nothing(self):
        from credits.services.pricing import estimate_message_cost

        self.assertEqual(estimate_message_cost(text="a" * 400, channel="sms")["credits"], 0)
        reserve_credits(self.account, 0, key="send:free:1")
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, 0)

    def test_ai_reply_is_skipped_for_uncovered_lead(self):
        from types import SimpleNamespace

        from sentdm.services import send_ai_reply_for_inbound

        lead = SimpleNamespace(is_opted_out=False, ai_enabled=True)
        conversation = SimpleNamespace(ai_enabled=True)
        result = send_ai_reply_for_inbound(object(), lead, conversation, "sms", lead_covered=False)
        self.assertEqual(result, {"sent": False, "reason": "lead_limit_reached"})
