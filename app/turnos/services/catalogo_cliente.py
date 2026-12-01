# Cliente HTTP para validar entidades de catálogo en la API de Node.js
import json
import os
import urllib.error
import urllib.request


class DatosCatalogoError(ValueError):
    """Se lanza cuando una entidad no existe o el cupo/sucursal es inconsistente."""


class CatalogoNoDisponibleError(Exception):
    """Se lanza cuando la API de Node no responde o devuelve error de servidor."""


def _obtener_url_node():
    return os.getenv("NODE_API_URL", "http://localhost:3000").rstrip("/")


def obtener_recurso(recurso, recurso_id):
    """Consulta GET /api/{recurso}/{recurso_id} en Node.js."""
    url = f"{_obtener_url_node()}/api/{recurso}/{recurso_id}"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise DatosCatalogoError(f"{recurso[:-1].capitalize()} '{recurso_id}' no encontrado")
        raise CatalogoNoDisponibleError(f"Error consultando {recurso} en Node: HTTP {exc.code}")
    except (urllib.error.URLError, TimeoutError) as exc:
        raise CatalogoNoDisponibleError(f"No se pudo conectar con Node para validar {recurso}: {exc}")


def validar_catalogo_clase(sucursal_id, sala_id, profesor_id, cupo):
    """Valida sucursal, sala, profesor y capacidad contra la API de Node.js."""
    obtener_recurso("sucursales", sucursal_id)
    sala = obtener_recurso("salas", sala_id)

    sucursal_sala = sala.get("sucursalId")
    if sucursal_sala and sucursal_sala != sucursal_id:
        raise DatosCatalogoError("La sala indicada no pertenece a la sucursal seleccionada")

    capacidad = sala.get("capacidad")
    if isinstance(capacidad, int) and cupo > capacidad:
        raise DatosCatalogoError(
            f"El cupo ({cupo}) supera la capacidad máxima de la sala ({capacidad})"
        )

    obtener_recurso("profesores", profesor_id)
