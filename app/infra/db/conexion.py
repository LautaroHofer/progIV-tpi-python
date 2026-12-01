# Compatibilidad de acceso a base de datos (MongoDB mediante PyMongo - ADR 002)
from app.infra.db.mongo import obtener_db_mongo


def obtener_conexion():
    """Retorna la instancia de base de datos MongoDB configurada."""
    return obtener_db_mongo()
