# Tests de servicio: cancelar_turno (con db mock y credito_cliente mock)
import unittest
from datetime import datetime, timedelta
import app.turnos.services.cancelar_turno as modulo_cancelar_turno
import app.turnos.services.credito_cliente as modulo_credito_cliente


def _crear_db_mock():
    clases = {
        "clase_1": {
            "_id": "clase_1",
            "cupo": 2,
            "fecha_inicio": (datetime.now() + timedelta(days=2)).isoformat(),
        },
    }
    reservas = {
        "reserva_1": {
            "_id": "reserva_1",
            "alumno_id": "alumno_1",
            "clase_id": "clase_1",
            "estado": "confirmada",
            "fecha_reserva": datetime.now().isoformat(),
        },
        "reserva_cancelada": {
            "_id": "reserva_cancelada",
            "alumno_id": "alumno_1",
            "clase_id": "clase_1",
            "estado": "cancelada",
            "fecha_reserva": datetime.now().isoformat(),
        },
    }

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

        def update_one(self, filtro, operacion):
            for d in self._datos:
                if all(d.get(k) == v for k, v in filtro.items()):
                    if "$set" in operacion:
                        d.update(operacion["$set"])
                    if "$inc" in operacion:
                        for k, v in operacion["$inc"].items():
                            d[k] = d.get(k, 0) + v
                    return

    return ColeccionMock(clases), ColeccionMock(reservas)


def _crear_credito_cliente_mock(exito=True):
    llamadas = []

    class CreditoMock:
        @staticmethod
        def devolver_credito(alumno_id, cantidad, motivo, token=None, idempotency_key=None):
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


class CancelarTurnoTests(unittest.TestCase):
    def setUp(self):
        self.db_clases, self.db_reservas = _crear_db_mock()
        self._orig_devolver = modulo_credito_cliente.devolver_credito
        modulo_credito_cliente.devolver_credito = _crear_credito_cliente_mock(exito=True).devolver_credito

    def tearDown(self):
        modulo_credito_cliente.devolver_credito = self._orig_devolver

    def test_cancelar_turno_exitoso(self):
        resultado = modulo_cancelar_turno.cancelar_turno(
            "reserva_1",
            db={"clases_recurrentes": self.db_clases, "reservas": self.db_reservas},
            token="jwt-123",
            idempotency_key="idem-cancel-1",
        )
        self.assertEqual(resultado["estado"], "cancelada")
        self.assertTrue(resultado["credito_devuelto"])

    def test_cancelar_turno_ya_cancelada(self):
        with self.assertRaises(ValueError) as ctx:
            modulo_cancelar_turno.cancelar_turno("reserva_cancelada", db={"clases_recurrentes": self.db_clases, "reservas": self.db_reservas})
        self.assertIn("ya está cancelada", str(ctx.exception).lower())

    def test_cancelar_reserva_inexistente(self):
        with self.assertRaises(ValueError) as ctx:
            modulo_cancelar_turno.cancelar_turno("reserva_no_existe", db={"clases_recurrentes": self.db_clases, "reservas": self.db_reservas})
        self.assertIn("no encontrada", str(ctx.exception).lower())

    def test_cancelar_fuera_de_ventana(self):
        db_clases, db_reservas = _crear_db_mock()
        # Modificar clase_1 para que esté en 1 hora (dentro de ventana de 4h)
        db_clases._datos[0]["fecha_inicio"] = (datetime.now() + timedelta(hours=1)).isoformat()
        modulo_credito_cliente.devolver_credito = _crear_credito_cliente_mock(exito=True).devolver_credito

        try:
            modulo_cancelar_turno.cancelar_turno("reserva_1", db={"clases_recurrentes": db_clases, "reservas": db_reservas})
            assert False, "Debería haber lanzado ValueError"
        except ValueError as e:
            self.assertIn("4 horas", str(e))

    def test_error_devolver_credito(self):
        db_clases, db_reservas = _crear_db_mock()
        modulo_credito_cliente.devolver_credito = _crear_credito_cliente_mock(exito=False).devolver_credito

        try:
            modulo_cancelar_turno.cancelar_turno("reserva_1", db={"clases_recurrentes": db_clases, "reservas": db_reservas})
            assert False, "Debería haber lanzado ValueError"
        except ValueError as e:
            self.assertIn("crédito", str(e).lower() or "credito" in str(e).lower())


class CancelarTurnoVistaYValidadorTests(unittest.TestCase):
    def test_vista_cancelar_turno_acepta_id_string_y_reenvia_token(self):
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

        def fake_servicio(reserva_id, token=None, idempotency_key=None):
            llamadas.append((reserva_id, token, idempotency_key))
            return {"id": reserva_id, "estado": "cancelada", "credito_devuelto": True}

        orig = controlador.cancelar_turno_servicio
        controlador.cancelar_turno_servicio = fake_servicio
        try:
            rf = RequestFactory()
            req = rf.post(
                "/api/turnos/res-abc/cancelar",
                HTTP_AUTHORIZATION=f"Bearer {token}",
                HTTP_IDEMPOTENCY_KEY="idem-cancel-http",
            )
            resp = controlador.cancelar_turno(req, "res-abc")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(llamadas[0], ("res-abc", token, "idem-cancel-http"))
        finally:
            controlador.cancelar_turno_servicio = orig
