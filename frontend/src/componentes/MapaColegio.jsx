import { ZONAS, ANCHO_CROQUIS, ALTO_CROQUIS, zonaPorId, puntosSvg } from '../zonas';

const prefiereMenosMovimiento = () =>
  typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

const estiloRotulo = { paintOrder: 'stroke', strokeLinejoin: 'round' };

/**
 * Croquis del colegio con zonas.
 *  - modo="elegir" (alumno): toca una zona para seleccionarla.
 *      props: zonaSeleccionada (id), onSeleccionar(id)
 *  - modo="ver" (profesor): muestra emergencias activas.
 *      props: marcadores [{ zonaId, pendientes, enAtencion }], resaltada (id de zona)
 */
const MapaColegio = ({ modo = 'ver', zonaSeleccionada = '', onSeleccionar, marcadores = [], resaltada = '' }) => {
  const elegir = modo === 'elegir';
  const animar = !prefiereMenosMovimiento();
  const zonaElegida = zonaPorId(zonaSeleccionada);
  const zonaResaltada = zonaPorId(resaltada);

  const alternar = (id) => onSeleccionar?.(id === zonaSeleccionada ? '' : id);

  return (
    <div className="relative w-full overflow-hidden rounded-2xl border border-[#1F2933]/15 bg-white">
      <img
        src={`${import.meta.env.BASE_URL}croquis.png`}
        alt={elegir ? '' : 'Croquis del colegio'}
        draggable={false}
        className="block h-auto w-full select-none"
      />
      <svg
        viewBox={`0 0 ${ANCHO_CROQUIS} ${ALTO_CROQUIS}`}
        className="absolute inset-0 h-full w-full"
        role={elegir ? 'group' : 'img'}
        aria-label={
          elegir
            ? 'Zonas del colegio. Elige dónde estás.'
            : marcadores.length
              ? `Mapa con emergencias activas en ${marcadores.length} zona(s).`
              : 'Mapa sin emergencias activas.'
        }
      >
        {/* ---------- MODO ALUMNO: zonas tocables ---------- */}
        {elegir &&
          ZONAS.map((z) => {
            const activa = z.id === zonaSeleccionada;
            return (
              <polygon
                key={z.id}
                points={puntosSvg(z)}
                role="button"
                tabIndex={0}
                aria-label={z.nombre}
                aria-pressed={activa}
                onClick={() => alternar(z.id)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    alternar(z.id);
                  }
                }}
                className={`cursor-pointer outline-none ${
                  activa ? '' : 'fill-transparent hover:fill-[#eb9b1a]/30 focus-visible:fill-[#eb9b1a]/40'
                }`}
                fill={activa ? '#eb9b1a' : undefined}
                fillOpacity={activa ? 0.5 : undefined}
                stroke={activa ? '#B3261E' : 'none'}
                strokeWidth={activa ? 5 : 0}
              />
            );
          })}
        {elegir && zonaElegida && (
          <g pointerEvents="none">
            <circle cx={zonaElegida.centro[0]} cy={zonaElegida.centro[1]} r="14" fill="#B3261E" stroke="#fff" strokeWidth="5" />
            <text
              x={zonaElegida.centro[0]}
              y={zonaElegida.centro[1] - 26}
              textAnchor="middle"
              fontSize="28"
              fontWeight="800"
              fill="#B3261E"
              stroke="#fff"
              strokeWidth="8"
              style={estiloRotulo}
            >
              {zonaElegida.nombre}
            </text>
          </g>
        )}

        {/* ---------- MODO PROFESOR: emergencias ---------- */}
        {!elegir && zonaResaltada && (
          <polygon
            points={puntosSvg(zonaResaltada)}
            fill="none"
            stroke="#1F2933"
            strokeWidth="6"
            strokeDasharray="16 9"
            pointerEvents="none"
          />
        )}
        {!elegir &&
          marcadores.map((m) => {
            const z = zonaPorId(m.zonaId);
            if (!z) return null;
            const urgente = m.pendientes > 0;
            const color = urgente ? '#B3261E' : '#8A5300';
            const total = m.pendientes + m.enAtencion;
            const [cx, cy] = z.centro;
            return (
              <g key={m.zonaId} pointerEvents="none">
                <polygon points={puntosSvg(z)} fill={color} fillOpacity="0.3" stroke={color} strokeWidth="4" />
                {urgente && animar && (
                  <circle cx={cx} cy={cy} r="16" fill={color} opacity="0.5">
                    <animate attributeName="r" values="16;46" dur="1.4s" repeatCount="indefinite" />
                    <animate attributeName="opacity" values="0.6;0" dur="1.4s" repeatCount="indefinite" />
                  </circle>
                )}
                <circle cx={cx} cy={cy} r="15" fill={color} stroke="#fff" strokeWidth="5" />
                <text
                  x={cx}
                  y={cy - 28}
                  textAnchor="middle"
                  fontSize="28"
                  fontWeight="800"
                  fill={color}
                  stroke="#fff"
                  strokeWidth="8"
                  style={estiloRotulo}
                >
                  {z.nombre}
                  {total > 1 ? ` (${total})` : ''}
                </text>
              </g>
            );
          })}
      </svg>
    </div>
  );
};

export default MapaColegio;
