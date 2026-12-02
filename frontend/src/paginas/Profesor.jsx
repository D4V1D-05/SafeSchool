import { useNavigate } from 'react-router-dom';
import { useState, useEffect, useRef, useCallback } from 'react';
import MapaColegio from '../componentes/MapaColegio';
import { api, obtenerSesion, borrarSesion, urlArchivo as construirUrlArchivo } from '../api';
import { zonaPorId } from '../zonas';

const Profesor = () => {
  const navigate = useNavigate();
  const sesion = obtenerSesion();
  const [tabActiva, setTabActiva] = useState('alertas');
  const [sinConexion, setSinConexion] = useState(false);
  const [errorAccion, setErrorAccion] = useState('');

  // --- ESTADOS DE ALERTAS ---
  const [alertas, setAlertas] = useState([]);
  const [audioPermitido, setAudioPermitido] = useState(false);
  const audioPermitidoRef = useRef(false);
  const ultimoIdAlerta = useRef(null); // null = aún no se cargó la primera vez
  const audioRef = useRef(null);
  const ctxAudio = useRef(null);
  const mapaRef = useRef(null);
  const [zonaResaltada, setZonaResaltada] = useState('');

  // --- ESTADOS DE DENUNCIAS ---
  const [denuncias, setDenuncias] = useState([]);
  const [denunciaSeleccionada, setDenunciaSeleccionada] = useState(null);

  // --- ESTADOS DE CHAT (SISTEMA DE SALAS) ---
  const [salasActivas, setSalasActivas] = useState([]);
  const [salaSeleccionada, setSalaSeleccionada] = useState(null);
  const [mensajesChat, setMensajesChat] = useState([]);
  const [textoChat, setTextoChat] = useState('');
  const finalChatRef = useRef(null);
  const salaId = salaSeleccionada?.sala_id;

  // --- FUNCIONES AUXILIARES PARA COLORES (devuelven clases de Tailwind) ---
  const obtenerColorRiesgo = (riesgo) => {
    if (riesgo === 'Alto') return 'bg-[#B3261E]/10 text-[#B3261E] ring-[#B3261E]/40';
    if (riesgo === 'Medio') return 'bg-[#8A5300]/10 text-[#8A5300] ring-[#8A5300]/40';
    if (riesgo === 'Bajo') return 'bg-[#17703F]/10 text-[#17703F] ring-[#17703F]/40';
    return 'bg-[#1F2933]/5 text-[#1F2933] ring-[#1F2933]/20'; // Pendiente / sin clasificar
  };

  const obtenerColorEstado = (estado) => {
    const e = (estado || '').toUpperCase();
    if (e.includes('CUMPLID')) return 'bg-[#17703F]/10 text-[#17703F] ring-[#17703F]/40'; // CUMPLIDO
    if (e.includes('ATENCI')) return 'bg-[#8A5300]/10 text-[#8A5300] ring-[#8A5300]/40'; // EN ATENCIÓN
    return 'bg-[#B3261E]/10 text-[#B3261E] ring-[#B3261E]/40'; // PENDIENTE / RECIBIDA
  };

  // Si el servidor dice que la sesión expiró (401), volver al login.
  useEffect(() => {
    const alExpirar = () => navigate('/login', { replace: true });
    window.addEventListener('safeschool:sesion-expirada', alExpirar);
    return () => window.removeEventListener('safeschool:sesion-expirada', alExpirar);
  }, [navigate]);

  const cerrarSesion = async () => {
    try {
      await api('/api/auth/logout', { method: 'POST', auth: true });
    } catch {
      /* aunque falle el servidor, la sesión local se cierra igual */
    }
    borrarSesion();
    navigate('/login', { replace: true });
  };

  // --- ALARMA SONORA ---
  useEffect(() => {
    audioRef.current = new Audio('https://actions.google.com/sounds/v1/alarms/spaceship_alarm.ogg');
    audioRef.current.volume = 1.0;
  }, []);

  useEffect(() => {
    audioPermitidoRef.current = audioPermitido;
  }, [audioPermitido]);

  // Plan B: pitidos generados por el navegador (si el audio externo no carga, p. ej. sin internet).
  const pitar = useCallback(() => {
    const ctx = ctxAudio.current;
    if (!ctx) return;
    [0, 0.35, 0.7].forEach((retraso) => {
      const oscilador = ctx.createOscillator();
      const volumen = ctx.createGain();
      oscilador.type = 'square';
      oscilador.frequency.value = 880;
      volumen.gain.value = 0.2;
      oscilador.connect(volumen);
      volumen.connect(ctx.destination);
      oscilador.start(ctx.currentTime + retraso);
      oscilador.stop(ctx.currentTime + retraso + 0.25);
    });
  }, []);

  const sonarAlarma = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) {
      pitar();
      return;
    }
    audio.currentTime = 0;
    audio.play().catch(() => pitar());
  }, [pitar]);

  const manejarAlarma = () => {
    if (!audioPermitido) {
      // Los navegadores solo permiten sonido tras un clic: aquí se "desbloquea".
      try {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        if (Ctx && !ctxAudio.current) ctxAudio.current = new Ctx();
        ctxAudio.current?.resume();
      } catch {
        /* sin WebAudio */
      }
      audioRef.current
        ?.play()
        .then(() => {
          audioRef.current.pause();
          audioRef.current.currentTime = 0;
        })
        .catch(() => {});
      setAudioPermitido(true);
    } else if (window.confirm('¿Seguro que deseas apagar la alarma?')) {
      setAudioPermitido(false);
    }
  };

  // --- LÓGICA DE ALERTAS ---
  const cargarAlertas = useCallback(async () => {
    try {
      const datos = await api('/api/alertas', { auth: true });
      const maxId = datos.reduce((m, a) => Math.max(m, a.id), 0);
      // Suena solo cuando aparece una alerta NUEVA (no en la primera carga).
      if (ultimoIdAlerta.current !== null && maxId > ultimoIdAlerta.current && audioPermitidoRef.current) {
        sonarAlarma();
      }
      ultimoIdAlerta.current = maxId;
      setAlertas(datos);
      setSinConexion(false);
    } catch (error) {
      if (error.status !== 401) setSinConexion(true);
    }
  }, [sonarAlarma]);

  useEffect(() => {
    cargarAlertas();
    const intervalo = setInterval(cargarAlertas, 3000);
    return () => clearInterval(intervalo);
  }, [cargarAlertas]);

  const cambiarEstadoAlerta = async (id, nuevoEstado) => {
    setErrorAccion('');
    try {
      await api(`/api/alertas/${id}/estado`, { method: 'PUT', auth: true, body: { nuevo_estado: nuevoEstado } });
      await cargarAlertas();
    } catch (error) {
      setErrorAccion(error.message);
    }
  };

  // --- LÓGICA DE DENUNCIAS ---
  const cargarDenuncias = useCallback(async () => {
    try {
      setDenuncias(await api('/api/denuncias', { auth: true }));
      setSinConexion(false);
    } catch (error) {
      if (error.status !== 401) setSinConexion(true);
    }
  }, []);

  useEffect(() => {
    if (tabActiva !== 'denuncias') return undefined;
    cargarDenuncias();
    const intervalo = setInterval(cargarDenuncias, 5000);
    return () => clearInterval(intervalo);
  }, [tabActiva, cargarDenuncias]);

  const cambiarEstado = async (codigo, nuevoEstado) => {
    setErrorAccion('');
    try {
      await api(`/api/denuncias/${encodeURIComponent(codigo)}/estado`, {
        method: 'PUT',
        auth: true,
        body: { nuevo_estado: nuevoEstado },
      });
      await cargarDenuncias();
      setDenunciaSeleccionada(null);
    } catch (error) {
      setErrorAccion(error.message);
    }
  };

  // --- LÓGICA DE CHAT (SALAS) ---
  // Las salas se consultan siempre, para avisar de mensajes nuevos aunque se esté en otra pestaña.
  const cargarSalas = useCallback(async () => {
    try {
      setSalasActivas(await api('/api/chat/salas/activas', { auth: true }));
    } catch (error) {
      if (error.status !== 401) setSinConexion(true);
    }
  }, []);

  useEffect(() => {
    cargarSalas();
    const intervalo = setInterval(cargarSalas, 3000);
    return () => clearInterval(intervalo);
  }, [cargarSalas]);

  const cargarMensajesChat = useCallback(async () => {
    if (!salaId) return;
    try {
      const datos = await api(`/api/chat/${salaId}`);
      setMensajesChat(Array.isArray(datos) ? datos : []);
    } catch (error) {
      if (error.status !== 401) setSinConexion(true);
    }
  }, [salaId]);

  useEffect(() => {
    if (!salaId) return undefined;
    cargarMensajesChat();
    const intervalo = setInterval(cargarMensajesChat, 2000);
    return () => clearInterval(intervalo);
  }, [salaId, cargarMensajesChat]);

  // Solo baja al final cuando llega un mensaje nuevo.
  useEffect(() => {
    finalChatRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [mensajesChat.length]);

  const seleccionarSala = (sala) => {
    if (sala.sala_id !== salaId) setMensajesChat([]); // evita ver por un instante la charla anterior
    setSalaSeleccionada(sala);
  };

  const enviarMensajeChat = async (e) => {
    e.preventDefault();
    const limpio = textoChat.trim();
    if (!limpio || !salaId) return;
    setErrorAccion('');
    try {
      await api('/api/chat', {
        method: 'POST',
        auth: true,
        body: { sala_id: salaId, remitente: 'profesor', texto: limpio },
      });
      setTextoChat('');
      await Promise.all([cargarMensajesChat(), cargarSalas()]);
    } catch (error) {
      setErrorAccion(error.message);
    }
  };

  // Mapa: una marca por zona con emergencias activas (pendientes o en atención)
  const alertasActivas = alertas.filter((a) => a.estado !== 'CUMPLIDO');
  const alertasSinUbicacion = alertasActivas.filter((a) => !zonaPorId(a.zona)).length;
  const marcadores = Object.values(
    alertasActivas
      .filter((a) => zonaPorId(a.zona))
      .reduce((acc, a) => {
        const m = acc[a.zona] || (acc[a.zona] = { zonaId: a.zona, pendientes: 0, enAtencion: 0 });
        if (a.estado === 'PENDIENTE') m.pendientes += 1;
        else m.enAtencion += 1;
        return acc;
      }, {})
  );

  const verEnMapa = (zonaId) => {
    setZonaResaltada(zonaId);
    mapaRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };

  // Contadores para las pestañas
  const alertasPendientes = alertas.filter((a) => a.estado === 'PENDIENTE').length;
  const chatsSinResponder = salasActivas.filter((s) => s.ultimo_remitente === 'alumno').length;

  return (
    <div className="flex min-h-screen flex-col bg-[#F5F7FA] font-sans text-[#1F2933]">
      
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-[#1F2933]/10 bg-white px-4 py-4 shadow-sm sm:px-10">
        <h1 className="text-xl font-black tracking-tight text-[#eb9b1a] sm:text-2xl">
          SafeApp{' '}
          <span className="text-base font-normal text-[#1F2933]/70">| Panel Docente</span>
        </h1>
        <div className="flex items-center gap-3">
          {sesion?.nombre && (
            <span className="hidden text-sm font-semibold text-[#1F2933]/70 sm:inline">👤 {sesion.nombre}</span>
          )}
          <button
            onClick={cerrarSesion}
            className="rounded-full border-2 border-[#eb9b1a] bg-white px-5 py-2 text-sm font-bold text-[#1F2933] transition hover:bg-[#eb9b1a]/15 active:scale-95
              focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50"
          >
            Cerrar Sesión
          </button>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-8">
        
        {sinConexion && (
          <p role="alert" className="mb-4 rounded-2xl border border-[#8A5300]/40 bg-[#8A5300]/10 px-4 py-3 text-sm font-semibold text-[#8A5300]">
            ⚠️ Sin conexión con el servidor. Reintentando automáticamente… (las alertas nuevas podrían no mostrarse)
          </p>
        )}
        {errorAccion && !denunciaSeleccionada && (
          <p role="alert" className="mb-4 rounded-2xl border border-[#B3261E]/40 bg-[#B3261E]/10 px-4 py-3 text-sm font-semibold text-[#B3261E]">
            ⚠️ {errorAccion}
          </p>
        )}

        {/* Pestañas tipo dashboard */}
        <div
          role="tablist"
          className="mb-8 inline-flex max-w-full gap-1 overflow-x-auto rounded-2xl border border-[#1F2933]/10 bg-white p-1.5 shadow-sm"
        >
          <button
            role="tab"
            aria-selected={tabActiva === 'alertas'}
            onClick={() => setTabActiva('alertas')}
            className={`whitespace-nowrap rounded-xl px-5 py-2.5 text-sm font-bold text-[#1F2933] transition focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50 sm:text-base ${
              tabActiva === 'alertas'
                ? 'bg-[#eb9b1a] shadow-sm'
                : 'hover:bg-[#1F2933]/5'
            }`}
          >
            🚨 Alertas en Vivo
            {alertasPendientes > 0 && (
              <span className="ml-2 rounded-full bg-[#B3261E] px-2 py-0.5 text-xs font-bold text-white">{alertasPendientes}</span>
            )}
          </button>
          <button
            role="tab"
            aria-selected={tabActiva === 'denuncias'}
            onClick={() => setTabActiva('denuncias')}
            className={`whitespace-nowrap rounded-xl px-5 py-2.5 text-sm font-bold text-[#1F2933] transition focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50 sm:text-base ${
              tabActiva === 'denuncias'
                ? 'bg-[#eb9b1a] shadow-sm'
                : 'hover:bg-[#1F2933]/5'
            }`}
          >
            📝 Bandeja de Denuncias
          </button>
          <button
            role="tab"
            aria-selected={tabActiva === 'chat'}
            onClick={() => setTabActiva('chat')}
            className={`whitespace-nowrap rounded-xl px-5 py-2.5 text-sm font-bold text-[#1F2933] transition focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50 sm:text-base ${
              tabActiva === 'chat'
                ? 'bg-[#eb9b1a] shadow-sm'
                : 'hover:bg-[#1F2933]/5'
            }`}
          >
            💬 Chat de Soporte
            {chatsSinResponder > 0 && (
              <span className="ml-2 rounded-full bg-[#B3261E] px-2 py-0.5 text-xs font-bold text-white">{chatsSinResponder}</span>
            )}
          </button>
        </div>

        {/* --- PESTAÑA 1: ALERTAS --- */}
        {tabActiva === 'alertas' && (
          <div className="flex flex-col gap-6">
            
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-2xl font-extrabold tracking-tight text-[#1F2933] sm:text-3xl">
                  Monitoreo de Emergencias
                </h2>
                <p className="mt-2 text-[#1F2933]/70">
                  Alertas en tiempo real enviadas por los alumnos.
                </p>
              </div>
              <button
                onClick={manejarAlarma}
                className={`shrink-0 rounded-2xl px-6 py-3 font-extrabold transition-all duration-150 active:scale-95 focus:outline-none focus-visible:ring-4 focus-visible:ring-offset-2 focus-visible:ring-offset-[#F5F7FA] ${
                  audioPermitido
                    ? 'bg-[#B3261E] text-white shadow-[0_8px_24px_-4px_rgba(179,38,30,0.55)] hover:brightness-110 focus-visible:ring-[#B3261E]/50'
                    : 'bg-[#eb9b1a] text-[#1F2933] shadow-md shadow-[#eb9b1a]/30 hover:bg-[#d98f14] focus-visible:ring-[#eb9b1a]/50'
                }`}
              >
                {audioPermitido ? '🔕 Apagar Alarma' : '🔔 Activar Alarma Sonora'}
              </button>
            </div>

            {/* Mapa de emergencias */}
            <div ref={mapaRef} className="rounded-3xl border border-[#1F2933]/10 bg-white p-4 shadow-sm sm:p-6">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-lg font-bold text-[#1F2933]">🗺️ Mapa de Emergencias</h3>
                <p className="flex items-center gap-4 text-xs font-semibold text-[#1F2933]/80">
                  <span className="flex items-center gap-1">
                    <span aria-hidden="true" className="inline-block h-3 w-3 rounded-full bg-[#B3261E]" /> Pendiente
                  </span>
                  <span className="flex items-center gap-1">
                    <span aria-hidden="true" className="inline-block h-3 w-3 rounded-full bg-[#8A5300]" /> En atención
                  </span>
                </p>
              </div>
              {alertasSinUbicacion > 0 && (
                <p role="status" className="mb-3 rounded-xl border border-[#8A5300]/40 bg-[#8A5300]/10 px-4 py-2 text-sm font-semibold text-[#8A5300]">
                  ⚠️ {alertasSinUbicacion} alerta{alertasSinUbicacion > 1 ? 's' : ''} activa{alertasSinUbicacion > 1 ? 's' : ''} sin ubicación (el alumno no indicó su zona). Revisa la tabla.
                </p>
              )}
              {marcadores.length === 0 && alertasSinUbicacion === 0 && (
                <p className="mb-3 text-sm font-semibold text-[#17703F]">✅ Sin emergencias activas.</p>
              )}
              <MapaColegio modo="ver" marcadores={marcadores} resaltada={zonaResaltada} />
            </div>

            <div className="rounded-3xl border border-[#1F2933]/10 bg-white p-5 shadow-sm sm:p-8">
              <h3 className="mb-4 text-lg font-bold text-[#1F2933]">
                🚨 Historial de Alertas Recientes
              </h3>
              {alertas.length === 0 ? (
                <p className="p-8 text-center text-[#1F2933]/70">
                  No hay alertas por el momento. El colegio está tranquilo.
                </p>
              ) : (
                <div className="overflow-x-auto rounded-2xl ring-1 ring-[#1F2933]/10">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="bg-[#F5F7FA] text-xs uppercase tracking-wide text-[#1F2933]/70">
                        <th className="px-4 py-3 font-bold">ID</th>
                        <th className="px-4 py-3 font-bold">Hora</th>
                        <th className="px-4 py-3 font-bold">Ubicación / Detalle</th>
                        <th className="px-4 py-3 font-bold">Riesgo</th>
                        <th className="px-4 py-3 font-bold">Estado</th>
                        <th className="px-4 py-3 font-bold">Acciones</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1F2933]/10">
                      {alertas.map((a) => (
                        <tr key={a.id} className="transition hover:bg-[#F5F7FA]">
                          <td className="px-4 py-3 font-semibold text-[#1F2933]">#{a.id}</td>
                          <td className="whitespace-nowrap px-4 py-3 text-[#1F2933]">{a.fecha_hora}</td>
                          <td className="px-4 py-3">
                            <div className="text-[#1F2933]">{a.ubicacion}</div>
                            {zonaPorId(a.zona) && (
                              <button
                                onClick={() => verEnMapa(a.zona)}
                                className="mt-1 rounded text-xs font-bold text-[#8A5300] underline underline-offset-2 hover:text-[#B3261E] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#eb9b1a]/60"
                              >
                                📍 Ver en el mapa
                              </button>
                            )}
                            {a.descripcion && (
                              <div className="mt-0.5 text-xs text-[#1F2933]/70">"{a.descripcion}"</div>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            <span className={`inline-block rounded-full px-3 py-0.5 text-xs font-bold ring-1 ${obtenerColorRiesgo(a.nivel_riesgo)}`}>
                              {a.nivel_riesgo}
                            </span>
                          </td>
                          <td className="px-4 py-3">
                            <span className={`inline-block rounded-full px-3 py-0.5 text-xs font-bold ring-1 ${obtenerColorEstado(a.estado)}`}>
                              {a.estado}
                            </span>
                          </td>
                          <td className="whitespace-nowrap px-4 py-3">
                            {a.estado === 'PENDIENTE' && (
                              <button
                                onClick={() => cambiarEstadoAlerta(a.id, 'EN ATENCIÓN')}
                                className="rounded-xl bg-[#8A5300] px-3 py-1.5 text-xs font-extrabold text-white shadow-sm transition hover:brightness-110 active:scale-95 focus:outline-none focus-visible:ring-4 focus-visible:ring-[#8A5300]/40"
                              >
                                Atender
                              </button>
                            )}
                            {a.estado === 'EN ATENCIÓN' && (
                              <button
                                onClick={() => cambiarEstadoAlerta(a.id, 'CUMPLIDO')}
                                className="rounded-xl bg-[#17703F] px-3 py-1.5 text-xs font-extrabold text-white shadow-sm transition hover:brightness-110 active:scale-95 focus:outline-none focus-visible:ring-4 focus-visible:ring-[#17703F]/40"
                              >
                                Marcar resuelta
                              </button>
                            )}
                            {a.estado === 'CUMPLIDO' && <span className="text-xs font-semibold text-[#17703F]">✓ Resuelta</span>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {/* --- PESTAÑA 2: DENUNCIAS PASIVAS --- */}
        {tabActiva === 'denuncias' && (
          <div className="rounded-3xl border border-[#1F2933]/10 bg-white p-5 shadow-sm sm:p-8">
            <h2 className="text-2xl font-extrabold tracking-tight text-[#1F2933] sm:text-3xl">
              Gestión de Denuncias Anónimas
            </h2>
            <p className="mb-6 mt-2 text-[#1F2933]/70">
              La IA clasifica el riesgo del caso automáticamente.
            </p>
            
            {denuncias.length === 0 ? <p className="text-[#1F2933]/70">No hay denuncias registradas.</p> : (
              <div className="overflow-x-auto rounded-2xl ring-1 ring-[#1F2933]/10">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="bg-[#F5F7FA] text-xs uppercase tracking-wide text-[#1F2933]/70">
                      <th className="px-4 py-3 font-bold">Código</th>
                      <th className="px-4 py-3 font-bold">Fecha</th>
                      <th className="px-4 py-3 font-bold">Riesgo (IA)</th>
                      <th className="px-4 py-3 font-bold">Estado</th>
                      <th className="px-4 py-3 font-bold">Acciones</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1F2933]/10">
                    {denuncias.map((d) => (
                      <tr key={d.codigo_reporte} className="transition hover:bg-[#F5F7FA]">
                        <td className="px-4 py-3 font-bold text-[#1F2933]">{d.codigo_reporte}</td>
                        <td className="whitespace-nowrap px-4 py-3 text-[#1F2933]">{d.fecha_hora}</td>
                        <td className="px-4 py-3">
                          <span className={`inline-block rounded-full px-3 py-0.5 text-xs font-bold ring-1 ${obtenerColorRiesgo(d.nivel_riesgo)}`}>
                            {d.nivel_riesgo || 'Pendiente'}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span className={`inline-block rounded-full px-3 py-0.5 text-xs font-bold ring-1 ${obtenerColorEstado(d.estado)}`}>
                            {d.estado}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <button
                            onClick={() => {
                              setErrorAccion('');
                              setDenunciaSeleccionada(d);
                            }}
                            className="rounded-xl bg-[#eb9b1a] px-4 py-2 text-sm font-bold text-[#1F2933] shadow-sm transition hover:bg-[#d98f14] active:scale-95 focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50"
                          >
                            🔍 Ver Detalles
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* MODAL DE DETALLE DE DENUNCIA */}
            {denunciaSeleccionada && (
              <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1F2933]/50 p-4 backdrop-blur-sm">
                <div
                  role="dialog"
                  aria-modal="true"
                  aria-label="Detalle de la denuncia"
                  className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-3xl bg-white p-6 shadow-2xl ring-1 ring-[#1F2933]/10 sm:p-8"
                >
                  <h3 className="mb-4 text-2xl font-extrabold text-[#1F2933]">
                    Reporte: <span>{denunciaSeleccionada.codigo_reporte}</span>
                  </h3>
                  
                  <div className="mb-6 rounded-2xl bg-[#F5F7FA] p-5 text-sm text-[#1F2933] ring-1 ring-[#1F2933]/10">
                    <p><strong>Fecha:</strong> {denunciaSeleccionada.fecha_hora}</p>
                    <p className="mt-2">
                      <strong>Nivel de Riesgo Evaluado por IA:</strong> 
                      <span className={`ml-2 inline-block rounded-full px-3 py-0.5 text-xs font-bold ring-1 ${obtenerColorRiesgo(denunciaSeleccionada.nivel_riesgo)}`}>
                        {denunciaSeleccionada.nivel_riesgo || 'Pendiente'}
                      </span>
                    </p>
                    <p className="mt-4"><strong>Descripción:</strong></p>
                    <p className="mt-2 rounded-2xl bg-white p-4 italic text-[#1F2933] ring-1 ring-[#1F2933]/10">
                      "{denunciaSeleccionada.descripcion}"
                    </p>
                    
                    {/* VISUALIZACIÓN DE ARCHIVOS ADJUNTOS */}
                    <p className="mt-6"><strong>Evidencias adjuntas:</strong></p>
                    {denunciaSeleccionada.archivos_adjuntos && denunciaSeleccionada.archivos_adjuntos.length > 0 ? (
                      <div className="mt-2 flex flex-wrap gap-3">
                        {denunciaSeleccionada.archivos_adjuntos.map((archivo, index) => {
                          const extension = archivo.split('.').pop().toLowerCase();
                          const esImagen = ['jpg', 'jpeg', 'png', 'gif', 'webp'].includes(extension);
                          const esVideo = ['mp4', 'webm', 'mov'].includes(extension);
                          const urlArchivo = construirUrlArchivo(archivo);

                          if (esImagen) {
                            return (
                              <a key={index} href={urlArchivo} target="_blank" rel="noopener noreferrer" title="Clic para ampliar">
                                <img
                                  src={urlArchivo}
                                  alt="Evidencia"
                                  className="h-28 w-28 cursor-pointer rounded-2xl object-cover shadow-sm ring-2 ring-[#1F2933]/10 transition hover:ring-[#eb9b1a]"
                                />
                              </a>
                            );
                          } else if (esVideo) {
                            return (
                              <video
                                key={index}
                                src={urlArchivo}
                                controls
                                className="w-52 rounded-2xl shadow-sm ring-2 ring-[#1F2933]/10"
                              />
                            );
                          } else {
                            return (
                              <a
                                key={index}
                                href={urlArchivo}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="flex items-center gap-1.5 rounded-2xl bg-white px-4 py-2.5 text-sm font-semibold text-[#1F2933] ring-1 ring-[#1F2933]/15 transition hover:bg-[#eb9b1a]/15 hover:ring-[#eb9b1a]"
                              >
                                📄 {archivo}
                              </a>
                            );
                          }
                        })}
                      </div>
                    ) : (
                      <p className="mt-2 rounded-2xl bg-white p-4 italic text-[#1F2933]/70 ring-1 ring-[#1F2933]/10">
                        No se adjuntaron archivos.
                      </p>
                    )}
                  </div>
                  
                  <div className="mb-6 flex flex-col items-center rounded-2xl border border-[#1F2933]/10 bg-[#F5F7FA] p-5">
                    <p className="mb-4 font-bold text-[#1F2933]">Actualizar Estado del Caso:</p>
                    {errorAccion && (
                      <p role="alert" className="mb-4 w-full rounded-xl border border-[#B3261E]/40 bg-[#B3261E]/10 px-4 py-2 text-sm font-semibold text-[#B3261E]">
                        ⚠️ {errorAccion}
                      </p>
                    )}
                    <div className="flex w-full flex-col gap-3 sm:flex-row">
                      <button
                        onClick={() => cambiarEstado(denunciaSeleccionada.codigo_reporte, 'EN ATENCIÓN')}
                        className="flex-1 rounded-2xl bg-[#8A5300] px-4 py-3 text-sm font-extrabold text-white shadow-sm transition-all hover:brightness-110 active:scale-95 focus:outline-none focus-visible:ring-4 focus-visible:ring-[#8A5300]/40 focus-visible:ring-offset-2"
                      >
                        Marcar en Atención
                      </button>
                      <button
                        onClick={() => cambiarEstado(denunciaSeleccionada.codigo_reporte, 'CUMPLIDO')}
                        className="flex-1 rounded-2xl bg-[#17703F] px-4 py-3 text-sm font-extrabold text-white shadow-sm transition-all hover:brightness-110 active:scale-95 focus:outline-none focus-visible:ring-4 focus-visible:ring-[#17703F]/40 focus-visible:ring-offset-2"
                      >
                        Marcar Cumplido
                      </button>
                    </div>
                  </div>
                  
                  <button
                    onClick={() => {
                      setErrorAccion('');
                      setDenunciaSeleccionada(null);
                    }}
                    className="w-full rounded-2xl border-2 border-[#1F2933]/20 bg-white px-4 py-3 font-bold text-[#1F2933] transition hover:border-[#1F2933]/40 hover:bg-[#F5F7FA] active:scale-[0.98] focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50"
                  >
                    Cerrar Ventana
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* --- PESTAÑA 3: CHAT (SISTEMA DE SALAS) --- */}
        {tabActiva === 'chat' && (
          <div className="flex h-[70vh] max-h-[720px] min-h-[480px] flex-col overflow-hidden rounded-3xl border border-[#1F2933]/10 bg-white shadow-sm md:flex-row">
            
            {/* LISTA DE SALAS (IZQUIERDA) */}
            <aside className="flex max-h-56 w-full shrink-0 flex-col border-b border-[#1F2933]/10 bg-white md:max-h-none md:w-80 md:border-b-0 md:border-r">
              <h3 className="border-b border-[#1F2933]/10 px-5 py-4 text-lg font-bold text-[#1F2933]">
                Bandeja de Entrada
              </h3>
              <div className="flex-1 space-y-1 overflow-y-auto p-2">
                {salasActivas.length === 0 ? (
                  <p className="p-3 text-sm text-[#1F2933]/70">No hay chats activos.</p>
                ) : (
                  salasActivas.map((sala) => (
                    <button 
                      key={sala.sala_id} 
                      onClick={() => seleccionarSala(sala)}
                      className={`flex w-full items-center gap-3 rounded-2xl p-3 text-left transition focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50 ${
                        salaSeleccionada?.sala_id === sala.sala_id
                          ? 'bg-[#eb9b1a]/15 ring-1 ring-[#eb9b1a]'
                          : 'hover:bg-[#F5F7FA]'
                      }`}
                    >
                      <span aria-hidden="true" className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#eb9b1a]/20 text-xl ring-1 ring-[#eb9b1a]/40">
                        🎓
                      </span>
                      <span className="min-w-0 flex-1">
                        <strong className="flex items-center gap-2 text-sm text-[#1F2933]">
                          {sala.sala_id}
                          {sala.ultimo_remitente === 'alumno' && (
                            <span className="rounded-full bg-[#B3261E] px-2 py-0.5 text-[0.65rem] font-bold uppercase text-white">Nuevo</span>
                          )}
                        </strong>
                        <span className="block truncate text-sm text-[#1F2933]/70">
                          {sala.ultimo_mensaje}
                        </span>
                      </span>
                    </button>
                  ))
                )}
              </div>
            </aside>

            {/* VENTANA DE CHAT (DERECHA) */}
            <section className="flex min-h-0 flex-1 flex-col">
              {salaSeleccionada ? (
                <>
                  <h3 className="flex items-center gap-3 border-b border-[#1F2933]/10 bg-white px-5 py-3 font-bold text-[#1F2933]">
                    <span aria-hidden="true" className="flex h-9 w-9 items-center justify-center rounded-full bg-[#eb9b1a]/20 ring-1 ring-[#eb9b1a]/40">
                      🎓
                    </span>
                    <span>
                      Conversación con: <span>{salaSeleccionada.sala_id}</span>
                    </span>
                  </h3>
                  <div
                    role="log"
                    aria-live="polite"
                    aria-label="Mensajes de la conversación"
                    className="flex min-h-0 flex-1 flex-col gap-2.5 overflow-y-auto bg-[#F5F7FA] p-4 sm:p-6"
                  >
                    {mensajesChat.map((msg) => (
                      <div
                        key={msg.id}
                        className={
                          msg.remitente === 'profesor'
                            ? 'max-w-[70%] self-end break-words rounded-2xl rounded-br-md bg-[#eb9b1a] px-4 py-2.5 text-[#1F2933] shadow-sm'
                            : 'max-w-[70%] self-start break-words rounded-2xl rounded-bl-md border border-[#1F2933]/10 bg-white px-4 py-2.5 text-[#1F2933] shadow-sm'
                        }
                      >
                        <p className="m-0 text-[0.95rem] leading-snug">{msg.texto}</p>
                        <span className="mt-1 block text-right text-[0.7rem] text-[#1F2933]/80">
                          {msg.hora}
                        </span>
                      </div>
                    ))}
                    <div ref={finalChatRef}></div>
                  </div>
                  <form onSubmit={enviarMensajeChat} className="flex items-center gap-3 border-t border-[#1F2933]/10 bg-white p-3">
                    <input 
                      type="text" 
                      maxLength={1000}
                      aria-label="Responde al alumno"
                      placeholder="Responde al alumno..." 
                      value={textoChat}
                      onChange={(e) => setTextoChat(e.target.value)}
                      className="min-w-0 flex-1 rounded-full border border-[#1F2933]/15 bg-[#F5F7FA] px-5 py-3 text-[#1F2933] placeholder-[#1F2933]/50 transition focus:border-[#eb9b1a] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#eb9b1a]/30"
                    />
                    <button
                      type="submit"
                      className="shrink-0 rounded-full bg-[#eb9b1a] px-6 py-3 font-extrabold text-[#1F2933] transition-all hover:bg-[#d98f14] active:scale-95 focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50"
                    >
                      Enviar
                    </button>
                  </form>
                </>
              ) : (
                <div className="flex h-full flex-col items-center justify-center gap-2 bg-[#F5F7FA] text-[#1F2933]/70">
                  <span aria-hidden="true" className="text-5xl">💬</span>
                  <p>Selecciona una conversación de la izquierda</p>
                </div>
              )}
            </section>

          </div>
        )}
      </main>
    </div>
  );
};

export default Profesor;