# TP Programación IV - Backend Python (Horarios y Turnos)

API en Python con Django encargada del módulo de **Horarios, Turnos y Lista de Espera** (clases recurrentes, generación de grilla horaria con manejo de DST, excepciones, reservas y lista de espera) para el sistema de gestión de turnos de pilates y bienestar.

El módulo de **Usuarios, Catálogo y Créditos** corre en paralelo en el repositorio de Node.js (`progIV-tpi-node`), conectado por red interna de Docker.

## Integrantes (Grupo 1 - Comisión 2)
- Lautaro Hofer
- Erick Vicentin
- Santiago Nickisch

---

## 1. Requisitos previos

Para levantar todo el entorno completo (ambas APIs + MongoDB + Emulador de Firestore) solo hace falta instalar Git y Docker:

- **Git:** Descargar desde [git-scm.com/downloads](https://git-scm.com/downloads) (en Windows incluye **Git Bash**, útil para correr los mismos comandos que en Linux/macOS).
- **Docker y Docker Compose v2:**
  - **Windows:** Instalar [Docker Desktop para Windows](https://docs.docker.com/desktop/setup/install/windows-install/) (con backend WSL 2 habilitado) y abrirlo antes de correr los comandos. Se recomienda usar PowerShell o Git Bash.
  - **macOS:** Instalar [Docker Desktop para Mac](https://docs.docker.com/desktop/setup/install/mac-install/) y verificar que esté abierto (ícono en la barra superior).
  - **Linux:** Instalar [Docker Engine](https://docs.docker.com/engine/install/) y el plugin `docker-compose-plugin`, con el daemon activo (`sudo systemctl start docker`).
- **Python 3.11+** *(opcional, descargar de [python.org](https://www.python.org/downloads/) solo si querés correr los tests unitarios fuera de Docker).*
- **Bruno** *(opcional, descargar de [usebruno.com/downloads](https://www.usebruno.com/downloads) para importar la colección `bruno/` y probar los endpoints con interfaz gráfica).*

---

## 2. Clonado de los repositorios

Como ambas APIs interactúan entre sí, conviene clonar los dos repositorios dentro de una misma carpeta padre:

```bash
mkdir tpi-prog4
cd tpi-prog4

git clone https://github.com/LautaroHofer/progIV-tpi-node.git
git clone https://github.com/LautaroHofer/progIV-tpi-python.git
```

---

## 3. Configuración de variables de entorno

Estando dentro de `tpi-prog4`, copiar el archivo `.env.example` a `.env` en **ambos** repositorios:

**macOS / Linux / Git Bash:**
```bash
cp progIV-tpi-node/.env.example progIV-tpi-node/.env
cp progIV-tpi-python/.env.example progIV-tpi-python/.env
```

**Windows (PowerShell):**
```powershell
Copy-Item progIV-tpi-node\.env.example progIV-tpi-node\.env
Copy-Item progIV-tpi-python\.env.example progIV-tpi-python\.env
```

> **Importante sobre `JWT_SECRET`:** El `docker-compose.yml` de ambos repositorios ya trae un secreto por defecto (`cambiar_en_produccion`) para pruebas locales. Si lo cambiás en `.env`, asegurate de poner **exactamente el mismo `JWT_SECRET`** en `progIV-tpi-node` y `progIV-tpi-python` para que Python pueda validar los tokens JWT emitidos por Node.

---

## 4. Cómo levantar todo el sistema con Docker Compose

### Paso 1: Crear la red compartida (una sola vez)
Desde cualquier carpeta, crear la red externa que conecta ambos contenedores:

```bash
docker network create turnapp_net
```

### Paso 2: Levantar el backend Node.js + Emulador de Firestore
Desde la carpeta `progIV-tpi-node`:

```bash
cd progIV-tpi-node
docker compose up -d --build
```

Esto levanta:
- Emulador de Cloud Firestore en el puerto `8080`.
- API de Node.js en `http://localhost:3000` (accesible como `http://node:3000` dentro de la red Docker).

### Paso 3: Levantar el backend Python + MongoDB
Pasar a la carpeta `progIV-tpi-python` y levantar su stack:

```bash
cd ../progIV-tpi-python
docker compose up -d --build
```

Esto levanta:
- MongoDB en el puerto `27017`.
- API de Django en `http://localhost:8000` (accesible como `http://python:8000` dentro de la red Docker).

### Paso 4: Verificar que ambos servicios respondan
Abrir en el navegador o consultar con `curl`:
- Node: `http://localhost:3000/health`
- Python: `http://localhost:8000/health` y `http://localhost:8000/ready`

### Comandos útiles de Docker
- Ver logs en tiempo real: `docker compose logs -f api`
- Detener y limpiar contenedores (en cada carpeta): `docker compose down`

---

## 5. Creación del usuario administrador inicial

Los tokens JWT son emitidos por Node.js. Por seguridad, `POST /api/auth/register` solo permite el auto-registro de usuarios con rol `alumno`. Con el stack de Node levantado, podés crear el primer usuario administrador en el emulador ejecutando:

```bash
cd ../progIV-tpi-node
docker compose exec api node -e "import('./src/services/authServicio.js').then(m => m.registrarUsuario({ nombre: 'Admin', email: 'admin@turnapp.com', password: 'Password123', rol: 'admin' })).then(u => console.log('Admin creado:', u))"
```

---

## 6. Ejecución de tests (local, con Python 3.11+)

Desde la carpeta `progIV-tpi-python`:

**macOS / Linux:**
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m compileall -q app tests
.venv/bin/python -m unittest tests/test_salud.py tests/seguridad/test_autorizacion.py tests/dominio/test_clases_recurrentes.py tests/dominio/test_excepciones.py tests/dominio/test_generar_grilla.py tests/dominio/test_horario.py tests/dominio/test_reservar_turno.py tests/dominio/test_cancelar_turno.py tests/dominio/test_ocurrencias_y_lista_espera.py tests/integracion/test_turnos_integracion.py tests/concurrencia/test_reservas_concurrencia.py -v
```

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m compileall -q app tests
.venv\Scripts\python -m unittest tests/test_salud.py tests/seguridad/test_autorizacion.py tests/dominio/test_clases_recurrentes.py tests/dominio/test_excepciones.py tests/dominio/test_generar_grilla.py tests/dominio/test_horario.py tests/dominio/test_reservar_turno.py tests/dominio/test_cancelar_turno.py tests/dominio/test_ocurrencias_y_lista_espera.py tests/integracion/test_turnos_integracion.py tests/concurrencia/test_reservas_concurrencia.py -v
```

---

## 7. Endpoints principales (Módulo Horarios y Turnos)

La colección lista para importar y probar se encuentra en `bruno/`.

### Salud y disponibilidad
- `GET /health`, `GET /salud`, `GET /ready`

### Horarios, Excepciones y Grilla
- `GET /api/horarios/` (admite filtros `sucursal_id`, `sala_id`, `profesor_id`, `estado`, `desde`, `hasta`, `limite`)
- `POST /api/horarios/clases-recurrentes` (valida existencia y capacidad contra Node.js)
- `POST /api/horarios/excepciones` (`feriado`, `clase_suspendida`, `cambio_profesor`)
- `POST /api/horarios/generar-grilla`

### Turnos y Lista de Espera
- `GET /api/turnos/`
- `POST /api/turnos/reservar` (descuenta crédito en Node.js con `Idempotency-Key`)
- `POST /api/turnos/<id>/cancelar` (devuelve crédito en Node.js y promueve lista de espera)
- `POST /api/lista-espera/`
- `GET /api/lista-espera/<clase_id>`

## Documentación adicional
- `docs/guia-pruebas.md` — Guía paso a paso para probar la app y la integración entre Node y Python
- `docs/api.md` — Endpoints (Horarios y Turnos)
- `docs/modelo.md` — Modelo de dominio
- `docs/autenticacion-jwt.md` — Esquema de autenticación JWT compartido
- `docs/mediciones.md` — Informe de medición
- `docs/adr/` — Decisiones de arquitectura
