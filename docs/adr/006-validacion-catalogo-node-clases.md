# ADR 006: Validación de catálogo (sucursal, sala, capacidad y profesor) contra Node.js

## Estado
Aceptado

## Qué se cambió
- Se creó `app/turnos/services/catalogo_cliente.py` para consultar `GET /api/sucursales/:id`, `GET /api/salas/:id` y `GET /api/profesores/:id` en `progIV-tpi-node`.
- Se integró `validar_catalogo_clase()` en `app/turnos/services/validar_solapamiento.py::crear_clase_recurrente()`.
- Se actualizaron las respuestas HTTP en `app/turnos/views/horario_controlador.py::crear_clase_recurrente_view()` para devolver `400` ante entidades inexistentes o `cupo > capacidad` y `503` si Node no responde.
- Se actualizó `API_VERSION` a `"0.5.0"` en `app/config/settings.py`.

## Por qué
`crear_clase_recurrente` aceptaba cualquier `sucursal_id`, `sala_id`, `profesor_id` y `cupo` sin verificar contra la fuente de verdad (`progIV-tpi-node`), incumpliendo la invariante de dominio *"El cupo de una clase nunca excede la capacidad de la sala"* (`docs/modelo.md`).

## Qué se agregó y qué se quitó
- **Se agregó:**
  - `catalogo_cliente.py` con `obtener_recurso()`, `validar_catalogo_clase()`, `DatosCatalogoError` y `CatalogoNoDisponibleError`.
  - Tests unitarios en `tests/dominio/test_clases_recurrentes.py` cubriendo exceso de cupo, sucursal inconsistente, 404 de Node y 503 por caída de red.
- **Se quitó:**
  - No se eliminó código existente; la validación se antepuso a la inserción en MongoDB.

## Pros y contras
- **Pros:**
  - Garantiza consistencia referencial entre Node (catálogo) y Python (horarios) y protege la invariante de capacidad de sala.
  - Usa solo `urllib.request` de la librería estándar, manteniendo `requirements.txt` liviano.
- **Contras:**
  - `POST /api/horarios/clases-recurrentes` pasa a depender de la disponibilidad de `progIV-tpi-node` (mitigado devolviendo `503` con timeout de 5s).
