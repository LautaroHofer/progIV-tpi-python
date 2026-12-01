# Cliente HTTP para comunicarse con la API de Node.js (créditos)
# Usa solo librería estándar de Python para no agregar dependencias.
import json
import os
import urllib.error
import urllib.request
import uuid


def _obtener_url_node():
    return os.getenv("NODE_API_URL", "http://localhost:3000").rstrip("/")


def _post_credito(alumno_id, accion, cantidad, motivo, token=None, idempotency_key=None):
    """Ejecuta una operación de créditos contra la API de Node."""
    url = f"{_obtener_url_node()}/api/creditos/{alumno_id}/{accion}"
    data = json.dumps({"cantidad": cantidad, "motivo": motivo}).encode("utf-8")

    headers = {
        "Content-Type": "application/json",
        "Idempotency-Key": idempotency_key or str(uuid.uuid4()),
    }
    if token:
        headers["Authorization"] = token if token.startswith("Bearer ") else f"Bearer {token}"

    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise Exception(f"Error en {accion} credito: {e.code} {body}")


def descontar_credito(alumno_id, cantidad, motivo, token=None, idempotency_key=None):
    """Descuenta créditos de un alumno llamando a POST /api/creditos/:alumnoId/descontar."""
    return _post_credito(
        alumno_id, "descontar", cantidad, motivo, token=token, idempotency_key=idempotency_key
    )


def devolver_credito(alumno_id, cantidad, motivo, token=None, idempotency_key=None):
    """Devuelve créditos a un alumno llamando a POST /api/creditos/:alumnoId/devolver."""
    return _post_credito(
        alumno_id, "devolver", cantidad, motivo, token=token, idempotency_key=idempotency_key
    )
