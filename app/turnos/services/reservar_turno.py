# Caso de uso: Reservar turno (conectado a ocurrencias_horarios y clases_recurrentes)
from datetime import datetime
from bson import ObjectId
from app.turnos.services import credito_cliente

COLECCION_OCURRENCIAS = "ocurrencias_horarios"
COLECCION_CLASES = "clases_recurrentes"
COLECCION_RESERVAS = "reservas"


def _obtener_db():
    from app.infra.db.mongo import obtener_db_mongo
    return obtener_db_mongo()


def _obtener_coleccion(base, nombre):
    if isinstance(base, dict):
        return base.get(nombre)
    return base[nombre]


def _normalizar_id(valor):
    if isinstance(valor, str) and ObjectId.is_valid(valor):
        return ObjectId(valor)
    return valor


def _buscar_clase_y_cupo(base, clase_filtro_id):
    col_ocurrencias = _obtener_coleccion(base, COLECCION_OCURRENCIAS)
    if col_ocurrencias is not None:
        ocurrencia = col_ocurrencias.find_one({"_id": clase_filtro_id})
        if ocurrencia is not None:
            if ocurrencia.get("estado") == "cancelada":
                raise ValueError("La clase está cancelada")
            cupo_total = ocurrencia.get("cupo_total", 0)
            cupo_ocupado = ocurrencia.get("cupo_ocupado", 0)
            if cupo_ocupado >= cupo_total:
                raise ValueError("No hay cupo disponible para esta clase")
            return COLECCION_OCURRENCIAS, col_ocurrencias, ocurrencia

    col_clases = _obtener_coleccion(base, COLECCION_CLASES)
    if col_clases is not None:
        clase = col_clases.find_one({"_id": clase_filtro_id})
        if clase is not None:
            if clase.get("cupo", 0) <= 0:
                raise ValueError("No hay cupo disponible para esta clase")
            return COLECCION_CLASES, col_clases, clase

    raise ValueError("Clase no encontrada")


def reservar_turno(alumno_id, clase_id, db=None, token=None, idempotency_key=None):
    """Reserva un turno para un alumno en una ocurrencia o clase.

    Valida existencia y cupo, descuenta 1 crédito en Node.js, crea la
    reserva en MongoDB y actualiza el cupo ocupado/disponible.
    """
    base = db if db is not None else _obtener_db()
    clase_filtro_id = _normalizar_id(clase_id)
    coleccion_origen, col_clase, _clase = _buscar_clase_y_cupo(base, clase_filtro_id)

    col_reservas = _obtener_coleccion(base, COLECCION_RESERVAS)
    reserva_existente = col_reservas.find_one({
        "alumno_id": alumno_id,
        "clase_id": str(clase_id),
        "estado": "confirmada",
    })
    if reserva_existente:
        raise ValueError("El alumno ya tiene una reserva confirmada para esta clase")

    clave_idempotencia = idempotency_key or f"reserva-{alumno_id}-{clase_id}"
    try:
        credito_cliente.descontar_credito(
            alumno_id,
            1,
            f"Reserva de clase {clase_id}",
            token=token,
            idempotency_key=clave_idempotencia,
        )
    except Exception as e:
        raise ValueError(f"No se pudo descontar crédito: {e}")

    reserva = {
        "alumno_id": alumno_id,
        "clase_id": str(clase_id),
        "coleccion_clase": coleccion_origen,
        "estado": "confirmada",
        "fecha_reserva": datetime.now().isoformat(),
    }
    resultado = col_reservas.insert_one(reserva)
    reserva.pop("_id", None)

    operacion_cupo = (
        {"$inc": {"cupo_ocupado": 1}}
        if coleccion_origen == COLECCION_OCURRENCIAS
        else {"$inc": {"cupo": -1}}
    )
    col_clase.update_one({"_id": clase_filtro_id}, operacion_cupo)

    return {
        "id": str(resultado.inserted_id),
        **reserva,
    }


def listar_reservas(filtros=None, limite=100, db=None):
    """Lista reservas registradas en MongoDB aplicando filtros opcionales."""
    base = db if db is not None else _obtener_db()
    col_reservas = _obtener_coleccion(base, COLECCION_RESERVAS)
    cursor = col_reservas.find(filtros or {})
    if hasattr(cursor, "limit"):
        cursor = cursor.limit(limite)

    salida = []
    for doc in cursor:
        item = dict(doc)
        item["id"] = str(item.pop("_id", item.get("id", "")))
        salida.append(item)
    return salida
