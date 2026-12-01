# Tests de servicio: reservar_turno (con db mock y credito_cliente mock)
import unittest
from datetime import datetime, timedelta
import app.turnos.services.reservar_turno as modulo_reservar_turno
import app.turnos.services.credito_cliente as modulo_credito_cliente


def _crear_db_mock():
    clases = {
        "clase_1": {
            "_id": "clase_1",
            "cupo": 2,
            "fecha_inicio": (datetime.now() + timedelta(days=1)).isoformat(),
        },
        "clase_sin_cupo": {
            "_id": "clase_sin_cupo",
            "cupo": 0,
            "fecha_inicio": (datetime.now() + timedelta(days=1)).isoformat(),
        },
    }
    reservas = []

    class ColeccionMock:
        def __init__(self, datos):
            if isinstance(datos, dict):
                self._datos = list(datos.values())
            else:
                self._datos = list(datos)

        def find_one(self, filtro):
            for d in self._datos:
                if all(d.get(k) == v for k, v in filtro.items()):
                    return d
            return None

        def insert_one(self, doc):
            doc_id = f"doc_{len(self._datos) + 1}"
            doc_con_id = dict(doc)
            doc_con_id["_id"] = doc_id
            self._datos.append(doc_con_id)
            class Resultado:
                inserted_id = doc_id
            return Resultado()

        def update_one(self, filtro, operacion):
            for d in self._datos:
                if all(d.get(k) == v for k, v in filtro.items()):
                    if "$inc" in operacion:
                        for k, v in operacion["$inc"].items():
                            d[k] = d.get(k, 0) + v
                    if "$set" in operacion:
                        d.update(operacion["$set"])
                    return

    return ColeccionMock(clases), ColeccionMock(reservas)


def _crear_credito_cliente_mock(exito=True):
    llamadas = []

    class CreditoMock:
        @staticmethod
        def descontar_credito(alumno_id, cantidad, motivo, token=None, idempotency_key=None):
            llamadas.append({
                "alumno_id": alumno_id,
                "cantidad": cantidad,
                "motivo": motivo,
                "token": token,
                "idempotency_key": idempotency_key,
            })
            if not exito:
                raise Exception("Error de conexión con Node")
            return {"id": "credito_1", "alumno_id": alumno_id, "cantidad": cantidad}

    CreditoMock.llamadas = llamadas
    return CreditoMock


class ReservarTurnoTests(unittest.TestCase):
    def setUp(self):
        self.db_clases, self.db_reservas = _crear_db_mock()
        self.credito_mock = _crear_credito_cliente_mock(exito=True)
        self._orig_descontar = modulo_credito_cliente.descontar_credito
        modulo_credito_cliente.descontar_credito = self.credito_mock.descontar_credito

    def tearDown(self):
        modulo_credito_cliente.descontar_credito = self._orig_descontar

    def test_reservar_turno_exitoso(self):
        resultado = modulo_reservar_turno.reservar_turno(
            "alumno_1",
            "clase_1",
            db={"clases_recurrentes": self.db_clases, "reservas": self.db_reservas},
            token="jwt-123",
            idempotency_key="idem-1",
        )
        self.assertEqual(resultado["estado"], "confirmada")
        self.assertEqual(resultado["alumno_id"], "alumno_1")
        self.assertEqual(resultado["clase_id"], "clase_1")
        self.assertEqual(self.credito_mock.llamadas[0]["token"], "jwt-123")
        self.assertEqual(self.credito_mock.llamadas[0]["idempotency_key"], "idem-1")

    def test_reservar_clase_sin_cupo(self):
        with self.assertRaises(ValueError) as ctx:
            modulo_reservar_turno.reservar_turno("alumno_1", "clase_sin_cupo", db={"clases_recurrentes": self.db_clases, "reservas": self.db_reservas})
        self.assertIn("cupo", str(ctx.exception).lower())

    def test_reservar_clase_inexistente(self):
        with self.assertRaises(ValueError) as ctx:
            modulo_reservar_turno.reservar_turno("alumno_1", "clase_no_existe", db={"clases_recurrentes": self.db_clases, "reservas": self.db_reservas})
        self.assertIn("no encontrada", str(ctx.exception).lower())

    def test_reserva_duplicada(self):
        modulo_reservar_turno.reservar_turno("alumno_1", "clase_1", db={"clases_recurrentes": self.db_clases, "reservas": self.db_reservas})
        with self.assertRaises(ValueError) as ctx:
            modulo_reservar_turno.reservar_turno("alumno_1", "clase_1", db={"clases_recurrentes": self.db_clases, "reservas": self.db_reservas})
        self.assertIn("ya tiene una reserva", str(ctx.exception).lower())

    def test_error_descontar_credito(self):
        modulo_credito_cliente.descontar_credito = _crear_credito_cliente_mock(exito=False).descontar_credito
        with self.assertRaises(ValueError) as ctx:
            modulo_reservar_turno.reservar_turno("alumno_1", "clase_1", db={"clases_recurrentes": self.db_clases, "reservas": self.db_reservas})
        self.assertIn("crédito", str(ctx.exception).lower() or "credito" in str(ctx.exception).lower())


class ReservarTurnoVistaYValidadorTests(unittest.TestCase):
    def test_validador_acepta_clase_id_string_y_rechaza_vacio(self):
        from app.turnos.validators import validar_reservar_turno

        datos, errores = validar_reservar_turno({"clase_id": "674a1b2c3d4e5f6a7b8c9d0e"})
        self.assertEqual(errores, [])
        self.assertEqual(datos["clase_id"], "674a1b2c3d4e5f6a7b8c9d0e")

        _, errores_vacios = validar_reservar_turno({"clase_id": "   "})
        self.assertTrue(len(errores_vacios) > 0)

    def test_vista_reservar_turno_usa_alumno_id_jwt_y_no_colisiona(self):
        import json
        import os
        import jwt
        from django.test import RequestFactory
        import app.turnos.views.turno_controlador as controlador

        os.environ["JWT_SECRET"] = "test_secret_turnos_1234567890123456"
        token = jwt.encode(
            {"sub": "usr-1", "alumnoId": "alu-99", "rol": "alumno"},
            os.environ["JWT_SECRET"],
            algorithm="HS256",
        )

        llamadas = []

        def fake_servicio(alumno_id, clase_id, token=None, idempotency_key=None):
            llamadas.append((alumno_id, clase_id, token, idempotency_key))
            return {"id": "res-1", "alumno_id": alumno_id, "clase_id": clase_id, "estado": "confirmada"}

        orig = controlador.reservar_turno_servicio
        controlador.reservar_turno_servicio = fake_servicio
        try:
            rf = RequestFactory()
            req = rf.post(
                "/api/turnos/reservar",
                data=json.dumps({"clase_id": "clase-abc"}),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {token}",
                HTTP_IDEMPOTENCY_KEY="idem-http-1",
            )
            resp = controlador.reservar_turno(req)
            self.assertEqual(resp.status_code, 201)
            self.assertEqual(llamadas[0], ("alu-99", "clase-abc", token, "idem-http-1"))
        finally:
            controlador.reservar_turno_servicio = orig
