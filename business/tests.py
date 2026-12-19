from django.test import TestCase

from accounts.models import User
from business.models import BusinessSetting, Organization
from business.serializers import OrganizationSerializer, UpdateBusinessSettingSerializer


class OrganizationWhatsAppConfigSerializerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            phone_number="+15550001001",
            email="agent@example.com",
            full_name="Agent Example",
        )
        self.organization = Organization.objects.create(
            owner=self.user,
            name="Example Realty",
            sentdm_whatsapp_waba_id="123456789012345",
            sentdm_whatsapp_phone_number_id="987654321098765",
            sentdm_whatsapp_access_token="EAAxxxxxxxxxxxxxxx",
        )

    def test_serializer_hides_whatsapp_access_token(self):
        data = OrganizationSerializer(self.organization).data

        self.assertTrue(data["has_sentdm_whatsapp_config"])
        self.assertEqual(data["sentdm_whatsapp_waba_id"], "123456789012345")
        self.assertEqual(data["sentdm_whatsapp_phone_number_id"], "987654321098765")
        self.assertNotIn("sentdm_whatsapp_access_token", data)

    def test_partial_whatsapp_config_is_rejected(self):
        organization = Organization.objects.create(
            owner=User.objects.create(phone_number="+15550001002"),
            name="Partial Realty",
        )
        serializer = OrganizationSerializer(
            organization,
            data={"sentdm_whatsapp_waba_id": "123456789012345"},
            partial=True,
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("sentdm_whatsapp", serializer.errors)


class BusinessSettingSerializerTests(TestCase):
    def test_auto_welcome_message_toggle_is_updateable(self):
        user = User.objects.create(phone_number="+15550001003")
        organization = Organization.objects.create(owner=user, name="Welcome Realty")
        setting = BusinessSetting.objects.create(user=user, organization=organization)

        serializer = UpdateBusinessSettingSerializer(setting, data={"auto_welcome_message_enabled": True}, partial=True)

        self.assertTrue(serializer.is_valid(), serializer.errors)
        updated = serializer.save()
        self.assertTrue(updated.auto_welcome_message_enabled)

class BusinessSettingAndNotificationAPITests(TestCase):
    def setUp(self):
        from rest_framework.test import APIClient

        self.client = APIClient()
        self.user = User.objects.create_user(phone_number="+15550001010", password="pass12345")
        self.organization = Organization.objects.create(owner=self.user, name="Settings Realty")

    def test_business_settings_requires_authentication(self):
        self.assertEqual(self.client.get("/api/v1/me/business-settings/").status_code, 401)
        self.assertEqual(
            self.client.patch("/api/v1/me/business-settings/", {"auto_reply_enabled": False}, format="json").status_code,
            401,
        )

    def test_business_settings_get_creates_missing_row(self):
        self.client.force_authenticate(self.user)
        self.assertFalse(BusinessSetting.objects.filter(organization=self.organization).exists())

        response = self.client.get("/api/v1/me/business-settings/")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["success"])
        setting = BusinessSetting.objects.get(organization=self.organization)
        self.assertEqual(setting.user, self.user)

    def test_business_settings_patch_creates_missing_row(self):
        self.client.force_authenticate(self.user)

        response = self.client.patch(
            "/api/v1/me/business-settings/", {"auto_welcome_message_enabled": True}, format="json"
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(BusinessSetting.objects.get(organization=self.organization).auto_welcome_message_enabled)

    def test_business_settings_without_organization_returns_404(self):
        user = User.objects.create_user(phone_number="+15550001011", password="pass12345")
        self.client.force_authenticate(user)

        for response in (
            self.client.get("/api/v1/me/business-settings/"),
            self.client.patch("/api/v1/me/business-settings/", {"auto_reply_enabled": False}, format="json"),
        ):
            self.assertEqual(response.status_code, 404, response.content)
            self.assertIn("detail", response.json())
        self.assertFalse(BusinessSetting.objects.filter(user=user).exists())

    def test_notification_settings_without_organization_returns_404(self):
        user = User.objects.create_user(phone_number="+15550001012", password="pass12345")
        self.client.force_authenticate(user)

        for response in (
            self.client.get("/api/v1/me/notification-settings/current/"),
            self.client.patch(
                "/api/v1/me/notification-settings/toggle/", {"field": "push_notification_enabled", "value": False}, format="json"
            ),
            self.client.patch("/api/v1/me/notification-settings/all-notification/", {"all_notification": False}, format="json"),
        ):
            self.assertEqual(response.status_code, 404, response.content)
            self.assertIn("detail", response.json())

    def test_notification_settings_with_organization(self):
        self.client.force_authenticate(self.user)

        response = self.client.get("/api/v1/me/notification-settings/current/")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["success"])
