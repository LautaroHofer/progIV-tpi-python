# ADR 008: Limpieza de remanentes de PostgreSQL y reemplazo de tests placeholder

## Estado
Aceptado

## Qué se cambió
- Se actualizó `app/config/env.py` para validar `MONGO_URI`, `MONGO_DB_NAME`, `NODE_API_URL` y `JWT_SECRET`.
- Se actualizó `app/infra/db/conexion.py` para delegar en `obtener_db_mongo()` y se eliminó `psycopg2-binary` de `requirements.txt`.
- Se reemplazaron los 3 archivos de test placeholder (`tests/test_salud.py`, `tests/integracion/test_turnos_integracion.py` y `tests/concurrencia/test_reservas_concurrencia.py`) por suites `unittest.TestCase` reales.
- Se actualizó `API_VERSION` a `"0.6.1"` en `app/config/settings.py`.

## Por qué
Tras la migración a MongoDB (ADR 002), aún quedaban dependencias y validaciones heredadas de PostgreSQL (`psycopg2-binary`, `DB_HOST`, `DB_PORT`, etc.), así como 3 archivos de test en formato placeholder (`assert True`) que no ejecutaban validaciones reales.

## Qué se agregó y qué se quitó
- **Se agregó:**
  - Tests de salud y entorno en `tests/test_salud.py`.
  - Test de integración completo (clase → grilla → reserva → cancelación) en `tests/integracion/test_turnos_integracion.py`.
  - Test de concurrencia sobre cupos en `tests/concurrencia/test_reservas_concurrencia.py`.
- **Se quitó:**
  - `psycopg2-binary` de `requirements.txt`, la conexión `psycopg2` de `app/infra/db/conexion.py` y las variables `DB_*` de `app/config/env.py`.

## Pros y contras
- **Pros:**
  - Elimina dependencias nativas innecesarias de PostgreSQL en builds Docker/CI.
  - Todo el directorio `tests/` queda cubierto con suites `unittest` reales y ejecutables.
- **Contras:**
  - El test de concurrencia usa un mock sincronizado en memoria; las pruebas contra un cluster MongoDB real siguen ejecutándose en entorno Docker/E2E.
