// Verifica el renderizado seguro de Fase 2 (static/js/release_compare.js):
// vista compacta + detallada, campos reales del backend, escapado XSS,
// nada inventado. Se ejecuta desde tests/test_frontend_phase2.py; sale != 0 si falla.
"use strict";

const rc = require("../static/js/release_compare.js");

let failed = 0;
function check(cond, msg) {
  if (!cond) {
    failed += 1;
    console.log("FAIL: " + msg);
  } else {
    console.log("OK   " + msg);
  }
}

const XSS = '"><img src=x onerror=alert(1)><script>alert(2)</script>\'';

function assertEscaped(html, where) {
  // No puede haber etiquetas peligrosas sin escapar provenientes de datos.
  check(!/<img\s+src=x/i.test(html), where + ": <img no escapado");
  check(!/<script>/i.test(html), where + ": <script no escapado");
  // Comillas de atributo del payload neutralizadas.
  check(!html.includes('x onerror=alert(1)"'), where + ': comilla " no escapada');
  check(!html.includes("alert(1)'"), where + ": comilla ' no escapada");
}

// --- Release completo: todos los campos que el backend entrega -------------
const completo = {
  title: "Pelicula.2024.1080p.BluRay.HEVC.10bit.DV.HDR10.DTS-HD.MA.5.1-FGT",
  size_gb: 8.55,
  seeders: 123,
  tracker: "1337x",
  spanish_support: "Latino",
  audio_support: "DTS-HD / X",
  quality: "1080p",
  codec: "x265",
  is_full_season: false,
  magnet: "magnet:?xt=urn:btih:ABC&dn=x",
  season: null,
  episode: null,
  tech: {
    source: "BluRay",
    resolution: "1080p",
    video_codec: "HEVC",
    bit_depth: 10,
    hdr: "DV",
    audio: "DTS-HD MA 5.1",
    edition: null,
    release_group: "FGT",
    mbps: 12.34,
    bpp: 0.151,
    tier: "excelente",
    tier_label: "Excelente",
    score: 100,
    low_bitrate: false,
    estimated: true,
    fps: 24,
  },
};

const LABELS = ["Fuente", "Video", "HDR", "Audio", "Tamaño", "Seeders", "Idioma", "BPP", "Evaluación técnica"];

// ===========================================================================
// releaseData: normalización sin inventar datos
// ===========================================================================
const d = rc.releaseData(completo);
check(d.fuente === "BluRay", "fuente de tech.source");
check(d.video && d.video.includes("1080p") && d.video.includes("HEVC") && d.video.includes("10-bit"), "video resolución+códec+bits");
check(d.hdr === "DV", "HDR de tech.hdr");
check(d.audio === "DTS-HD / X", "audio prefiere audio_support");
check(d.size_gb === 8.55, "tamaño size_gb");
check(d.seeders === 123, "seeders");
check(d.idioma === "Latino", "idioma spanish_support");
check(d.bpp === 0.151, "bpp");
check(d.tech_label === "Excelente" && d.score === 100, "evaluación técnica tier_label+score");
check(d.tech_label !== undefined, "técnica");

// Campos ausentes => null, NUNCA inventados
const vacio = rc.releaseData({ title: "X" });
check(vacio.fuente === null, "fuente ausente => null");
check(vacio.video === null, "video ausente => null");
check(vacio.hdr === null, "HDR ausente => null");
check(vacio.audio === null, "audio ausente => null");
check(vacio.size_gb === null, "tamaño ausente => null");
check(vacio.seeders === null, "seeders ausente => null");
check(vacio.idioma === null, "idioma ausente => null");
check(vacio.bpp === null, "bpp ausente => null");
check(vacio.tech_label === null, "técnica ausente => null");
check(vacio.score === null, "score ausente => null");

// tech parcial (sin runtime => bpp null pero tier 'sin_datos' del backend)
const sinDatos = rc.releaseData({ title: "Y", size_gb: 1, seeders: 0, tech: { bpp: null, tier: "sin_datos", tier_label: "Sin datos", score: 0, estimated: true } });
check(sinDatos.bpp === null, "bpp null se respeta");
check(sinDatos.tech_label === "Sin datos", "tier sin_datos del backend se respeta");
check(sinDatos.seeders === 0, "seeders 0 real no se pierde");

// no muta la entrada
const antes = JSON.stringify(completo);
rc.renderDetailedTorrents([completo], "T");
rc.renderCompactTorrents([completo]);
check(JSON.stringify(completo) === antes, "no muta los torrents de entrada");

// ===========================================================================
// Vista detallada: tarjetas accesibles por release (sin tabla)
// ===========================================================================
const otro = Object.assign({}, completo, {
  title: "Pelicula.2024.2160p.WEB-DL.HEVC",
  seeders: 999,
  size_gb: 20,
  tech: Object.assign({}, completo.tech, { bpp: 0.05, score: 33, tier: "correcto", tier_label: "Correcta", source: "WEB-DL", hdr: null, bit_depth: null, video_codec: "HEVC" }),
});
const detailed = rc.renderDetailedTorrents([completo, otro], "Pelicula");

// Modo detallado rediseñado: composición adaptable por release, sin tabla de
// 12 columnas ni scroll horizontal. La estructura accesible se conserva.
check(
  detailed.includes('class="release-compare-wrap"') &&
    detailed.includes("<ul") &&
    detailed.includes('role="list"') &&
    detailed.includes('<li class="release-card release-card-detailed"') &&
    !detailed.includes("<table"),
  "detallada: renderiza tarjetas <ul role=list> + <li>, no tabla"
);
check(
  /<p class="release-compare-caption">/.test(detailed) &&
    detailed.includes("Comparación de releases") &&
    !detailed.includes("<caption"),
  "detallada: caption -> p.release-compare-caption"
);
check(
  detailed.includes("<dt") &&
    detailed.includes('class="release-field-label"') &&
    !detailed.includes('scope="col"') &&
    !detailed.includes("<th"),
  "detallada: encabezados de campo <dt class=release-field-label> (sin scope=col/<th)"
);
check(
  detailed.includes('<h4 class="release-title"') &&
    !detailed.includes('scope="row"') &&
    !detailed.includes("<th"),
  "detallada: encabezado de fila -> <h4 class=release-title> (sin scope=row/<th)"
);
check(
  !detailed.includes("overflow-x-auto") && !detailed.includes("<table"),
  "detallada: sin scroll horizontal (no overflow-x-auto, no tabla)"
);
check(detailed.includes('role="region"') && detailed.includes('tabindex="0"'), "detallada: región accesible por teclado");
check(detailed.includes("data-magnet-copy=") && detailed.includes("data-magnet-deluge="), "detallada: acciones preservadas");
check(!/onclick=|onerror=|onload=|onmouseover=/i.test(detailed), "detallada: sin handlers inline");

LABELS.forEach((label) => check(detailed.includes(label), "detallada: columna/dato etiquetado " + label));

// datos reales visibles
check(detailed.includes("BluRay") && detailed.includes("WEB-DL"), "detallada: fuente real");
check(detailed.includes("HEVC") && detailed.includes("10-bit"), "detallada: video real");
check(detailed.includes(">DV<"), "detallada: HDR real");
check(detailed.includes("DTS-HD / X"), "detallada: audio real");
check(detailed.includes("8.55 GB") && detailed.includes("20 GB"), "detallada: tamaño real");
check(detailed.includes("999"), "detallada: seeders real");
check(detailed.includes("Latino"), "detallada: idioma real");
check(detailed.includes("0.151"), "detallada: BPP real");
check(detailed.includes("Excelente"), "detallada: evaluación técnica real");

// mejor del grupo marcado cuando hay 2+ releases
check(detailed.includes("Mejor del grupo") || detailed.includes("Más seeders del grupo") || detailed.includes("Mejor BPP del grupo"), "detallada: mejor del grupo marcado");

// no disponible marcado, no inventado
check(detailed.includes(rc.NOT_AVAILABLE), "detallada: no disponible marcado");

// ordenar no pierde metadatos: el render reconstruye desde datos crudos
const reordenado = rc.renderDetailedTorrents([otro, completo], "Pelicula");
check(reordenado.includes("0.151") && reordenado.includes("BluRay") && reordenado.includes("DTS-HD / X"), "reordenar no pierde metadatos");

// ===========================================================================
// Vista compacta
// ===========================================================================
const compact = rc.renderCompactTorrents([completo, otro]);
check(compact.includes("release-list-compact"), "compacta: lista compacta");
check(compact.includes('role="list"'), "compacta: lista accesible");
check(!compact.includes("<table"), "compacta: no es tabla");
LABELS.forEach((label) => check(compact.includes(label), "compacta: dato etiquetado " + label));
check(compact.includes("data-magnet-copy=") && compact.includes("data-magnet-deluge="), "compacta: acciones preservadas");
check(!/onclick=|onerror=|onload=|onmouseover=/i.test(compact), "compacta: sin handlers inline");
check(compact.includes("0.151") && compact.includes("Excelente"), "compacta: BPP + evaluación técnica");
check(compact.includes("DTS-HD / X") || compact.includes("DTS-HD MA"), "compacta: audio");

// compacta solo muestra lo disponible (no inventa campos)
const compactVacio = rc.renderCompactTorrents([{ title: "Solo título" }]);
check(!compactVacio.includes("HDR"), "compacta: HDR ausente no se inventa");
// BPP ya no se omite si no hay dato: etiqueta BPP + "—" en <details>, nunca valor inventado.
const bppField = (
  compactVacio.match(/<dt class="release-field-label">BPP<\/dt><dd class="release-field-value">[\s\S]*?<\/dd>/) ||
  [""]
)[0];
check(
  compactVacio.includes('<details class="release-details">') &&
    compactVacio.includes('<dt class="release-field-label">BPP</dt>') &&
    bppField.includes(rc.NOT_AVAILABLE) &&
    !/>\s*0(\.0+)?\s*</.test(bppField) &&
    !bppField.includes("0.000") &&
    !/BPP<\/dt><dd[^>]*>\s*0(\.0+)?\s*</.test(compactVacio),
  "compacta: BPP ausente => etiqueta BPP con " + rc.NOT_AVAILABLE + " en <details>, no se inventa valor"
);

// ===========================================================================
// Escapado seguro antes de insertar HTML dinámico
// ===========================================================================
const malicioso = {
  title: XSS + " título",
  size_gb: 1,
  seeders: 1,
  tracker: XSS + " tracker",
  spanish_support: XSS, // valor raro: no se confía, se escapa
  audio_support: XSS,
  quality: XSS,
  codec: XSS,
  magnet: "magnet:?xt=urn:btih:X" + XSS,
  tech: {
    source: XSS, video_codec: XSS, bit_depth: XSS, hdr: XSS, audio: XSS,
    edition: XSS, release_group: XSS, tier_label: XSS, tier: "excelente",
    bpp: 0.1, score: 50, mbps: 1, estimated: true, resolution: XSS,
  },
};

assertEscaped(rc.renderDetailedTorrents([malicioso], XSS + " caption"), "detallada XSS");
assertEscaped(rc.renderCompactTorrents([malicioso]), "compacta XSS");

// escapeHtml expuesto y correcto
const esc = rc.escapeHtml(XSS);
check(!esc.includes("<") && !esc.includes(">") && !esc.includes('"') && !esc.includes("'"), "escapeHtml neutraliza");
check(esc.includes("&amp;") === false, "sin doble escape de payload sin &");
check(rc.escapeHtml("a & b").includes("&amp;"), "& escapado");

// ===========================================================================
// renderTorrentsForGroup: dispatch por modo + no muta + lista vacía segura
// ===========================================================================
check(rc.renderTorrentsForGroup([completo], "compacta", "T").includes("release-list-compact"), "dispatch compacta");
const dispatchDetallada = rc.renderTorrentsForGroup([completo], "detallada", "T");
check(
  dispatchDetallada.includes("release-compare-wrap") &&
    dispatchDetallada.includes("release-card-detailed") &&
    dispatchDetallada.includes("<li") &&
    !dispatchDetallada.includes("<table"),
  "dispatch detallada"
);
const dispatchDesconocido = rc.renderTorrentsForGroup([completo], "otro", "T");
check(
  dispatchDesconocido.includes("release-compare-wrap") &&
    dispatchDesconocido.includes("release-card-detailed") &&
    dispatchDesconocido.includes("<li") &&
    !dispatchDesconocido.includes("<table"),
  "modo desconocido => detallada"
);
check(rc.renderTorrentsForGroup([], "detallada", "T") === "", "lista vacía detallada => vacío");
check(rc.renderTorrentsForGroup([], "compacta", "T").includes("release-list-compact"), "lista vacía compacta segura");
check(rc.renderTorrentsForGroup(null, "detallada", "T") === "", "null seguro");

console.log(failed ? `\n${failed} comprobaciones FALLARON` : "\nTodas las comprobaciones OK");
process.exit(failed ? 1 : 0);
