import { useEffect, useState } from 'react';
import { Navigate } from 'react-router-dom';
import { api, getToken, borrarSesion } from '../api';

// Solo deja pasar a quien tenga una sesión de profesor válida en el servidor.
const RutaProtegida = ({ children }) => {
  const [estado, setEstado] = useState(getToken() ? 'verificando' : 'sin-sesion');
  const [intento, setIntento] = useState(0);

  useEffect(() => {
    if (!getToken()) return undefined;
    let activo = true;
    api('/api/auth/me', { auth: true })
      .then(() => activo && setEstado('ok'))
      .catch((error) => {
        if (!activo) return;
        if (error.status === 401) {
          borrarSesion();
          setEstado('sin-sesion');
        } else {
          setEstado('sin-conexion');
        }
      });
    return () => {
      activo = false;
    };
  }, [intento]);

  if (estado === 'ok') return children;
  if (estado === 'sin-sesion') return <Navigate to="/login" replace />;

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F5F7FA] px-5 font-sans text-[#1F2933]">
      {estado === 'verificando' ? (
        <p role="status" className="text-lg font-semibold">Verificando sesión…</p>
      ) : (
        <div role="alert" className="max-w-sm rounded-3xl border border-[#8A5300]/40 bg-white p-6 text-center shadow-sm">
          <p className="mb-4 font-semibold text-[#8A5300]">
            ⚠️ No se pudo conectar con el servidor.
          </p>
          <button
            onClick={() => {
              setEstado('verificando');
              setIntento((n) => n + 1);
            }}
            className="rounded-2xl bg-[#eb9b1a] px-6 py-3 font-extrabold text-[#1F2933] transition hover:bg-[#d98f14] active:scale-95"
          >
            Reintentar
          </button>
        </div>
      )}
    </div>
  );
};

export default RutaProtegida;
