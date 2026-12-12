import importlib
import os
import sys
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

PROD_SETTINGS_MODULE = "config.settings.prod"


class ProdSettingsTests(SimpleTestCase):
    """Продакшен-настройки не должны молча подхватывать development-секрет."""

    def import_prod(self, secret_key):
        sys.modules.pop(PROD_SETTINGS_MODULE, None)
        environment = {} if secret_key is None else {"DJANGO_SECRET_KEY": secret_key}
        with patch.dict(os.environ, environment, clear=True):
            return importlib.import_module(PROD_SETTINGS_MODULE)

    def test_missing_empty_or_default_secret_key_fails_fast(self):
        for secret_key in (None, "", "dev-insecure-change-me"):
            with self.subTest(secret_key=secret_key):
                with self.assertRaises(ImproperlyConfigured) as caught:
                    self.import_prod(secret_key)
                self.assertIn("DJANGO_SECRET_KEY", str(caught.exception))

    def test_explicit_secret_key_is_accepted(self):
        secret_key = "prod-secret-key-with-enough-entropy"
        module = self.import_prod(secret_key)

        self.assertEqual(module.SECRET_KEY, secret_key)
        self.assertFalse(module.DEBUG)
