# Peluquería · Aplicación Web de Reservas Online

Aplicación web pensada exclusivamente para los clientes de una peluquería (sin registro, inicio de sesión ni pagos). Permite consultar los servicios, ver el horario semanal, reservar citas en huecos disponibles y consultar o cancelar una reserva mediante su código único.

## Funcionalidades

- **Catálogo de servicios:** muestra los servicios activos con descripción, precio y duración.
- **Horario semanal:** consulta del horario de lunes a domingo con el día actual resaltado.
- **Reserva de citas:** selección de servicio, fecha y franja horaria libre (intervalos de 15 minutos) con generación automática de código de reserva (`CITA-XXXXXX`).
- **Consulta y cancelación:** búsqueda de la cita mediante su código y cancelación online.

### Reglas de negocio

- No se permiten solapamientos entre citas **confirmadas**; las citas **canceladas** liberan su hueco inmediatamente.
- No se muestran huecos ni se permiten reservas en fechas u horas pasadas.
- Las citas solo pueden cancelarse hasta **24 horas antes** de su inicio (se rechaza si faltan `< 24h`).
- Validación estricta de datos del cliente: nombre solo con letras y espacios (no en blanco) y teléfono solo con dígitos (sin espacios ni símbolos).

## Tecnologías utilizadas

### Backend
- **Python 3**
- **FastAPI** (API REST y documentación interactiva con Swagger)
- **Pydantic** (modelos de datos y validaciones)
- **Uvicorn** (servidor ASGI)
- **SQLite (`sqlite3`)** (base de datos relacional ligera)

### Frontend
- **React**
- **Vite**
- **CSS** (estilos propios, sin frameworks externos)

## Estructura del proyecto

```text
aplicación_actividad_1/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # Endpoints FastAPI, CORS e inicialización
│   │   ├── models.py            # Modelos Pydantic y validaciones
│   │   ├── database.py          # Capa SQLite: esquema, seed inicial y consultas
│   │   └── booking_service.py   # Lógica de negocio (huecos, reservas y cancelación)
│   ├── requirements.txt         # Dependencias de Python
│   └── peluqueria.db            # Base de datos SQLite (se crea automáticamente)
├── frontend/
│   ├── index.html
│   ├── package.json
│   └── src/
│       ├── main.jsx             # Punto de entrada de React
│       ├── App.jsx              # Navegación por pestañas y carga inicial
│       ├── api.js               # Cliente HTTP para la API del backend
│       ├── index.css            # Estilos globales y responsivos
│       └── components/
│           ├── ServiceCatalog.jsx
│           ├── WorkingHours.jsx
│           ├── BookingForm.jsx
│           └── BookingLookup.jsx
├── .gitignore
└── README.md
```

### Base de datos (SQLite)

Al arrancar el backend, el archivo `backend/peluqueria.db` se crea automáticamente junto con sus 3 tablas y los datos iniciales:

- **`services`:** catálogo de servicios (`Corte de pelo`, `Barba`, `Corte + Barba`).
- **`working_hours`:** horario semanal (`0 = Lunes` … `6 = Domingo`; L-V `09:30-13:30` y `16:00-20:00`, Sábado `09:30-14:00`, Domingo cerrado).
- **`bookings`:** reservas de clientes con código único, servicio, fecha, hora de inicio/fin, estado (`confirmado` / `cancelado`) y notas opcionales.

## Getting Started

### Requisitos previos

- **Python 3.10+**
- **Node.js 18+** y **npm**

### 1. Clonar el repositorio

```bash
git clone https://github.com/Jocarfl/actividad1_IA.git
cd actividad1_IA
```

### 2. Poner en marcha el Backend

Abre una terminal en la carpeta `backend`:

```bash
cd backend
python -m venv .venv
```

Activa el entorno virtual según tu sistema operativo:

- **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  ```

Instala las dependencias y arranca el servidor:

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

El backend quedará disponible en:
- **API:** http://127.0.0.1:8000
- **Documentación interactiva (Swagger):** http://127.0.0.1:8000/docs

> Si quieres inicializar la base de datos manualmente sin arrancar el servidor, puedes ejecutar `python -m app.database` dentro de `backend/`.

### 3. Poner en marcha el Frontend

Abre una **segunda terminal** en la carpeta `frontend`:

```bash
cd frontend
npm install
npm run dev
```

Abre en tu navegador la URL que indique Vite (por defecto http://localhost:5173).

> Por defecto, el frontend conecta con `http://127.0.0.1:8000`. Si ejecutas el backend en otra dirección o puerto, puedes definir la variable `VITE_API_URL` en un archivo `frontend/.env`.

## Endpoints de la API

| Método | Ruta | Descripción |
| ------ | ---- | ----------- |
| `GET` | `/api/services` | Lista los servicios activos |
| `GET` | `/api/working-hours` | Devuelve el horario semanal completo |
| `GET` | `/api/availability?date=YYYY-MM-DD&service_id=ID` | Devuelve las horas disponibles para una fecha y servicio |
| `POST` | `/api/bookings` | Crea una nueva reserva y devuelve su código único |
| `GET` | `/api/bookings/{booking_code}` | Consulta los detalles de una reserva por su código |
| `PATCH` | `/api/bookings/{booking_code}/cancel` | Cancela una reserva (si faltan al menos 24h) |