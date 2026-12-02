// Zonas del croquis del colegio (public/croquis.png). Las coordenadas están en
// píxeles de la imagen original (1189 x 896). Los ids y nombres deben coincidir
// con ZONAS en backend/dominio.py (hay una prueba automática que lo comprueba).

export const ANCHO_CROQUIS = 1189;
export const ALTO_CROQUIS = 896;

const rect = (x1, y1, x2, y2) => [
  [x1, y1],
  [x2, y1],
  [x2, y2],
  [x1, y2],
];

export const ZONAS = [
  { id: 'campo-futbol', nombre: 'Campo de fútbol', puntos: rect(90, 98, 512, 292), centro: [300, 195] },
  { id: 'gimnasio', nombre: 'Gimnasio', puntos: rect(88, 295, 322, 635), centro: [205, 465] },
  { id: 'baloncesto', nombre: 'Cancha de baloncesto', puntos: rect(325, 295, 477, 488), centro: [401, 392] },
  {
    id: 'patio',
    nombre: 'Patio',
    puntos: [
      [512, 75], [940, 75], [940, 165], [695, 165], [695, 640], [325, 640],
      [325, 490], [477, 490], [477, 295], [512, 295],
    ],
    centro: [600, 440],
  },
  { id: 'entrada', nombre: 'Entrada principal', puntos: rect(940, 75, 1085, 165), centro: [1012, 120] },
  { id: 'porteria', nombre: 'Portería', puntos: rect(910, 170, 1068, 228), centro: [989, 199] },
  { id: 'aseos-norte', nombre: 'Aseos (junto a portería)', puntos: rect(965, 232, 1070, 282), centro: [1017, 257] },
  {
    id: 'pasillo',
    nombre: 'Pasillo principal',
    puntos: [
      [718, 168], [908, 168], [908, 232], [965, 232], [962, 285],
      [962, 640], [838, 640], [838, 285], [718, 285],
    ],
    centro: [900, 460],
  },
  { id: 'clase-1', nombre: 'Clase 1', puntos: rect(718, 288, 838, 442), centro: [778, 365] },
  { id: 'clase-2', nombre: 'Clase 2', puntos: rect(962, 288, 1070, 442), centro: [1016, 365] },
  { id: 'clase-3', nombre: 'Clase 3', puntos: rect(718, 450, 838, 635), centro: [778, 542] },
  { id: 'clase-4', nombre: 'Clase 4', puntos: rect(962, 450, 1070, 635), centro: [1016, 542] },
  { id: 'clase-5', nombre: 'Clase 5', puntos: rect(718, 642, 1070, 745), centro: [894, 693] },
  { id: 'comedor', nombre: 'Comedor', puntos: rect(90, 640, 425, 745), centro: [257, 692] },
  { id: 'direccion', nombre: 'Dirección', puntos: rect(435, 640, 625, 745), centro: [530, 692] },
  { id: 'aseos-sur', nombre: 'Aseos (junto a dirección)', puntos: rect(630, 640, 712, 745), centro: [671, 692] },
];

export const zonaPorId = (id) => ZONAS.find((z) => z.id === id) || null;
export const puntosSvg = (zona) => zona.puntos.map((p) => p.join(',')).join(' ');
