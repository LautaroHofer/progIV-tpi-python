# ADR 004: Red compartida en Docker Compose y alineación de variables entre APIs

## Estado
Aceptado

## Qué se cambió
- Se agregó una red externa compartida (`turnapp_net`) en `docker-compose.yml` con el alias de red `python` para el servicio `api` de Django.
- Se alineó el valor por defecto de `JWT_SECRET` a `${JWT_SECRET:-cambiar_en_produccion}` en `docker-compose.yml` y `.env.example`.
- Se actualizó `.env.example` reemplazando variables obsoletas de PostgreSQL por `MONGO_URI` y `MONGO_DB_NAME`.
- Se incorporó `API_VERSION = "0.3.0"` en `app/config/settings.py` y se expuso en `/health`.

## Por qué
Ambos microservicios (`progIV-tpi-node` y `progIV-tpi-python`) utilizan `docker-compose.yml` independientes y ambos llamaban `api` a su servicio principal. Para que `NODE_API_URL=http://node:3000` y `PYTHON_API_URL=http://python:8000` resuelvan entre contenedores y los tokens JWT `HS256` validen sin desfasajes por defecto, era necesario compartir red con alias diferenciados y unificar el secreto por defecto. Además, `.env.example` aún reflejaba la configuración previa a ADR 002 (PostgreSQL).

## Qué se agregó y qué se quitó
- **Se agregó:**
  - Red externa `turnapp_net` y alias `python` en `docker-compose.yml`.
  - `MONGO_URI` y `MONGO_DB_NAME` en `.env.example`.
  - `API_VERSION` en `app/config/settings.py` y en la respuesta de `/health` (`app/config/urls.py`).
- **Se quitó:**
  - Las variables de PostgreSQL (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`) de `.env.example`.
  - El default con guiones `cambiar-en-produccion` en `JWT_SECRET` (unificado a `cambiar_en_produccion`).

## Pros y contras
- **Pros:**
  - Resolución DNS directa entre contenedores (`http://node:3000` ↔ `http://python:8000`) manteniendo `mongo` aislado en la red `default` de Python.
  - `.env.example` consistente con MongoDB (ADR 002) y con el `JWT_SECRET` por defecto de Node.
- **Contras:**
  - Requiere ejecutar `docker network create turnapp_net` una única vez en el host antes de levantar cualquiera de los dos stacks.
