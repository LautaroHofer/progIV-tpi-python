# ADR 005: Corrección de integración Turnos–Créditos con Node.js

## Estado
Aceptado

## Qué se cambió
- En `app/turnos/views/turno_controlador.py`, se corrigió la colisión de nombres entre las vistas (`reservar_turno`, `cancelar_turno`) y los servicios importados, se extrajo el JWT `Bearer` y el header `Idempotency-Key` de la petición, y se priorizó `request.usuario.get("alumnoId") or request.usuario.get("sub")`.
- En `app/turnos/services/credito_cliente.py`, se unificó el envío HTTP en `_post_credito()` enviando `Authorization: Bearer <token>` e `Idempotency-Key`, y se reemplazó la llamada a `/agregar` por `/api/creditos/:alumnoId/devolver` en cancelaciones.
- En `app/turnos/validators/reserva_validator.py`, `cancelar_validator.py` y `app/turnos/routes/rutas_turnos.py`, se cambiaron los IDs de `int` a `str` no vacío (`<str:id>/cancelar`) y se hizo opcional `alumno_id` en el body.
- En `app/turnos/services/reservar_turno.py` y `cancelar_turno.py`, se normalizaron los IDs con `bson.ObjectId` cuando corresponde y se soportaron fechas con o sin zona horaria en la ventana de cancelación.
- Se actualizó `API_VERSION` a `"0.4.0"` en `app/config/settings.py` y se agregaron los requests en `bruno/Turnos/`.

## Por qué
Tras el merge de `feat/python-reservas-reales`, la ejecución real contra `progIV-tpi-node` fallaba por recursión en las vistas de `turno_controlador.py`, ausencia de `Authorization` e `Idempotency-Key` en las llamadas a `/api/creditos/*`, uso de `/agregar` (restringido a `admin`/`recepcionista`) en lugar de `/devolver`, uso de `sub` en lugar de `alumnoId`, y validadores restringidos a enteros.

## Qué se agregó y qué se quitó
- **Se agregó:**
  - Helper `_post_credito()`, función `devolver_credito()`, headers `Authorization` e `Idempotency-Key`.
  - Soporte de `ObjectId` y tests HTTP de controlador con `RequestFactory`.
  - Requests `bruno/Turnos/Reservar Turno.bru` y `Cancelar Turno.bru`.
- **Se quitó:**
  - La función duplicada `agregar_credito()` en `credito_cliente.py` y la restricción estricta de IDs enteros en validadores/rutas de turnos.

## Pros y contras
- **Pros:**
  - Permite ejecutar el flujo completo de reserva y cancelación de turnos con descuento/devolución idempotente de créditos en Node.js.
  - Evita regresiones de controlador mediante tests HTTP dedicados.
- **Contras:**
  - Queda pendiente en una iteración posterior migrar las reservas de `clases_recurrentes` hacia ocurrencias específicas en `ocurrencias_horarios`.
