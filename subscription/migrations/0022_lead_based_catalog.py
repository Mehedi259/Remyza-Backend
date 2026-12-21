from decimal import Decimal

from django.db import migrations


def lead_catalog(apps, schema_editor):
    BillingPlan = apps.get_model("subscription", "BillingPlan")
    StoreProduct = apps.get_model("subscription", "StoreProduct")
    CreditSettings = apps.get_model("credits", "CreditSettings")

    plan, _ = BillingPlan.objects.update_or_create(
        code="chesera_pro",
        defaults={
            "name": "Chesera Pro",
            "description": "One plan with everything included.",
            "monthly_credits": 500,
            "dedicated_numbers": 1,
            "features": ["500 leads every month", "1 phone number", "All features"],
            "reference_price_usd": Decimal("99.00"),
            "setup_fee_enabled": False,
            "free_setup_badge_enabled": False,
            "is_active": True,
            "sort_order": 0,
        },
    )
    StoreProduct.objects.update_or_create(
        code="chesera_pro_monthly",
        defaults={
            "kind": "subscription", "plan": plan,
            "apple_product_id": "chesera_pro_monthly", "google_product_id": "chesera_pro_monthly",
            "google_base_plan_id": "monthly", "google_trial_offer_id": "free-trial-7d",
            "credits": 0, "reference_price_usd": Decimal("99.00"), "is_active": True, "sort_order": 0,
        },
    )
    StoreProduct.objects.filter(code__in=["credits_250", "credits_1000", "credits_5000"]).update(is_active=False)
    for code, leads, price, order in (
        ("leads_100", 100, "29.00", 10),
        ("leads_500", 500, "99.00", 20),
        ("leads_1000", 1000, "179.00", 30),
    ):
        StoreProduct.objects.update_or_create(
            code=code,
            defaults={
                "kind": "credit_pack", "plan": None,
                "apple_product_id": code, "google_product_id": code, "google_base_plan_id": "",
                "credits": leads, "reference_price_usd": Decimal(price), "badge_text": "",
                "is_active": True, "sort_order": order,
            },
        )
    StoreProduct.objects.update_or_create(
        code="pro_setup_fee",
        defaults={
            "kind": "setup_fee", "plan": plan,
            "apple_product_id": "pro_setup_fee", "google_product_id": "pro_setup_fee",
            "credits": 0, "reference_price_usd": Decimal("99.00"), "is_active": False, "sort_order": 40,
        },
    )

    settings_obj, _ = CreditSettings.objects.get_or_create(pk=1)
    settings_obj.trial_enabled = True
    settings_obj.trial_credits = 50
    settings_obj.trial_days = 7
    settings_obj.trial_credit_expiry_days = None
    settings_obj.signup_starter_credits_enabled = False
    settings_obj.rollover_enabled = False
    # Messages no longer cost anything: a lead is counted once per person per billing period.
    for field in (
        "sms_outbound_per_segment", "sms_inbound_per_message", "mms_outbound", "mms_inbound",
        "whatsapp_inbound_conversation", "whatsapp_outbound_conversation", "email_outbound", "email_inbound",
    ):
        setattr(settings_obj, field, 0)
    settings_obj.save()


class Migration(migrations.Migration):
    dependencies = [
        ("subscription", "0021_storeproduct_google_trial_offer_id_and_more"),
        ("credits", "0003_creditsettings_lead_definition_text_and_more"),
    ]
    operations = [migrations.RunPython(lead_catalog, migrations.RunPython.noop)]
