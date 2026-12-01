# Tests de integración de reservas con ocurrencias_horarios, listar_turnos y lista de espera
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import django
import jwt
from django.test import RequestFactory

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.config.settings")
django.setup()

import app.turnos.services.credito_cliente as credito_cliente  # noqa: E402
from app.turnos.services.reservar_turno import reservar_turno  # noqa: E402
from app.turnos.services.cancelar_turno import cancelar_turno  # noqa: E402
from app.turnos.services.lista_espera_servicio import (  # noqa: E402
    listar_lista_espera,
    unirse_a_lista_espera,
)
from app.turnos.views.turno_controlador import listar_turnos  # noqa: E402
from app.turnos.views.lista_espera_controlador import (  # noqa: E402
    listar_espera,
    unirse_lista_espera,
)

SECRET = "clave-secreta-ocurrencias-lista-espera-32b"


class _ColeccionMem:
    def __init__(self, iniciales=None):
        self.docs = list(iniciales or [])

    def find_one(self, filtro):
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in filtro.items()):
                return doc
        return None

    def find(self, filtro=None):
        filtro = filtro or {}
        return [doc for doc in self.docs if all(doc.get(k) == v for k, v in filtro.items())]

    def insert_one(self, doc):
        from bson import ObjectId
        oid = ObjectId()
        doc["_id"] = oid
        self.docs.append(dict(doc))
        return type("Res", (), {"inserted_id": oid})()

    def update_one(self, filtro, operacion):
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in filtro.items()):
                if "$inc" in operacion:
                    for k, v in operacion["$inc"].items():
                        doc[k] = doc.get(k, 0) + v
                if "$set" in operacion:
                    doc.update(operacion["$set"])
                return


class OcurrenciasYListaEsperaTests(unittest.TestCase):
    def setUp(self):
        futuro = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
        self.db = {
            "ocurrencias_horarios": _ColeccionMem([
                {
                    "_id": "occ_1",
                    "cupo_total": 1,
                    "cupo_ocupado": 0,
                    "estado": "programada",
                    "inicio_utc": futuro,
                },
                {
                    "_id": "occ_cancelada",
                    "cupo_total": 5,
                    "cupo_ocupado": 0,
                    "estado": "cancelada",
                    "inicio_utc": futuro,
                },
            ]),
            "clases_recurrentes": _ColeccionMem([]),
            "reservas": _ColeccionMem([]),
            "lista_espera": _ColeccionMem([]),
        }
        self._orig_desc = credito_cliente.descontar_credito
        self._orig_dev = credito_cliente.devolver_credito
        credito_cliente.descontar_credito = lambda *a, **kw: {"ok": True}
        credito_cliente.devolver_credito = lambda *a, **kw: {"ok": True}

    def tearDown(self):
        credito_cliente.descontar_credito = self._orig_desc
        credito_cliente.devolver_credito = self._orig_dev

    def test_flujo_ocurrencia_reserva_lista_espera_y_promocion_al_cancelar(self):
        # 1. Reservar el único cupo en ocurrencia occ_1
        res1 = reservar_turno("alu_1", "occ_1", db=self.db)
        self.assertNotIn("_id", res1)
        self.assertEqual(res1["coleccion_clase"], "ocurrencias_horarios")
        self.assertEqual(self.db["ocurrencias_horarios"].docs[0]["cupo_ocupado"], 1)

        # 2. Segundo alumno intenta reservar -> error sin cupo
        with self.assertRaises(ValueError):
            reservar_turno("alu_2", "occ_1", db=self.db)

        # 3. Segundo alumno se une a lista de espera
        esp = unirse_a_lista_espera("alu_2", "occ_1", db=self.db)
        self.assertEqual(esp["posicion"], 1)
        self.assertEqual(esp["estado"], "esperando")
        self.assertEqual(len(listar_lista_espera("occ_1", db=self.db)), 1)

        # 4. Primer alumno cancela -> libera cupo y promueve a alu_2
        cancel = cancelar_turno(res1["id"], db=self.db)
        self.assertEqual(cancel["promovido_lista_espera"], "alu_2")
        self.assertEqual(self.db["ocurrencias_horarios"].docs[0]["cupo_ocupado"], 0)
        self.assertEqual(len(listar_lista_espera("occ_1", db=self.db)), 0)

    def test_rechaza_ocurrencia_cancelada_y_duplicado_en_espera(self):
        with self.assertRaises(ValueError):
            reservar_turno("alu_1", "occ_cancelada", db=self.db)

        # Con cupo disponible no deja unirse a lista de espera
        with self.assertRaises(ValueError):
            unirse_a_lista_espera("alu_1", "occ_1", db=self.db)

    def test_vistas_listar_turnos_y_lista_espera(self):
        rf = RequestFactory()
        token_alu = jwt.encode({"sub": "usr_1", "alumnoId": "alu_1", "rol": "alumno"}, SECRET, algorithm="HS256")
        token_adm = jwt.encode({"sub": "adm_1", "rol": "admin"}, SECRET, algorithm="HS256")

        self.db["reservas"].insert_one({"alumno_id": "alu_1", "clase_id": "occ_1", "estado": "confirmada"})
        self.db["reservas"].insert_one({"alumno_id": "alu_2", "clase_id": "occ_1", "estado": "confirmada"})
        self.db["ocurrencias_horarios"].docs[0]["cupo_ocupado"] = 1

        with patch.dict(os.environ, {"JWT_SECRET": SECRET}), \
             patch("app.turnos.services.reservar_turno._obtener_db", return_value=self.db), \
             patch("app.turnos.services.lista_espera_servicio._obtener_db", return_value=self.db):
            # Alumno solo ve sus propios turnos
            req_list = rf.get("/api/turnos/", HTTP_AUTHORIZATION=f"Bearer {token_alu}")
            resp_list = listar_turnos(req_list)
            self.assertEqual(resp_list.status_code, 200)
            data_list = json.loads(resp_list.content)
            self.assertEqual(len(data_list), 1)
            self.assertEqual(data_list[0]["alumno_id"], "alu_1")

            # Admin ve todos
            req_adm = rf.get("/api/turnos/", HTTP_AUTHORIZATION=f"Bearer {token_adm}")
            self.assertEqual(len(json.loads(listar_turnos(req_adm).content)), 2)

            # Unirse a lista de espera vía HTTP
            req_esp = rf.post(
                "/api/lista-espera/",
                data=json.dumps({"clase_id": "occ_1", "alumno_id": "alu_3"}),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {token_adm}",
            )
            self.assertEqual(unirse_lista_espera(req_esp).status_code, 201)

            req_get_esp = rf.get("/api/lista-espera/occ_1", HTTP_AUTHORIZATION=f"Bearer {token_alu}")
            resp_get_esp = listar_espera(req_get_esp, "occ_1")
            self.assertEqual(resp_get_esp.status_code, 200)
            self.assertEqual(len(json.loads(resp_get_esp.content)), 1)
