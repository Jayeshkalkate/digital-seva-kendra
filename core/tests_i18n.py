from django.conf import settings
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import translation


class LanguageSelectionTests(SimpleTestCase):
    def test_supported_languages_and_middleware_are_configured(self):
        self.assertTrue(settings.USE_I18N)
        self.assertEqual({code for code, _label in settings.LANGUAGES}, {"en", "hi", "mr"})
        self.assertIn("django.middleware.locale.LocaleMiddleware", settings.MIDDLEWARE)
        self.assertLess(
            settings.MIDDLEWARE.index("django.contrib.sessions.middleware.SessionMiddleware"),
            settings.MIDDLEWARE.index("django.middleware.locale.LocaleMiddleware"),
        )
        self.assertLess(
            settings.MIDDLEWARE.index("django.middleware.locale.LocaleMiddleware"),
            settings.MIDDLEWARE.index("django.middleware.common.CommonMiddleware"),
        )

    def test_language_selection_sets_cookie_and_returns_to_current_page(self):
        response = self.client.post(
            reverse("set_language"),
            {"language": "mr", "next": "/services/"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/services/")
        self.assertEqual(response.cookies[settings.LANGUAGE_COOKIE_NAME].value, "mr")

    def test_hindi_catalog_translates_shared_and_customer_pages(self):
        with translation.override("hi"):
            self.assertEqual(translation.gettext("Home"), "मुखपृष्ठ")
            self.assertEqual(translation.gettext("Track Your Application"), "अपने आवेदन को ट्रैक करें")
            self.assertEqual(translation.gettext("Welcome Back"), "वापसी पर स्वागत है")

    def test_marathi_catalog_translates_shared_and_customer_pages(self):
        with translation.override("mr"):
            self.assertEqual(translation.gettext("Home"), "मुख्यपृष्ठ")
            self.assertEqual(translation.gettext("Track Your Application"), "तुमचा अर्ज ट्रॅक करा")
            self.assertEqual(translation.gettext("Welcome Back"), "पुन्हा स्वागत आहे")
