# Caso de uso: Cancelar turno (conectado a ocurrencias_horarios y lista de espera)
from datetime import datetime, timedelta
from bson import ObjectId
from app.turnos.services import credito_cliente

COLECCION_OCURRENCIAS = "ocurrencias_horarios"
COLECCION_CLASES = "clases_recurrentes"
COLECCION_RESERVAS = "reservas"
COLECCION_LISTA_ESPERA = "lista_espera"

VENTANA_CANCELACION_HORAS = 4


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


def _dentro_de_ventana_cancelacion(fecha_inicio):
    if not fecha_inicio:
        return True
    if isinstance(fecha_inicio, str):
        fecha_inicio = datetime.fromisoformat(fecha_inicio)
    ahora = datetime.now(fecha_inicio.tzinfo) if fecha_inicio.tzinfo else datetime.now()
    return (fecha_inicio - ahora) > timedelta(hours=VENTANA_CANCELACION_HORAS)


def _buscar_clase_asociada(base, reserva):
    clase_filtro_id = _normalizar_id(reserva["clase_id"])
    preferida = reserva.get("coleccion_clase")
    orden = (
        [preferida]
        if preferida in (COLECCION_OCURRENCIAS, COLECCION_CLASES)
        else [COLECCION_OCURRENCIAS, COLECCION_CLASES]
    )

    for nombre in orden:
        col = _obtener_coleccion(base, nombre)
        if col is not None:
            doc = col.find_one({"_id": clase_filtro_id})
            if doc is not None:
                return nombre, col, clase_filtro_id, doc

    raise ValueError("Clase asociada no encontrada")


def _promover_lista_espera(base, clase_id):
    col_espera = _obtener_coleccion(base, COLECCION_LISTA_ESPERA)
    if col_espera is None:
        return None

    candidatos = list(col_espera.find({"clase_id": str(clase_id), "estado": "esperando"}))
    if not candidatos:
        return None

    candidatos.sort(key=lambda item: item.get("posicion", 0))
    siguiente = candidatos[0]
    col_espera.update_one(
        {"_id": siguiente["_id"]},
        {"$set": {"estado": "promovido", "fecha_promocion": datetime.now().isoformat()}},
    )
    return siguiente.get("alumno_id")


def cancelar_turno(reserva_id, db=None, token=None, idempotency_key=None):
    """Cancela una reserva, devuelve el crédito y promueve lista de espera si aplica."""
    base = db if db is not None else _obtener_db()
    reserva_filtro_id = _normalizar_id(reserva_id)
    col_reservas = _obtener_coleccion(base, COLECCION_RESERVAS)

    reserva = col_reservas.find_one({"_id": reserva_filtro_id})
    if not reserva:
        raise ValueError("Reserva no encontrada")

    if reserva.get("estado") == "cancelada":
        raise ValueError("La reserva ya está cancelada")

    coleccion_origen, col_clase, clase_filtro_id, clase = _buscar_clase_asociada(base, reserva)
    fecha_referencia = clase.get("inicio_utc") or clase.get("fecha_inicio")
    if not _dentro_de_ventana_cancelacion(fecha_referencia):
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

    col_reservas.update_one(
        {"_id": reserva_filtro_id},
        {"$set": {"estado": "cancelada", "fecha_cancelacion": datetime.now().isoformat()}},
    )

    operacion_cupo = (
        {"$inc": {"cupo_ocupado": -1}}
        if coleccion_origen == COLECCION_OCURRENCIAS
        else {"$inc": {"cupo": 1}}
    )
    col_clase.update_one({"_id": clase_filtro_id}, operacion_cupo)

    promovido = _promover_lista_espera(base, reserva["clase_id"])

    respuesta = {
        "id": str(reserva_id),
        "estado": "cancelada",
        "credito_devuelto": True,
    }
    if promovido:
        respuesta["promovido_lista_espera"] = promovido
    return respuesta
