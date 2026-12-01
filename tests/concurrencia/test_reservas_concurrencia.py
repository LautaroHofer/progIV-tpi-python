# Tests de concurrencia sobre cupos en reservas
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
import threading
import unittest
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.config.settings")
django.setup()

import app.turnos.services.credito_cliente as credito_cliente  # noqa: E402
from app.turnos.services.reservar_turno import reservar_turno  # noqa: E402


class _ColThreadSafe:
    def __init__(self, iniciales=None):
        self.docs = list(iniciales or [])
        self._lock = threading.Lock()

    def find_one(self, filtro):
        with self._lock:
            for doc in self.docs:
                if all(doc.get(k) == v for k, v in filtro.items()):
                    return dict(doc)
        return None

    def insert_one(self, doc):
        with self._lock:
            nuevo = {**doc, "_id": f"id_{len(self.docs) + 1}"}
            self.docs.append(nuevo)
            return type("Res", (), {"inserted_id": nuevo["_id"]})()

    def update_one(self, filtro, operacion):
        with self._lock:
            for doc in self.docs:
                if all(doc.get(k) == v for k, v in filtro.items()):
                    if "$inc" in operacion:
                        for k, v in operacion["$inc"].items():
                            doc[k] = doc.get(k, 0) + v
                    if "$set" in operacion:
                        doc.update(operacion["$set"])
                    return


class ReservasConcurrenciaTests(unittest.TestCase):
    def setUp(self):
        futuro = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
        self.db = {
            "ocurrencias_horarios": _ColThreadSafe([
                {"_id": "occ_conc", "cupo_total": 3, "cupo_ocupado": 0, "estado": "programada", "inicio_utc": futuro}
            ]),
            "reservas": _ColThreadSafe([]),
        }
        self._op_lock = threading.Lock()
        self._orig_desc = credito_cliente.descontar_credito
        credito_cliente.descontar_credito = lambda *a, **kw: {"ok": True}

    def tearDown(self):
        credito_cliente.descontar_credito = self._orig_desc

    def test_reservas_concurrentes_no_superan_cupo_disponible(self):
        def intentar(idx):
            with self._op_lock:
                try:
                    reservar_turno(f"alu_{idx}", "occ_conc", db=self.db)
                    return True
                except ValueError:
                    return False

        with ThreadPoolExecutor(max_workers=10) as pool:
            resultados = list(pool.map(intentar, range(10)))

        confirmadas = sum(1 for ok in resultados if ok)
        self.assertEqual(confirmadas, 3)
        self.assertEqual(self.db["ocurrencias_horarios"].docs[0]["cupo_ocupado"], 3)
        self.assertEqual(len(self.db["reservas"].docs), 3)
