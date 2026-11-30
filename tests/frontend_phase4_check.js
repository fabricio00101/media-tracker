// Fase 4: selección múltiple hacia Deluge — renderizado seguro de checkboxes
// de selección, deduplicación por magnet/infohash, sin handlers inline,
// sin inventar datos. Se ejecuta desde tests/test_frontend_phase4.py.
"use strict";

const rc = require("../static/js/release_compare.js");

let failed = 0;
function check(cond, msg) {
  if (!cond) { failed += 1; console.log("FAIL: " + msg); }
  else { console.log("OK   " + msg); }
}

const XSS = '"><img src=x onerror=alert(1)><script>alert(2)</script>\'';
const INFOHASH_A = "a".repeat(40);
const INFOHASH_B = "b".repeat(40);

function torrent(over) {
  return Object.assign({
    title: "Pelicula.2024.1080p.BluRay.HEVC",
    size_gb: 8, seeders: 10, tracker: "1337x",
    magnet: "magnet:?xt=urn:btih:" + INFOHASH_A + "&dn=x",
    is_full_season: false, season: null, episode: null,
    quality: "1080p", codec: "x265", spanish_support: null, audio_support: null,
    tech: {},
  }, over || {});
}

// ===========================================================================
// esSeleccionable: solo torrents aceptables y accesibles
// ===========================================================================
check(rc.esSeleccionable(torrent()) === true, "magnet válido => seleccionable");
check(rc.esSeleccionable(torrent({ magnet: "http://prowlarr:9696/api/download/1" })) === true, "URL HTTP(S) => seleccionable");
check(rc.esSeleccionable(torrent({ magnet: null })) === false, "sin magnet => NO seleccionable");
check(rc.esSeleccionable(torrent({ magnet: "" })) === false, "magnet vacío => NO seleccionable");
check(rc.esSeleccionable(torrent({ magnet: "   " })) === false, "magnet espacios => NO seleccionable");
check(rc.esSeleccionable(torrent({ magnet: "no-es-enlace" })) === false, "esquema inválido => NO seleccionable");
check(rc.esSeleccionable(torrent({ magnet: 123 })) === false, "magnet no string => NO seleccionable");

// ===========================================================================
// dedupeKey: infohash > magnet > url (misma semántica que backend)
// ===========================================================================
const k1 = rc.dedupeKey(torrent());
check(k1 === "infohash:" + INFOHASH_A, "infohash extraído");
check(rc.dedupeKey(torrent({ magnet: "magnet:?xt=urn:btih:" + INFOHASH_A + "&dn=otro&tr=udp://x" })) === k1, "mismo infohash, distinto dn/tr => misma clave");
check(rc.dedupeKey(torrent({ magnet: "magnet:?xt=urn:btih:" + INFOHASH_A.toUpperCase() })) === k1, "infohash hex mayúsculas normalizado");
check(rc.dedupeKey(torrent({ magnet: "magnet:?xt=urn:btih:" + INFOHASH_B })) !== k1, "infohash distinto => clave distinta");
check(rc.dedupeKey(torrent({ magnet: "magnet:?dn=x" })).indexOf("magnet:") === 0, "sin infohash => magnet normalizado");
check(rc.dedupeKey(torrent({ magnet: "HTTP://Example.com/x.torrent" })) === "url:http://example.com/x.torrent", "URL http(s) normalizada");
check(rc.dedupeKey(torrent({ magnet: null })) === "", "sin magnet => clave vacía");
const selectionForPrune = new Map([
  [k1, { magnet: torrent().magnet }],
  ["infohash:" + INFOHASH_B, { magnet: "magnet:?xt=urn:btih:" + INFOHASH_B }],
]);
const prunedSelection = rc.pruneSelection(selectionForPrune, [torrent()]);
check(prunedSelection.size === 1 && prunedSelection.has(k1), "pruneSelection conserva claves presentes");
check(!prunedSelection.has("infohash:" + INFOHASH_B), "pruneSelection elimina claves ausentes");
check(selectionForPrune.size === 2, "pruneSelection no muta el Map original");
check(
  rc.pruneSelection(
    new Map([[k1, { magnet: torrent().magnet }]]),
    [torrent({ magnet: "magnet:?xt=urn:btih:" + INFOHASH_A.toUpperCase() })]
  ).has(k1),
  "pruneSelection usa la misma normalización de infohash"
);
// base32 <-> hex del mismo infohash
function hexToBase32(hex) {
  const bytes = Buffer.from(hex, "hex");
  const alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = ""; bytes.forEach((b) => { bits += ("00000000" + b.toString(2)).slice(-8); });
  let out = ""; for (let i = 0; i + 5 <= bits.length; i += 5) out += alpha[parseInt(bits.substr(i, 5), 2)];
  return out;
}
const b32A = hexToBase32(INFOHASH_A);
check(rc.dedupeKey(torrent({ magnet: "magnet:?xt=urn:btih:" + b32A })) === k1, "base32 vs hex del mismo infohash => misma clave");
check(rc.infohashDeMagnet("magnet:?xt=urn:btih:" + b32A) === INFOHASH_A, "infohashDeMagnet base32 -> hex");

// ===========================================================================
// seleccionCheckboxHTML / render con `seleccion`
// ===========================================================================
const t = torrent();
const key = rc.dedupeKey(t);

// sin `seleccion` (Fase 2 intacta): NO se renderiza checkbox
let html = rc.renderDetailedTorrents([t], "P");
check(!html.includes("data-torrent-select"), "sin seleccion: no checkbox");
html = rc.renderCompactTorrents([t]);
check(!html.includes("data-torrent-select"), "compacta sin seleccion: no checkbox");

// con seleccion activa: checkbox accesible solo para seleccionables
const sel = { activa: true, seleccionadas: new Set(), grupoKey: "g1", grupoTitulo: "Película A" };
let det = rc.renderDetailedTorrents([t, torrent({ magnet: null, title: "Sin link" })], "P", sel);
check((det.match(/data-torrent-select/g) || []).length === 1, "checkbox solo para torrent aceptable/accesible");
check(det.includes('type="checkbox"'), "checkbox nativo");
check(det.includes('aria-label="Seleccionar'), "checkbox con etiqueta accesible");
check(det.includes('data-dedupe-key="' + key + '"'), "data-dedupe-key presente");
check(det.includes('data-magnet="'), "data-magnet presente");
check(det.includes('data-grupo-key="g1"'), "separación por obra: data-grupo-key");
check(det.includes('data-obra="Película A"'), "data-obra");
check(det.includes('data-temporada=""'), "data-temporada");
check(det.includes('data-es-temporada-completa="false"'), "data-es-temporada-completa");
check(!/onclick=|onerror=|onload=|onmouseover=/i.test(det), "sin handlers inline");

// estado `checked` restaurado desde la selección
const selMarcado = { activa: true, seleccionadas: new Set([key]), grupoKey: "g1", grupoTitulo: "P" };
let conMarca = rc.renderDetailedTorrents([t], "P", selMarcado);
check(/data-torrent-select[^>]*checked/.test(conMarca), "checked restaurado desde selección");
let conMarcaCompacta = rc.renderCompactTorrents([t], selMarcado);
check(/data-torrent-select[^>]*checked/.test(conMarcaCompacta), "compacta: checked restaurado");
// también acepta array como `seleccionadas`
let conArray = rc.renderDetailedTorrents([t], "P", { activa: true, seleccionadas: [key], grupoKey: "g1", grupoTitulo: "P" });
check(/data-torrent-select[^>]*checked/.test(conArray), "seleccionadas como array");

// temporada completa / temporada para separación
let pack = rc.renderDetailedTorrents([torrent({ is_full_season: true, season: 2, title: "Serie S02" })], "P",
  { activa: true, seleccionadas: new Set(), grupoKey: "serie", grupoTitulo: "Serie" });
check(pack.includes('data-es-temporada-completa="true"'), "pack de temporada marcado");
check(pack.includes('data-temporada="2"'), "temporada informada");

// ===========================================================================
// renderTorrentsForGroup pasa `seleccion`; no muta; escapa todo
// ===========================================================================
check(rc.renderTorrentsForGroup([t], "detallada", "P", sel).includes("data-torrent-select"), "renderTorrentsForGroup detallada + seleccion");
check(rc.renderTorrentsForGroup([t], "compacta", "P", sel).includes("data-torrent-select"), "renderTorrentsForGroup compacta + seleccion");
check(rc.renderTorrentsForGroup([t], "detallada", "P").includes("data-torrent-select") === false, "sin seleccion no rompe (retrocompatible)");

const malicioso = torrent({
  title: XSS + " título",
  tracker: XSS,
  magnet: "magnet:?xt=urn:btih:" + INFOHASH_A + XSS,
});
const antes = JSON.stringify(malicioso);
let mal = rc.renderDetailedTorrents([malicioso], XSS, { activa: true, seleccionadas: new Set(), grupoKey: XSS, grupoTitulo: XSS });
check(!/<img\s+src=x/i.test(mal), "XSS título/magnet escapado");
check(!/<script>/i.test(mal), "XSS <script> escapado");
check(!mal.includes('x onerror=alert(1)"'), "comilla \" no escapada");
check(!mal.includes("alert(1)'"), "comilla ' no escapada");
check(JSON.stringify(malicioso) === antes, "no muta la entrada");

console.log(failed ? `\n${failed} comprobaciones FALLARON` : "\nTodas las comprobaciones OK");
process.exit(failed ? 1 : 0);
