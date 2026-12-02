import { Link, Navigate, useNavigate } from 'react-router-dom';
import { useState } from 'react';
import { api, getToken, guardarSesion } from '../api';

const Login = () => {
  const navigate = useNavigate();
  const [usuario, setUsuario] = useState('');
  const [password, setPassword] = useState('');
  const [verPassword, setVerPassword] = useState(false);
  const [error, setError] = useState('');
  const [cargando, setCargando] = useState(false);

  // Si ya hay sesión guardada, ir directo al panel (RutaProtegida la valida).
  if (getToken()) return <Navigate to="/profesor" replace />;

  const iniciarSesion = async (e) => {
    e.preventDefault();
    setError('');
    if (!usuario.trim() || !password) {
      setError('Escribe tu usuario y tu contraseña.');
      return;
    }
    setCargando(true);
    try {
      const datos = await api('/api/auth/login', {
        method: 'POST',
        body: { usuario: usuario.trim(), password },
      });
      guardarSesion({ token: datos.token, usuario: datos.usuario, nombre: datos.nombre });
      navigate('/profesor', { replace: true });
    } catch (err) {
      setError(err.message);
      setPassword('');
    } finally {
      setCargando(false);
    }
  };

  const claseInput =
    'w-full rounded-2xl border border-[#1F2933]/15 bg-[#F5F7FA] px-4 py-3 text-[#1F2933] placeholder-[#1F2933]/50 transition ' +
    'focus:border-[#eb9b1a] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#eb9b1a]/30';

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F5F7FA] px-5 py-10 font-sans text-[#1F2933]">
      <main className="w-full max-w-sm">
        <Link
          to="/"
          className="mb-6 inline-flex items-center gap-1 rounded-full bg-[#eb9b1a] px-4 py-2 text-sm font-bold text-[#1F2933] shadow-sm transition hover:bg-[#d98f14] active:scale-95
            focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50 focus-visible:ring-offset-2 focus-visible:ring-offset-[#F5F7FA]"
        >
          <span aria-hidden="true">←</span> Volver al inicio
        </Link>

        <div className="rounded-3xl border border-[#1F2933]/10 bg-white p-6 shadow-sm sm:p-8">
          <div className="mb-6 text-center">
            <span aria-hidden="true" className="text-5xl">🍎</span>
            <h1 className="mt-2 text-2xl font-black tracking-tight text-[#eb9b1a]">Acceso Docente</h1>
            <p className="mt-1 text-sm text-[#1F2933]/70">Ingresa para ver alertas, denuncias y chats.</p>
          </div>

          <form onSubmit={iniciarSesion} className="flex flex-col gap-4" noValidate>
            {error && (
              <p
                role="alert"
                className="rounded-xl border border-[#B3261E]/40 bg-[#B3261E]/10 px-4 py-2 text-sm font-semibold text-[#B3261E]"
              >
                ⚠️ {error}
              </p>
            )}

            <div>
              <label htmlFor="usuario" className="mb-1 block text-sm font-bold">Usuario</label>
              <input
                id="usuario"
                type="text"
                autoComplete="username"
                autoCapitalize="none"
                autoFocus
                value={usuario}
                onChange={(e) => setUsuario(e.target.value)}
                className={claseInput}
              />
            </div>

            <div>
              <label htmlFor="password" className="mb-1 block text-sm font-bold">Contraseña</label>
              <div className="relative">
                <input
                  id="password"
                  type={verPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className={`${claseInput} pr-24`}
                />
                <button
                  type="button"
                  onClick={() => setVerPassword((v) => !v)}
                  aria-pressed={verPassword}
                  className="absolute right-2 top-1/2 -translate-y-1/2 rounded-xl px-3 py-1.5 text-xs font-bold text-[#1F2933] transition hover:bg-[#1F2933]/10
                    focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50"
                >
                  {verPassword ? 'Ocultar' : 'Mostrar'}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={cargando}
              aria-busy={cargando}
              className="w-full rounded-2xl bg-[#eb9b1a] px-6 py-3.5 text-base font-extrabold text-[#1F2933] shadow-md shadow-[#eb9b1a]/30 transition-all hover:bg-[#d98f14] active:scale-[0.98]
                focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {cargando ? 'Ingresando…' : 'Ingresar'}
            </button>
          </form>
        </div>
      </main>
    </div>
  );
};

export default Login;
