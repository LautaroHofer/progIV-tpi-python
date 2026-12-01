# Validación de variables de entorno obligatorias para MongoDB, Node y JWT
import os


def validar_variables_entorno():
    requeridas = ["MONGO_URI", "MONGO_DB_NAME", "NODE_API_URL", "JWT_SECRET"]
    faltantes = [clave for clave in requeridas if not os.getenv(clave)]
    if faltantes:
        raise EnvironmentError(
            f"Faltan variables de entorno obligatorias: {', '.join(faltantes)}"
        )
