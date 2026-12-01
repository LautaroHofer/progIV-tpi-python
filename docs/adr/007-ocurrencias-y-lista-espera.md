# ADR 007: Reservas sobre `ocurrencias_horarios`, listado de turnos y lista de espera

## Estado
Aceptado

## Qué se cambió
- `reservar_turno.py` y `cancelar_turno.py` ahora operan sobre `ocurrencias_horarios` (`cupo_ocupado` / `cupo_total`, `inicio_utc`, `estado != "cancelada"`), manteniendo compatibilidad con `clases_recurrentes`.
- Se implementó `listar_reservas()` y la vista `GET /api/turnos/` en `turno_controlador.py` con filtrado por `alumnoId` del JWT para alumnos (anti-IDOR) y filtros opcionales para `admin`/`recepcionista`.
- Se implementó `lista_espera_servicio.py` y las vistas/rutas reales de `/api/lista-espera/` (`POST /`, `GET /<str:clase_id>`), además de la promoción automática del primer alumno en espera al cancelar una reserva.
- Se actualizó `API_VERSION` a `"0.6.0"` en `app/config/settings.py`.

## Por qué
Las reservas y cancelaciones modificaban el cupo base de `clases_recurrentes` en lugar de las ocurrencias generadas por la grilla (`ocurrencias_horarios`), y tanto `GET /api/turnos/` como `/api/lista-espera/` seguían devolviendo placeholders sin persistencia ni autenticación.

## Qué se agregó y qué se quitó
- **Se agregó:**
  - Soporte de `ocurrencias_horarios` y `listar_reservas()` en `reservar_turno.py`.
  - `_promover_lista_espera()` en `cancelar_turno.py`.
  - `app/turnos/services/lista_espera_servicio.py`, rutas `<str:clase_id>` y autenticación en `lista_espera_controlador.py`.
  - Suite `tests/dominio/test_ocurrencias_y_lista_espera.py` y requests en `bruno/Turnos/Listar Turnos.bru` y `bruno/ListaEspera/`.
- **Se quitó:**
  - Los placeholders sin persistencia ni autenticación en `listar_turnos` y `lista_espera_controlador.py`.

## Pros y contras
- **Pros:**
  - Alinea todo el ciclo de vida de turnos (grilla → reserva → lista de espera → cancelación con promoción y devolución de crédito) con el modelo de dominio.
  - Mantiene retrocompatibilidad con los tests existentes de `clases_recurrentes`.
- **Contras:**
  - La promoción desde lista de espera marca la entrada como `promovido` para su notificación, sin descontar crédito automáticamente hasta que el alumno confirme o se implemente el notificador externo.
