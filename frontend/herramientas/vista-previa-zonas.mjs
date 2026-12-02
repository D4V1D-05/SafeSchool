// Dibuja las zonas de src/zonas.js sobre public/croquis.png para comprobar que calzan.
// Uso (desde la carpeta frontend):   node herramientas/vista-previa-zonas.mjs
// Luego abre el archivo  herramientas/vista-previa-zonas.html  en el navegador.
import fs from 'node:fs';
import { ZONAS, ANCHO_CROQUIS, ALTO_CROQUIS, puntosSvg } from '../src/zonas.js';

const colores = ['#e6194b', '#3cb44b', '#4363d8', '#f58231', '#911eb4', '#008080', '#9a6324', '#800000', '#808000', '#000075'];
const poligonos = ZONAS.map((z, i) => {
  const c = colores[i % colores.length];
  return `<polygon points="${puntosSvg(z)}" fill="${c}" fill-opacity="0.35" stroke="${c}" stroke-width="3"/>
  <circle cx="${z.centro[0]}" cy="${z.centro[1]}" r="6" fill="${c}"/>
  <text x="${z.centro[0]}" y="${z.centro[1] - 12}" text-anchor="middle" font-size="22" font-weight="700" stroke="#fff" stroke-width="5" paint-order="stroke" fill="#000">${z.id}</text>`;
}).join('\n  ');

const html = `<!doctype html><meta charset="utf-8"><title>Vista previa de zonas</title>
<body style="margin:0;background:#222"><div style="position:relative;max-width:${ANCHO_CROQUIS}px;margin:auto">
<img src="../public/croquis.png" style="width:100%;display:block">
<svg viewBox="0 0 ${ANCHO_CROQUIS} ${ALTO_CROQUIS}" style="position:absolute;inset:0;width:100%;height:100%">
  ${poligonos}
</svg></div></body>`;
fs.writeFileSync(new URL('./vista-previa-zonas.html', import.meta.url), html);
console.log(`✅ ${ZONAS.length} zonas dibujadas. Abre frontend/herramientas/vista-previa-zonas.html en el navegador.`);
