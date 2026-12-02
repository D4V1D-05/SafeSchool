# SafeApp 🍎

MVP para prevenir la violencia escolar. **Alumnos**: botón de pánico, denuncia anónima con evidencias, seguimiento por código y chat de soporte. **Profesores**: panel protegido con login (alertas en vivo, bandeja de denuncias y chats).

## Cómo ejecutarlo

### 1. Backend (Python 3.10+)
```bash
cd backend
python -m venv venv
venv\Scripts\activate            # Windows   |   source venv/bin/activate  (Mac/Linux)
pip install -r requirements.txt
copy .env.example .env           # (Mac/Linux: cp)  y edita SAFESCHOOL_ADMIN_PASS
python -m uvicorn main:app --reload --host 0.0.0.0
```
Al primer arranque se crea `safeschool.db` (SQLite) y el profesor inicial con los datos de `.env`.
Si no hay `.env`, el usuario es `profesor` y la contraseña `profesor123` → **cámbiala**.

### 2. Frontend (Node 18+)
```bash
cd frontend
npm install
npm run dev
```
Abre la URL que muestra Vite. El frontend busca la API en el mismo equipo, puerto 8000 (también sirve desde un celular en la misma red: abre `http://IP-DE-TU-PC:5173`). Para otra URL, crea `frontend/.env` con `VITE_API_URL=http://mi-servidor:8000`.

## Login de profesores
- `/profesor` exige sesión; sin ella redirige a `/login`. La sesión dura 8 h (`SAFESCHOOL_SESION_HORAS`).
- Más profesores o cambiar contraseña: `python crear_profesor.py <usuario> "Nombre"`.
- Las contraseñas se guardan con PBKDF2 y los tokens de sesión solo como hash. 5 intentos fallidos bloquean 5 minutos.

## Mapa de emergencias 🗺️
- El croquis del colegio está en `frontend/public/croquis.png`. El alumno **toca su zona** (o la elige de una lista), antes o después de pulsar el botón rojo; el profesor ve un punto que parpadea en esa zona (rojo = pendiente, ámbar = en atención) y puede pulsar «📍 Ver en el mapa» en la tabla.
- Elegir zona es **opcional**: la alerta se envía siempre, aunque no se indique ubicación.
- La ubicación posterior usa una clave secreta que solo recibe quien envió la alerta, así nadie puede mover alertas ajenas.
- **Cambiar el croquis o las zonas:** edita `frontend/src/zonas.js` (coordenadas en píxeles de la imagen) y `ZONAS` en `backend/dominio.py` (mismos ids y nombres; una prueba automática lo vigila). Para ver cómo calzan: `cd frontend && node herramientas/vista-previa-zonas.mjs` y abre el HTML que genera.
- Nota: no se usa GPS porque no distingue aulas dentro de un edificio.

## Arquitectura
| Capa | Archivo |
|---|---|
| Presentación | `frontend/src` (React + Vite + Tailwind). `api.js` centraliza URL, sesión y errores |
| Aplicación (rutas) | `backend/main.py` |
| Dominio (reglas) | `backend/dominio.py`: riesgo, estados, códigos, validación de archivos |
| Seguridad | `backend/seguridad.py` |
| Infraestructura | `backend/database.py` (SQLite) + `modelo_riesgo.pkl` (IA) |

## Reglas importantes
- **Alerta de pánico**: siempre prioridad Alto, con la zona del croquis. Estados: `PENDIENTE → EN ATENCIÓN → CUMPLIDO`.
- **Denuncias**: la IA clasifica Alto/Medio/Bajo; palabras de peligro grave (armas, golpes, amenazas, autolesión…) fuerzan **Alto**. Estados: `RECIBIDA → EN ATENCIÓN → CUMPLIDO`. Código `SCH-XXXXX`.
- **Evidencias**: máx. 5 archivos de 25 MB; fotos JPG/PNG/WEBP/GIF (se les **borran EXIF/GPS**) y videos MP4/WEBM/MOV. Se valida el contenido real (no solo la extensión) y se guardan con nombre aleatorio. *Los videos no se limpian de metadatos.*
- **Seguimiento**: el alumno solo ve código, fecha y estado, nunca el contenido.

## Pruebas
```bash
cd backend
python -m unittest discover -s tests -v     # lógica interna (no necesita el servidor)
python probar_servidor.py [usuario] [clave] # con el servidor encendido: prueba todo de punta a punta
```
