# Guía de Pruebas Funcionales y de Integración (Node.js + Python)

Este documento detalla los pasos para probar la aplicación completa una vez levantados ambos contenedores (`progIV-tpi-node` en el puerto `3000` y `progIV-tpi-python` en el puerto `8000`), haciendo foco en los puntos donde ambas APIs se comunican entre sí.

Las pruebas se pueden ejecutar importando las colecciones `progIV-tpi-node/bruno` y `progIV-tpi-python/bruno` en **Bruno** (seleccionando el environment `Local` en ambas) o directamente desde la terminal con `curl`.

---

## Resumen de integraciones entre Node.js y Python

| Flujo | Origen -> Destino | Qué ocurre entre ambas APIs |
| :--- | :--- | :--- |
| Autenticación compartida | Node -> Python | Node emite el JWT (`HS256`) en `/api/auth/login` con `sub`, `rol` y `alumnoId`. Python lo valida localmente en cada endpoint protegido. |
| Validación de catálogo y capacidad | Python -> Node | Al crear una clase recurrente, Python consulta `GET /api/sucursales/:id`, `GET /api/salas/:id` y `GET /api/profesores/:id` en Node para verificar existencia, pertenencia de la sala a la sucursal y que `cupo <= capacidad`. |
| Descuento de crédito al reservar | Python -> Node | Al reservar un turno en Python, Python llama a `POST /api/creditos/:alumnoId/descontar` en Node reenviando el JWT y el header `Idempotency-Key`. |
| Devolución de crédito al cancelar | Python -> Node | Al cancelar un turno dentro de la ventana (4 horas antes), Python llama a `POST /api/creditos/:alumnoId/devolver` en Node, libera el cupo y promueve al primer alumno en lista de espera. |

---

## Paso 1: Verificar que ambos servicios estén activos

```bash
curl http://localhost:3000/health
curl http://localhost:8000/health
```

Ambos deben responder HTTP `200` con `"estado": "ok"`.

---

## Paso 2: Login de Administrador y validación de JWT entre APIs

1. Con el administrador creado en el paso 5 del `README.md`, iniciar sesión en **Node**:

```bash
curl -s -X POST http://localhost:3000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@turnapp.com","password":"Password123"}'
```

Guardar el `token` devuelto (en Bruno se guarda automáticamente en la variable `{{token}}`; en terminal se puede exportar como `TOKEN_ADMIN`).

2. **Prueba de seguridad en registro:** intentar registrar un `admin` sin token devuelve `403`:

```bash
curl -i -X POST http://localhost:3000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"nombre":"Test","email":"no@turnapp.com","password":"Password123","rol":"admin"}'
```

---

## Paso 3: Crear roles operativos y catálogo base (Node)

Con el token de `admin` (`Authorization: Bearer $TOKEN_ADMIN`):

1. **Crear un usuario `recepcionista`:**
```bash
curl -s -X POST http://localhost:3000/api/auth/register \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN_ADMIN" \
  -d '{"nombre":"Recep","email":"recep@turnapp.com","password":"Password123","rol":"recepcionista"}'
```

2. **Crear Sucursal, Sala (capacidad 1 para probar lista de espera) y Profesor:**
```bash
# Sucursal (guardar el "id" devuelto como SUCURSAL_ID)
curl -s -X POST http://localhost:3000/api/sucursales \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN_ADMIN" \
  -d '{"nombre":"Sucursal Centro","direccion":"Av. Principal 123","zonaHoraria":"America/Argentina/Buenos_Aires"}'

# Sala con capacidad = 1 (guardar "id" como SALA_ID)
curl -s -X POST http://localhost:3000/api/salas \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN_ADMIN" \
  -d '{"sucursalId":"<SUCURSAL_ID>","nombre":"Sala Reformer 1","capacidad":1}'

# Profesor (guardar "id" como PROFESOR_ID)
curl -s -X POST http://localhost:3000/api/profesores \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN_ADMIN" \
  -d '{"nombre":"Laura Méndez","email":"laura@turnapp.com"}'
```

*(También se pueden probar `GET`, `PUT` y `DELETE` sobre `/api/sucursales`, `/api/salas`, `/api/profesores` y `/api/planes`.)*

---

## Paso 4: Registro de Alumnos, carga de créditos y control anti-IDOR (Node)

1. **Registrar dos alumnos de forma pública** (sin token):
```bash
curl -s -X POST http://localhost:3000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"nombre":"Alumno Uno","email":"alumno1@turnapp.com","password":"Password123"}'

curl -s -X POST http://localhost:3000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"nombre":"Alumno Dos","email":"alumno2@turnapp.com","password":"Password123"}'
```

2. **Iniciar sesión con ambos alumnos** (`POST http://localhost:3000/api/auth/login`) y guardar `TOKEN_ALU1`, `ALU1_ID` (`usuario.alumnoId`), `TOKEN_ALU2` y `ALU2_ID`.

3. **Cargar 2 créditos a cada alumno** (usando el token de `admin` o `recepcionista`):
```bash
curl -s -X POST http://localhost:3000/api/creditos/<ALU1_ID>/agregar \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN_ADMIN" \
  -d '{"cantidad":2,"motivo":"Pack inicial"}'

curl -s -X POST http://localhost:3000/api/creditos/<ALU2_ID>/agregar \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN_ADMIN" \
  -d '{"cantidad":2,"motivo":"Pack inicial"}'
```

4. **Verificar control anti-IDOR:** si Alumno 1 intenta consultar el perfil o los créditos de Alumno 2 (`GET /api/alumnos/<ALU2_ID>` o `GET /api/creditos/<ALU2_ID>`), Node responde `403 PROHIBIDO`.

---

## Paso 5: Crear clase recurrente y generar grilla (Python -> Node)

En este paso se comprueba la **primera conexión Python -> Node**: Python valida contra Node que la sucursal, la sala y el profesor existan y que el cupo no supere la capacidad de la sala.

Usar un `dia_semana` próximo (por ejemplo el día de la semana de pasado mañana: `0` = lunes a `6` = domingo) y el token de `admin`:

1. **Prueba de rechazo por exceso de capacidad (`cupo: 5` en sala de `capacidad: 1`):**
```bash
curl -i -X POST http://localhost:8000/api/horarios/clases-recurrentes \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN_ADMIN" \
  -d '{
    "sucursal_id": "<SUCURSAL_ID>",
    "sala_id": "<SALA_ID>",
    "profesor_id": "<PROFESOR_ID>",
    "actividad": "Pilates Reformer",
    "dia_semana": 2,
    "hora_inicio": "18:00",
    "hora_fin": "19:00",
    "zona_horaria": "America/Argentina/Buenos_Aires",
    "cupo": 5
  }'
```
Debe devolver `400` indicando que el cupo supera la capacidad máxima de la sala (`1`).

2. **Crear la clase con `cupo: 1`:** repetir el mismo request con `"cupo": 1`. Debe devolver `201`.

3. **Generar la grilla de ocurrencias y consultar horarios:**
```bash
curl -s -X POST http://localhost:8000/api/horarios/generar-grilla \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN_ADMIN" \
  -d '{"meses": 1, "sucursal_id": "<SUCURSAL_ID>"}'

curl -s "http://localhost:8000/api/horarios/?sucursal_id=<SUCURSAL_ID>"
```
De la respuesta de `GET /api/horarios/`, tomar el `id` de la primera ocurrencia (`OCURRENCIA_ID`) cuya fecha sea al menos dentro de más de 4 horas (para poder probar luego la cancelación en término).

*(Opcional: también se puede registrar un feriado, suspensión o suplencia en `POST /api/horarios/excepciones` antes de regenerar la grilla; el endpoint `generar-grilla` es idempotente.)*

---

## Paso 6: Reservar turno y verificar descuento de crédito (Python -> Node)

En este paso se comprueba la **segunda conexión Python -> Node**: Python verifica el cupo en MongoDB y descuenta 1 crédito en Node de forma idempotente.

1. **Alumno 1 reserva el turno en Python:**
```bash
curl -s -X POST http://localhost:8000/api/turnos/reservar \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN_ALU1" \
  -H "Idempotency-Key: reserva-prueba-1" \
  -d '{"clase_id": "<OCURRENCIA_ID>"}'
```
Guardar el `id` de la reserva (`RESERVA_ID`). Debe devolver `201`.

2. **Verificar en Node que el saldo bajó de `2` a `1`:**
```bash
curl -s http://localhost:3000/api/creditos/<ALU1_ID> \
  -H "Authorization: Bearer $TOKEN_ALU1"
```

3. **Consultar los turnos del alumno en Python:**
```bash
curl -s http://localhost:8000/api/turnos/ \
  -H "Authorization: Bearer $TOKEN_ALU1"
```

---

## Paso 7: Lista de espera al agotarse el cupo (Python)

1. **Alumno 2 intenta reservar la misma clase** (que tiene `cupo: 1`, ya ocupado):
```bash
curl -i -X POST http://localhost:8000/api/turnos/reservar \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN_ALU2" \
  -H "Idempotency-Key: reserva-prueba-2" \
  -d '{"clase_id": "<OCURRENCIA_ID>"}'
```
Debe devolver `400` (`No hay cupo disponible para esta clase`) y **no** descontar crédito a Alumno 2.

2. **Alumno 2 se une a la lista de espera y se consulta:**
```bash
curl -s -X POST http://localhost:8000/api/lista-espera/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN_ALU2" \
  -d '{"clase_id": "<OCURRENCIA_ID>"}'

curl -s http://localhost:8000/api/lista-espera/<OCURRENCIA_ID> \
  -H "Authorization: Bearer $TOKEN_ALU2"
```
Debe devolver `201` con `"posicion": 1` y luego listarlo en espera.

---

## Paso 8: Cancelar turno, devolución de crédito y promoción (Python -> Node)

En este paso se comprueba la **tercera conexión Python -> Node**: Python valida la ventana de cancelación (> 4 horas antes), devuelve 1 crédito en Node, libera el cupo y promueve al primer alumno de la lista de espera.

1. **Alumno 1 cancela su reserva:**
```bash
curl -s -X POST http://localhost:8000/api/turnos/<RESERVA_ID>/cancelar \
  -H "Authorization: Bearer $TOKEN_ALU1" \
  -H "Idempotency-Key: cancelar-prueba-1"
```
La respuesta devuelve `"estado": "cancelada"`, `"credito_devuelto": true` y `"promovido_lista_espera": "<ALU2_ID>"`.

2. **Verificar en Node que el crédito fue reintegrado (saldo vuelve de `1` a `2`):**
```bash
curl -s http://localhost:3000/api/creditos/<ALU1_ID> \
  -H "Authorization: Bearer $TOKEN_ALU1"
```
