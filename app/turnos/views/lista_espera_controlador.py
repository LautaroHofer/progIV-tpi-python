# Controlador / Vistas de Lista de Espera (Django)
import json
from django.http import JsonResponse
from app.turnos.middlewares.auth import requiere_auth, requiere_rol
from app.turnos.validators import validar_reservar_turno
from app.turnos.services.lista_espera_servicio import (
    listar_lista_espera,
    unirse_a_lista_espera,
)


def _parse_body(request):
    if not request.body:
        return {}
    try:
        return json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return None


@requiere_auth
def listar_espera(request, clase_id):
    if request.method != "GET":
        return JsonResponse({"error": "Método no permitido"}, status=405)
    if not isinstance(clase_id, str) or not clase_id.strip():
        return JsonResponse({"error": "clase_id inválido"}, status=400)

    entradas = listar_lista_espera(clase_id.strip())
    return JsonResponse(entradas, safe=False)


@requiere_auth
@requiere_rol(["alumno", "admin"])
def unirse_lista_espera(request):
    if request.method != "POST":
        return JsonResponse({"error": "Método no permitido"}, status=405)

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

    try:
        entrada = unirse_a_lista_espera(alumno_id, datos_validos["clase_id"])
        return JsonResponse(entrada, status=201)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
