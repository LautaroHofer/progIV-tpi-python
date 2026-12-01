# Servicio de Lista de Espera (MongoDB)
from datetime import datetime
from bson import ObjectId

COLECCION_OCURRENCIAS = "ocurrencias_horarios"
COLECCION_CLASES = "clases_recurrentes"
COLECCION_RESERVAS = "reservas"
COLECCION_LISTA_ESPERA = "lista_espera"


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


def _verificar_clase_llena(base, clase_id):
    clase_filtro_id = _normalizar_id(clase_id)

    col_ocurrencias = _obtener_coleccion(base, COLECCION_OCURRENCIAS)
    if col_ocurrencias is not None:
        ocurrencia = col_ocurrencias.find_one({"_id": clase_filtro_id})
        if ocurrencia is not None:
            if ocurrencia.get("estado") == "cancelada":
                raise ValueError("La clase está cancelada")
            if ocurrencia.get("cupo_ocupado", 0) < ocurrencia.get("cupo_total", 0):
                raise ValueError("La clase todavía tiene cupo disponible; podés reservar directamente")
            return

    col_clases = _obtener_coleccion(base, COLECCION_CLASES)
    if col_clases is not None:
        clase = col_clases.find_one({"_id": clase_filtro_id})
        if clase is not None:
            if clase.get("cupo", 0) > 0:
                raise ValueError("La clase todavía tiene cupo disponible; podés reservar directamente")
            return

    raise ValueError("Clase no encontrada")


def unirse_a_lista_espera(alumno_id, clase_id, db=None):
    """Agrega un alumno a la lista de espera de una clase sin cupo."""
    base = db if db is not None else _obtener_db()
    _verificar_clase_llena(base, clase_id)

    col_reservas = _obtener_coleccion(base, COLECCION_RESERVAS)
    if col_reservas is not None and col_reservas.find_one({
        "alumno_id": alumno_id,
        "clase_id": str(clase_id),
        "estado": "confirmada",
    }):
        raise ValueError("El alumno ya tiene una reserva confirmada para esta clase")

    col_espera = _obtener_coleccion(base, COLECCION_LISTA_ESPERA)
    ya_en_espera = col_espera.find_one({
        "alumno_id": alumno_id,
        "clase_id": str(clase_id),
        "estado": "esperando",
    })
    if ya_en_espera:
        raise ValueError("El alumno ya está en la lista de espera para esta clase")

    existentes = list(col_espera.find({"clase_id": str(clase_id), "estado": "esperando"}))
    posicion = max((item.get("posicion", 0) for item in existentes), default=0) + 1

    entrada = {
        "clase_id": str(clase_id),
        "alumno_id": alumno_id,
        "posicion": posicion,
        "estado": "esperando",
        "creado_en": datetime.now().isoformat(),
    }
    resultado = col_espera.insert_one(entrada)
    entrada.pop("_id", None)
    return {
        "id": str(resultado.inserted_id),
        **entrada,
    }


def listar_lista_espera(clase_id, db=None):
    """Lista los alumnos en espera para una clase ordenados por posición."""
    base = db if db is not None else _obtener_db()
    col_espera = _obtener_coleccion(base, COLECCION_LISTA_ESPERA)
    entradas = list(col_espera.find({"clase_id": str(clase_id), "estado": "esperando"}))
    entradas.sort(key=lambda item: item.get("posicion", 0))

    salida = []
    for item in entradas:
        copia = dict(item)
        copia["id"] = str(copia.pop("_id", copia.get("id", "")))
        salida.append(copia)
    return salida
