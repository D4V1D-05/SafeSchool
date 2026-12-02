// Cliente único de la API: URL base, sesión del profesor y manejo de errores.

// Por defecto usa el mismo equipo desde el que se abrió la web (puerto 8000), así
// también funciona desde un celular en la red local. Se puede fijar con VITE_API_URL.
export const BASE_URL = (
  import.meta.env.VITE_API_URL || `http://${window.location.hostname}:8000`
).replace(/\/$/, '');

const CLAVE_SESION = 'safeschool_sesion';

// Límites de archivos (deben coincidir con backend/dominio.py)
export const MAX_ARCHIVOS = 5;
export const MAX_MB_ARCHIVO = 25;

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

// ---- Sesión del profesor (token + nombre) ----
export const obtenerSesion = () => {
  try {
    return JSON.parse(localStorage.getItem(CLAVE_SESION)) || null;
  } catch {
    return null;
  }
};
export const getToken = () => obtenerSesion()?.token || null;
export const guardarSesion = (sesion) => {
  try {
    localStorage.setItem(CLAVE_SESION, JSON.stringify(sesion));
  } catch (e) {
    console.error('No se pudo guardar la sesión', e);
  }
};
export const borrarSesion = () => {
  try {
    localStorage.removeItem(CLAVE_SESION);
  } catch {
    /* sin almacenamiento disponible */
  }
};

export const urlArchivo = (nombre) => `${BASE_URL}/uploads/${encodeURIComponent(nombre)}`;

const mensajeDeError = (datos, status) => {
  const detalle = datos?.detail;
  if (typeof detalle === 'string') return detalle;
  if (Array.isArray(detalle) && detalle[0]?.msg) return detalle[0].msg; // errores 422 de FastAPI
  return `El servidor respondió con un error (${status}).`;
};

/**
 * api('/api/ruta', { method, body, auth })
 *  - body: objeto (se envía como JSON) o FormData
 *  - auth: true => envía el token del profesor; si el servidor responde 401 se cierra la sesión
 * Lanza ApiError con un mensaje listo para mostrar al usuario.
 */
export async function api(ruta, { method = 'GET', body, auth = false } = {}) {
  const headers = {};
  const opciones = { method, headers };

  if (auth) {
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }
  if (body instanceof FormData) {
    opciones.body = body; // el navegador pone el Content-Type con su boundary
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    opciones.body = JSON.stringify(body);
  }

  let respuesta;
  try {
    respuesta = await fetch(`${BASE_URL}${ruta}`, opciones);
  } catch {
    throw new ApiError(
      'No se pudo conectar con el servidor. Revisa tu conexión o avisa a un adulto.',
      0
    );
  }

  let datos = null;
  try {
    datos = await respuesta.json();
  } catch {
    /* respuesta sin cuerpo JSON */
  }

  if (!respuesta.ok) {
    if (respuesta.status === 401 && auth) {
      borrarSesion();
      window.dispatchEvent(new Event('safeschool:sesion-expirada'));
    }
    throw new ApiError(mensajeDeError(datos, respuesta.status), respuesta.status);
  }
  return datos;
}
