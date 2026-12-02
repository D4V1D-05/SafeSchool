import { Link } from 'react-router-dom';
import { useState, useEffect, useRef, useCallback } from 'react';
import Navbar from '../componentes/Navbar';
import { api } from '../api';

const CLAVE_SALA = 'sala_chat_alumno';
const REGEX_SALA = /^ALU-[A-Z0-9]{5,12}$/;

// Alfabeto sin 0/O/1/I para que el código sea fácil de leer.
const crearSalaId = () => {
  const alfabeto = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  const bytes = new Uint8Array(8);
  crypto.getRandomValues(bytes);
  return 'ALU-' + Array.from(bytes, (b) => alfabeto[b % alfabeto.length]).join('');
};

// La sala se guarda en el dispositivo para que el alumno retome su conversación.
const obtenerSalaId = () => {
  try {
    const guardada = localStorage.getItem(CLAVE_SALA);
    if (guardada && REGEX_SALA.test(guardada)) return guardada;
    const nueva = crearSalaId();
    localStorage.setItem(CLAVE_SALA, nueva);
    return nueva;
  } catch {
    return crearSalaId(); // sin almacenamiento: la sala dura solo esta sesión
  }
};

const Chat = () => {
  const [salaId] = useState(obtenerSalaId);
  const [mensajes, setMensajes] = useState([]);
  const [texto, setTexto] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [errorTexto, setErrorTexto] = useState('');
  const [sinConexion, setSinConexion] = useState(false);
  const finalChatRef = useRef(null);

  const cargarMensajes = useCallback(async () => {
    try {
      const datos = await api(`/api/chat/${salaId}`);
      setMensajes(Array.isArray(datos) ? datos : []);
      setSinConexion(false);
    } catch {
      setSinConexion(true);
    }
  }, [salaId]);

  useEffect(() => {
    cargarMensajes();
    const intervalo = setInterval(cargarMensajes, 2000);
    return () => clearInterval(intervalo);
  }, [cargarMensajes]);

  // Solo baja al final cuando llega un mensaje nuevo (no en cada actualización).
  useEffect(() => {
    finalChatRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [mensajes.length]);

  const enviarMensaje = async (e) => {
    e.preventDefault();
    const limpio = texto.trim();
    if (!limpio || enviando) return;
    setEnviando(true);
    setErrorTexto('');
    try {
      await api('/api/chat', {
        method: 'POST',
        body: { sala_id: salaId, remitente: 'alumno', texto: limpio },
      });
      setTexto('');
      await cargarMensajes();
    } catch (error) {
      setErrorTexto(error.message);
    } finally {
      setEnviando(false);
    }
  };

  const aviso = errorTexto || (sinConexion ? 'Sin conexión con el servidor. Reintentando…' : '');

  return (
    <div className="mx-auto flex h-[100dvh] w-full max-w-md flex-col bg-[#F5F7FA] px-4 pb-24 pt-5 font-sans text-[#1F2933]">
      {/* Volver */}
      <Link
        to="/"
        className="mb-4 inline-flex shrink-0 items-center gap-1 self-start rounded-full bg-[#eb9b1a] px-4 py-2 text-sm font-bold text-[#1F2933] shadow-sm transition hover:bg-[#d98f14] active:scale-95
          focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50 focus-visible:ring-offset-2 focus-visible:ring-offset-[#F5F7FA]"
      >
        <span aria-hidden="true">←</span> Volver al inicio
      </Link>

      {/* Encabezado */}
      <div className="mb-4 shrink-0 text-center">
        <h2 className="text-2xl font-extrabold tracking-tight text-[#eb9b1a]">
          Apoyo Psicológico
        </h2>
        <p className="mt-2 inline-flex items-center gap-2 rounded-full border border-[#1F2933]/10 bg-white px-3 py-1 text-xs text-[#1F2933]">
          <span className="h-2 w-2 rounded-full bg-[#17703F]" aria-hidden="true" />
          Conectado como: <strong>{salaId}</strong>
        </p>
      </div>

      {aviso && (
        <p
          role="alert"
          className="mb-3 shrink-0 rounded-xl border border-[#8A5300]/40 bg-[#8A5300]/10 px-4 py-2 text-center text-sm font-semibold text-[#8A5300]"
        >
          ⚠️ {aviso}
        </p>
      )}

      {/* Caja del chat */}
      <div className="relative flex min-h-0 flex-1 flex-col overflow-hidden rounded-3xl border border-[#1F2933]/10 bg-white shadow-sm">
        {/* Área de mensajes con scroll interno */}
        <div
          role="log"
          aria-live="polite"
          aria-label="Mensajes del chat"
          className="flex flex-1 flex-col gap-3 overflow-y-auto px-4 pb-24 pt-4"
        >
          {mensajes.length === 0 ? (
            <p className="mt-6 text-center text-sm text-[#1F2933]/70">
              Escribe un mensaje para iniciar...
            </p>
          ) : (
            mensajes.map((msg) => (
              <div
                key={msg.id}
                className={
                  msg.remitente === 'alumno'
                    ? 'max-w-[80%] self-end break-words rounded-2xl rounded-br-md bg-[#eb9b1a] px-4 py-2.5 text-[#1F2933] shadow-sm'
                    : 'max-w-[80%] self-start break-words rounded-2xl rounded-bl-md border border-[#1F2933]/10 bg-[#F5F7FA] px-4 py-2.5 text-[#1F2933] shadow-sm'
                }
              >
                <p className="m-0 text-[0.95rem] leading-snug">{msg.texto}</p>
                <span className="mt-1 block text-right text-[0.7rem] text-[#1F2933]/80">
                  {msg.hora}
                </span>
              </div>
            ))
          )}
          <div ref={finalChatRef}></div>
        </div>

        {/* Input flotante */}
        <form
          onSubmit={enviarMensaje}
          className="absolute inset-x-3 bottom-3 flex items-center gap-2 rounded-full border border-[#1F2933]/10 bg-white p-2 shadow-xl shadow-[#1F2933]/10 transition focus-within:border-[#eb9b1a] focus-within:ring-4 focus-within:ring-[#eb9b1a]/30"
        >
          <input
            type="text"
            aria-label="Escribe tu mensaje"
            placeholder="Escribe tu mensaje..."
            value={texto}
            maxLength={1000}
            onChange={(e) => setTexto(e.target.value)}
            className="min-w-0 flex-1 rounded-full bg-transparent px-4 py-2.5 text-[#1F2933] placeholder-[#1F2933]/50 focus:outline-none"
          />
          <button
            type="submit"
            disabled={enviando}
            className="shrink-0 rounded-full bg-[#eb9b1a] px-5 py-2.5 font-extrabold disabled:opacity-60 text-[#1F2933] transition-all hover:bg-[#d98f14] active:scale-95
              focus:outline-none focus-visible:ring-4 focus-visible:ring-[#eb9b1a]/50"
          >
            Enviar
          </button>
        </form>
      </div>

      <Navbar />
    </div>
  );
};

export default Chat;