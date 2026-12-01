# Tests de endpoints de salud (/health y /ready) y validación de entorno
import json
import os
import unittest
from unittest.mock import patch
import django
from django.conf import settings
from django.test import RequestFactory

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.config.settings")
django.setup()

from app.config.env import validar_variables_entorno  # noqa: E402
from app.config.urls import health, ready  # noqa: E402


class SaludYEntornoTests(unittest.TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_health_devuelve_ok_y_version(self):
        resp = health(self.factory.get("/health"))
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertEqual(data["estado"], "ok")
        self.assertEqual(data["version"], settings.API_VERSION)

    def test_ready_devuelve_listo(self):
        resp = ready(self.factory.get("/ready"))
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertTrue(data["listo"])

    def test_validar_variables_entorno_mongo_node_jwt(self):
        env_ok = {
            "MONGO_URI": "mongodb://localhost:27017",
            "MONGO_DB_NAME": "tp_prog4",
            "NODE_API_URL": "http://localhost:3000",
            "JWT_SECRET": "secreto_test",
        }
        with patch.dict(os.environ, env_ok, clear=True):
            validar_variables_entorno()

        with patch.dict(os.environ, {"MONGO_URI": "mongodb://localhost:27017"}, clear=True):
            with self.assertRaises(EnvironmentError):
                validar_variables_entorno()
