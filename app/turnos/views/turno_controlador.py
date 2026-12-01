# Controlador / Vistas de Turnos y Reservas (Django)
import json
from django.http import JsonResponse
from app.turnos.middlewares.auth import requiere_auth, requiere_rol
from app.turnos.validators import validar_reservar_turno, validar_cancelar_turno
from app.turnos.services.reservar_turno import (
    listar_reservas,
    reservar_turno as reservar_turno_servicio,
)
from app.turnos.services.cancelar_turno import cancelar_turno as cancelar_turno_servicio


def _parse_body(request):
    """Intenta parsear el cuerpo de la petición como JSON."""
    if not request.body:
        return {}
    try:
        return json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return None


def _extraer_token(request):
    auth_header = request.META.get("HTTP_AUTHORIZATION", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return None


@requiere_auth
def listar_turnos(request):
    if request.method != "GET":
        return JsonResponse({"error": "Método no permitido"}, status=405)

    rol = request.usuario.get("rol")
    filtros = {}
    if rol in ("admin", "recepcionista"):
        if request.GET.get("alumno_id"):
            filtros["alumno_id"] = request.GET.get("alumno_id")
    else:
        alumno_id = request.usuario.get("alumnoId") or request.usuario.get("sub")
        if not alumno_id:
            return JsonResponse({"error": "No se pudo identificar al alumno en el token"}, status=400)
        filtros["alumno_id"] = alumno_id

    if request.GET.get("estado"):
        filtros["estado"] = request.GET.get("estado")

    turnos = listar_reservas(filtros=filtros)
    return JsonResponse(turnos, safe=False)


@requiere_auth
@requiere_rol(["alumno", "admin"])
def reservar_turno(request):
    data = _parse_body(request)
    if data is None:
        return JsonResponse({"error": "Cuerpo JSON inválido"}, status=400)

    datos_validos, errores = validar_reservar_turno(data)
    if errores:
        return JsonResponse({"error": "Datos inválidos", "detalles": errores}, status=400)

    rol = request.usuario.get("rol")
    alumno_id = (
        datos_validos.get("alumno_id")
        if rol == "admin" and datos_validos.get("alumno_id")
        else (request.usuario.get("alumnoId") or request.usuario.get("sub"))
    )
    if not alumno_id:
        return JsonResponse({"error": "No se pudo identificar al alumno en el token"}, status=400)

    clase_id = datos_validos["clase_id"]
    token = _extraer_token(request)
    idempotency_key = request.META.get("HTTP_IDEMPOTENCY_KEY")

    try:
        reserva = reservar_turno_servicio(
            alumno_id,
            clase_id,
            token=token,
            idempotency_key=idempotency_key,
        )
        return JsonResponse(reserva, status=201)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)


@requiere_auth
@requiere_rol(["alumno", "admin"])
def cancelar_turno(request, id):
    datos_validos, errores = validar_cancelar_turno({"id": id})
    if errores:
        return JsonResponse({"error": "Datos inválidos", "detalles": errores}, status=400)

    token = _extraer_token(request)
    idempotency_key = request.META.get("HTTP_IDEMPOTENCY_KEY")

    try:
        resultado = cancelar_turno_servicio(
            datos_validos["id"],
            token=token,
            idempotency_key=idempotency_key,
        )
        return JsonResponse(resultado)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)
