# Caso de uso: Cancelar turno (implementación real)
from datetime import datetime, timedelta
from bson import ObjectId
from app.turnos.services import credito_cliente

COLECCION_CLASES = "clases_recurrentes"
COLECCION_RESERVAS = "reservas"

VENTANA_CANCELACION_HORAS = 4


def _obtener_db():
    from app.infra.db.mongo import obtener_db_mongo
    return obtener_db_mongo()


def _normalizar_id(valor):
    if isinstance(valor, str) and ObjectId.is_valid(valor):
        return ObjectId(valor)
    return valor


def _dentro_de_ventana_cancelacion(fecha_inicio):
    if not fecha_inicio:
        return True
    if isinstance(fecha_inicio, str):
        fecha_inicio = datetime.fromisoformat(fecha_inicio)
    ahora = datetime.now(fecha_inicio.tzinfo) if fecha_inicio.tzinfo else datetime.now()
    return (fecha_inicio - ahora) > timedelta(hours=VENTANA_CANCELACION_HORAS)


def cancelar_turno(reserva_id, db=None, token=None, idempotency_key=None):
    """Cancela una reserva y devuelve el crédito si está dentro de la ventana.

    Es idempotente: cancelar dos veces la misma reserva solo devuelve el
    crédito una vez.
    """
    base = db if db is not None else _obtener_db()
    reserva_filtro_id = _normalizar_id(reserva_id)

    reserva = base[COLECCION_RESERVAS].find_one({"_id": reserva_filtro_id})
    if not reserva:
        raise ValueError("Reserva no encontrada")

    if reserva.get("estado") == "cancelada":
        raise ValueError("La reserva ya está cancelada")

    clase_filtro_id = _normalizar_id(reserva["clase_id"])
    clase = base[COLECCION_CLASES].find_one({"_id": clase_filtro_id})
    if not clase:
        raise ValueError("Clase asociada no encontrada")

    if not _dentro_de_ventana_cancelacion(clase.get("fecha_inicio")):
        raise ValueError("No se puede cancelar dentro de las 4 horas previas a la clase")

    clave_idempotencia = idempotency_key or f"cancelar-{reserva_id}"
    try:
        credito_cliente.devolver_credito(
            reserva["alumno_id"],
            1,
            f"Cancelación de clase {reserva['clase_id']}",
            token=token,
            idempotency_key=clave_idempotencia,
        )
    except Exception as e:
        raise ValueError(f"No se pudo devolver crédito: {e}")

    base[COLECCION_RESERVAS].update_one(
        {"_id": reserva_filtro_id},
        {"$set": {"estado": "cancelada", "fecha_cancelacion": datetime.now().isoformat()}},
    )

    base[COLECCION_CLASES].update_one(
        {"_id": clase_filtro_id},
        {"$inc": {"cupo": 1}},
    )

    return {
        "id": str(reserva_id),
        "estado": "cancelada",
        "credito_devuelto": True,
    }
