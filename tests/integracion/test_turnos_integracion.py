# Test de integración del flujo completo: clase recurrente -> grilla -> reserva -> cancelación
import os
import unittest
from datetime import date, timedelta
from unittest.mock import patch
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.config.settings")
django.setup()

import app.turnos.services.credito_cliente as credito_cliente  # noqa: E402
from app.turnos.services.validar_solapamiento import crear_clase_recurrente  # noqa: E402
from app.turnos.services.generar_grilla import generar_grilla_horarios  # noqa: E402
from app.turnos.services.reservar_turno import reservar_turno  # noqa: E402
from app.turnos.services.cancelar_turno import cancelar_turno  # noqa: E402


class _FakeCol:
    def __init__(self):
        self.docs = []

    def find_one(self, filtro):
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in filtro.items()):
                return doc
        return None

    def find(self, filtro=None):
        filtro = filtro or {}
        if "$or" in filtro:
            dia = filtro["dia_semana"]
            sala = filtro["$or"][0]["sala_id"]
            prof = filtro["$or"][1]["profesor_id"]
            return [
                d for d in self.docs
                if d.get("dia_semana") == dia and (d.get("sala_id") == sala or d.get("profesor_id") == prof)
            ]
        return [d for d in self.docs if all(d.get(k) == v for k, v in filtro.items())]

    def insert_one(self, doc):
        nuevo = {**doc, "_id": f"id_{len(self.docs) + 1}"}
        self.docs.append(nuevo)
        return type("Res", (), {"inserted_id": nuevo["_id"]})()

    def update_one(self, filtro, operacion):
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in filtro.items()):
                if "$inc" in operacion:
                    for k, v in operacion["$inc"].items():
                        doc[k] = doc.get(k, 0) + v
                if "$set" in operacion:
                    doc.update(operacion["$set"])
                return

    def bulk_write(self, ops, ordered=False):
        creadas, actualizadas = 0, 0
        for op in ops:
            filtro = op._filter
            existente = self.find_one(filtro)
            if existente:
                existente.update(op._doc.get("$set", {}))
                actualizadas += 1
            else:
                nuevo = {
                    **op._doc.get("$setOnInsert", {}),
                    **op._doc.get("$set", {}),
                    "_id": f"occ_{len(self.docs) + 1}",
                }
                self.docs.append(nuevo)
                creadas += 1
        return type("BulkRes", (), {"upserted_count": creadas, "matched_count": actualizadas})()


class TurnosIntegracionTests(unittest.TestCase):
    def setUp(self):
        self.db = {
            "clases_recurrentes": _FakeCol(),
            "excepciones_horarios": _FakeCol(),
            "ocurrencias_horarios": _FakeCol(),
            "reservas": _FakeCol(),
            "lista_espera": _FakeCol(),
        }
        self._orig_desc = credito_cliente.descontar_credito
        self._orig_dev = credito_cliente.devolver_credito
        credito_cliente.descontar_credito = lambda *a, **kw: {"ok": True}
        credito_cliente.devolver_credito = lambda *a, **kw: {"ok": True}

    def tearDown(self):
        credito_cliente.descontar_credito = self._orig_desc
        credito_cliente.devolver_credito = self._orig_dev

    def test_flujo_completo_clase_grilla_reserva_y_cancelacion(self):
        manana = date.today() + timedelta(days=2)
        with patch("app.turnos.services.validar_solapamiento.validar_catalogo_clase", return_value=None):
            clase = crear_clase_recurrente(
                {
                    "sucursal_id": "suc_1",
                    "sala_id": "sala_1",
                    "profesor_id": "prof_1",
                    "actividad": "Pilates",
                    "dia_semana": manana.weekday(),
                    "hora_inicio": "10:00",
                    "hora_fin": "11:00",
                    "zona_horaria": "America/Argentina/Buenos_Aires",
                    "cupo": 4,
                },
                db=self.db,
            )
        self.assertTrue(clase["id"])

        resumen = generar_grilla_horarios(
            fecha_inicio=manana.isoformat(),
            meses=1,
            sucursal_id="suc_1",
            db=self.db,
        )
        self.assertGreaterEqual(resumen["creadas"], 1)

        occ_id = self.db["ocurrencias_horarios"].docs[0]["_id"]
        reserva = reservar_turno("alu_1", occ_id, db=self.db)
        self.assertEqual(reserva["estado"], "confirmada")
        self.assertEqual(self.db["ocurrencias_horarios"].docs[0]["cupo_ocupado"], 1)

        cancelacion = cancelar_turno(reserva["id"], db=self.db)
        self.assertTrue(cancelacion["credito_devuelto"])
        self.assertEqual(self.db["ocurrencias_horarios"].docs[0]["cupo_ocupado"], 0)
