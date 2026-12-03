// Vista compacta / detallada y comparación de releases por grupo (Fase 2).
// JavaScript vanilla, sin frameworks, sin dependencias nuevas.
//
// Seguridad: TODO contenido dinámico proveniente del backend (títulos,
// trackers, metadatos...) se escapa con escapeHtml antes de insertar HTML.
// Nunca se usa onclick/onerror inline; las acciones usan data-* + delegación.
//
// No se inventa ningún dato: solo se muestran campos que el backend realmente
// entrega en cada torrent (`size_gb`, `seeders`, `tracker`, `spanish_support`,
// `audio_support`, `quality`, `codec`, `is_full_season`, `tech.*`). Si un
// campo no existe o es null, se marca como no disponible (NOT_AVAILABLE).
//
// Rediseño de presentación (sin cambios de datos ni de comportamiento):
// - Campos esenciales SIEMPRE visibles por release (título, resolución,
//   fuente, video, audio, tamaño, seeders, idioma, evaluación técnica +
//   acción de descarga); los no disponibles se marcan con NOT_AVAILABLE.
// - Tracker, edición, BPP y notas secundarias van en un <details> accesible;
//   no se eliminan del DOM ni del flujo.
// - El modo detallado deja de usar una tabla de doce columnas: composición
//   adaptable por release, sin scroll horizontal, con marca de "mejor del
//   grupo" (solo si hay 2+ releases) y texto sr-only.
// - Badges con pares de contraste de los tokens existentes (WCAG AA), nunca
//   el color como único indicador; la evaluación técnica sigue identificada
//   como ESTIMACIÓN (no medición del archivo).
(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api; // Node.js (tests)
  }
  if (root) {
    root.MTReleaseCompare = api; // navegador (script clásico)
  }
})(typeof window !== "undefined" ? window : this, function () {
  "use strict";

  // --- Escapado de HTML (mismo criterio que app.js) -------------------------
  function escapeHtml(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  // Escapado para valores interpolados en atributos HTML (mismas reglas:
  // neutraliza comillas, &, < y >). `escapeHtml` ya escapa comillas; se expone
  // con nombre explícito para atributos. Se aplica UNA vez sobre valores
  // crudos, nunca sobre cadenas ya escapadas.
  function escapeAttr(value) {
    return escapeHtml(value);
  }

  // --- Etiquetas visibles de los datos reales por release -------------------
  // Las claves corresponden a campos que devuelve /api/search; no hay
  // etiquetas para datos inexistentes.
  var FIELD_LABELS = {
    resolucion: "Resolución",
    fuente: "Fuente",
    video: "Video",
    hdr: "HDR",
    audio: "Audio",
    size: "Tamaño",
    seeders: "Seeders",
    idioma: "Idioma",
    bpp: "BPP",
    tech: "Evaluación técnica",
    tracker: "Tracker",
    edicion: "Edición",
    notas: "Notas",
  };

  // Marcador de campo no disponible (no es un dato inventado).
  var NOT_AVAILABLE = "—";

  // Modos de vista soportados.
  var VIEW_MODES = { compacta: "compacta", detallada: "detallada" };

  function neutralBadgeClasses(lightSurface) {
    return lightSurface
      ? "bg-surface-container-high text-on-surface border-outline-variant"
      : "bg-tech-border/40 text-tech-text border-tech-secondary/60";
  }

  // Colores del veredicto de calidad estimada (mismos tokens que app.js).
  // Pares de contraste WCAG AA de los tokens existentes ("Sala de Control"):
  // fondo a todo color + texto `on-*` emparejado (no se diluye con /20),
  // más siempre la etiqueta de texto y la nota de estimación (el color no es
  // el único indicador de estado).
  var TECH_TIER_CLASSES = {
    remux: "bg-primary-fixed text-on-primary-fixed border-primary-fixed-dim",
    excelente: "bg-tertiary-fixed text-on-tertiary-fixed border-tertiary-fixed-dim",
    muy_bueno: "bg-tertiary-fixed-dim text-on-tertiary-fixed-variant border-tertiary-fixed-dim",
    correcto: "bg-secondary-fixed text-on-secondary-fixed border-secondary-fixed-dim",
    flojo: "bg-error-container text-on-error-container border-error-container",
    sin_datos: "bg-tech-border/40 text-tech-text border-tech-secondary/60",
  };

  function toFiniteOrNull(value) {
    if (value === null || value === undefined || value === "") return null;
    var num = Number(value);
    return Number.isFinite(num) ? num : null;
  }

  // Normaliza un torrent del backend SIN inventar campos.
  // Devuelve null cuando el dato no existe; no completa valores por defecto
  // salvo `is_full_season`/`title` que son seguros.
  function releaseData(t) {
    var x = t || {};
    var tech = x.tech || {};

    var resolution =
      x.quality && x.quality !== "Desconocida"
        ? x.quality
        : tech.resolution || null;
    var codec = tech.video_codec || x.codec || null;
    var bitDepth =
      tech.bit_depth !== null && tech.bit_depth !== undefined && tech.bit_depth !== ""
        ? String(tech.bit_depth) + "-bit"
        : null;
    var videoParts = [resolution, codec, bitDepth].filter(Boolean);

    var bpp = typeof tech.bpp === "number" && Number.isFinite(tech.bpp) ? tech.bpp : null;
    var score =
      typeof tech.score === "number" && Number.isFinite(tech.score) ? tech.score : null;
    var mbps =
      typeof tech.mbps === "number" && Number.isFinite(tech.mbps) ? tech.mbps : null;
    var sizeGb = toFiniteOrNull(x.size_gb);
    var seeders = toFiniteOrNull(x.seeders);

    return {
      title: String(x.title === null || x.title === undefined ? "" : x.title),
      // Fuente (REMUX/BluRay/WEB-DL/WEBRip/HDTV/DVDRip) inferida del nombre
      fuente: tech.source || null,
      // Video: resolución + códec + profundidad de color, todo del backend
      video: videoParts.length ? videoParts.join(" · ") : null,
      resolution: resolution || null,
      codec: codec || null,
      bit_depth: bitDepth || null,
      // HDR (DV/HDR10+/HDR10/HLG) inferido del nombre
      hdr: tech.hdr || null,
      // Audio: formato detectado; nunca se confunde con el idioma
      audio: x.audio_support || tech.audio || null,
      size_gb: sizeGb,
      seeders: seeders,
      // Idioma: soporte detectado en el nombre (Latino/Castellano/Subtitulado)
      idioma: x.spanish_support || null,
      // BPP y evaluación técnica estimada por el backend
      bpp: bpp,
      bpp_note: tech.bpp_note || null,
      tech_label: tech.tier_label || null,
      tier: tech.tier || null,
      score: score,
      mbps: mbps,
      // Extras que el backend también entrega (vista detallada)
      edition: tech.edition || null,
      release_group: tech.release_group || null,
      tracker: x.tracker || null,
      magnet: x.magnet || null,
      is_full_season: Boolean(x.is_full_season),
      season: x.season === null || x.season === undefined ? null : x.season,
      episode: x.episode === null || x.episode === undefined ? null : x.episode,
    };
  }

  function formatSizeGB(sizeGb) {
    if (sizeGb === null || sizeGb === undefined) return NOT_AVAILABLE;
    return sizeGb + " GB";
  }

  function formatBpp(d) {
    if (d.bpp === null) return NOT_AVAILABLE;
    return d.bpp.toFixed(3);
  }

  function formatTech(d) {
    if (!d.tech_label) return NOT_AVAILABLE;
    var score = d.score === null ? "" : " (" + Math.round(d.score) + "/100)";
    return d.tech_label + score;
  }

  // Chip etiquetado: solo se llama cuando hay dato disponible.
  // (Conservado por compatibilidad; la vista usa campos etiquetados.)
  function metaChip(label, value, extraClass, title) {
    return (
      '<span class="mt-chip mt-badge px-2 py-1 flex-shrink-0 ' +
      (extraClass || "bg-tech-border/40 text-tech-text border-tech-secondary/60") +
      ' text-[10px] font-medium rounded border inline-flex items-center gap-1"' +
      (title ? ' title="' + escapeAttr(title) + '"' : "") +
      '><span class="text-tech-secondary">' + escapeHtml(label) + "</span> " +
      escapeHtml(value) +
      "</span>"
    );
  }

  // Badge de resolución derivado del título (misma lógica que app.js).
  // Fondos a todo color + texto emparejado (contraste AA); siempre hay texto.
  function qualityBadge(title, lightSurface) {
    var text = String(title || "").toLowerCase();
    if (text.indexOf("remux") !== -1) {
      return { cls: "bg-primary-fixed text-on-primary-fixed border-primary-fixed-dim", text: "REMUX" };
    }
    if (text.indexOf("2160p") !== -1 || text.indexOf("4k") !== -1) {
      return { cls: "bg-secondary-fixed text-on-secondary-fixed border-secondary-fixed-dim", text: "4K UHD" };
    }
    if (text.indexOf("1080p") !== -1) {
      return { cls: "bg-tertiary-fixed text-on-tertiary-fixed border-tertiary-fixed-dim", text: "1080p" };
    }
    if (text.indexOf("webrip") !== -1 || text.indexOf("web-dl") !== -1) {
      return { cls: neutralBadgeClasses(lightSurface), text: "WEB-DL" };
    }
    return { cls: neutralBadgeClasses(lightSurface), text: "BDRip / Estándar" };
  }

  function spanishBadge(idioma, lightSurface) {
    if (!idioma) return "";
    var colorClass = neutralBadgeClasses(lightSurface);
    if (idioma === "Latino" || idioma === "Castellano") {
      colorClass = "bg-tertiary-fixed text-on-tertiary-fixed border-tertiary-fixed-dim";
    }
    return (
      '<span class="px-2 py-1 flex-shrink-0 ' + colorClass +
      ' text-[10px] font-bold rounded border lowercase inline-flex items-center" title="Soporte de idioma detectado en el título">' +
      '<span class="material-symbols-outlined text-[10px] mr-1" aria-hidden="true">language</span>' +
      escapeHtml(idioma) + "</span>"
    );
  }

  function fullSeasonBadge(d) {
    if (!d.is_full_season) return "";
    return (
      '<span class="px-2 py-1 bg-tertiary-fixed text-on-tertiary-fixed border-tertiary-fixed-dim flex-shrink-0 text-[10px] font-medium rounded border">' +
      '<span class="material-symbols-outlined text-[10px] mr-1" aria-hidden="true">star</span>Temporada Completa</span>'
    );
  }

  // ===========================================================================
  // Fase 4: selección múltiple hacia Deluge (lote).
  //
  // La selección se limita a torrents ACEPTABLES y ACCESIBLES: visibles en el
  // grupo (ya pasaron los filtros del usuario) + `magnet` no vacío + esquema
  // `magnet:` o URL HTTP(S). No se inventa nada; el backend REVALIDA todo
  // (SSRF, magnet, `.torrent`, token) en /api/deluge/add-batch.
  //
  // Clave de deduplicación (misma semántica que backend): infohash normalizado
  // (`infohash`) > magnet normalizado > URL de `.torrent`. Sin contar ni enviar
  // dos veces el mismo torrent.
  // ===========================================================================

  // Semántica de aceptación/acceso: hay un enlace usable (no "Sin link").
  function esSeleccionable(d) {
    if (!d || typeof d.magnet !== "string") return false;
    var m = d.magnet.trim();
    if (!m) return false;
    var low = m.toLowerCase();
    return low.indexOf("magnet:") === 0 || low.indexOf("http://") === 0 || low.indexOf("https://") === 0;
  }

  // Infohash normalizado (hex minúsculas 40; base32 32 -> hex; hex 20-42 len),
  // reutilizando la semántica de backend `utils.dedupe.extract_infohash`.
  var INFOHASH_HEX_RE = /^[0-9a-fA-F]{40}$/;
  var INFOHASH_HEX_LENIENTE_RE = /^[0-9a-fA-F]{20,42}$/;
  var INFOHASH_BASE32_RE = /^[a-zA-Z2-7]{32}$/;
  var BTIH_RE = /urn:btih:([a-zA-Z0-9]+)/i;
  var BASE32_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

  function base32AHex(b32) {
    var s = String(b32 || "").toUpperCase();
    var bits = "";
    for (var i = 0; i < s.length; i++) {
      var v = BASE32_ALPHABET.indexOf(s.charAt(i));
      if (v < 0) return null;
      bits += ("00000" + v.toString(2)).slice(-5);
    }
    var hex = "";
    for (var j = 0; j + 4 <= bits.length; j += 4) {
      hex += parseInt(bits.substr(j, 4), 2).toString(16);
    }
    return hex.length === 40 ? hex : null;
  }

  function infohashDeMagnet(magnet) {
    if (!magnet || typeof magnet !== "string") return null;
    var m = magnet.match(BTIH_RE);
    if (!m) return null;
    var raw = m[1];
    if (INFOHASH_HEX_RE.test(raw)) return raw.toLowerCase();
    if (INFOHASH_HEX_LENIENTE_RE.test(raw)) return raw.toLowerCase();
    if (INFOHASH_BASE32_RE.test(raw)) return base32AHex(raw);
    return null;
  }

  // Clave estable para deduplicación de selección/envío. `t` puede ser un
  // torrent crudo del backend o un `d` normalizado (`{magnet}`).
  function dedupeKey(t) {
    var magnet = t && typeof t.magnet === "string" ? t.magnet.trim() : "";
    if (!magnet) return "";
    if (magnet.toLowerCase().indexOf("magnet:") === 0) {
      var ih = infohashDeMagnet(magnet);
      if (ih) return "infohash:" + ih;
      return "magnet:" + magnet.toLowerCase();
    }
    return "url:" + magnet.toLowerCase();
  }

  // Mantiene solo las claves aún presentes, sin mutar el Map recibido.
  function pruneSelection(selectionMap, torrents) {
    var selected = selectionMap instanceof Map ? selectionMap : new Map();
    var currentKeys = new Set(
      (Array.isArray(torrents) ? torrents : [])
        .map(dedupeKey)
        .filter(function (key) { return Boolean(key); })
    );
    var pruned = new Map();
    selected.forEach(function (value, key) {
      if (currentKeys.has(key)) pruned.set(key, value);
    });
    return pruned;
  }

  // Checkbox accesible de selección (solo para torrents aceptables/accesibles).
  // NO se usa onclick inline; eventos delegados + data-* escapados.
  function seleccionCheckboxHTML(d, seleccion, lightSurface) {
    if (!seleccion || !seleccion.activa) return "";
    if (!esSeleccionable(d)) return "";
    var key = dedupeKey(d);
    var marcado = seleccion.seleccionadas && typeof seleccion.seleccionadas.has === "function"
      ? seleccion.seleccionadas.has(key)
      : (Array.isArray(seleccion.seleccionadas) && seleccion.seleccionadas.indexOf(key) !== -1);
    var grupoKey = seleccion.grupoKey || "";
    var grupoTitulo = seleccion.grupoTitulo || d.title || "";
    var temporada = d.season === null || d.season === undefined ? "" : String(d.season);
    var label = "Seleccionar " + (d.title || "release") + " para envío múltiple a Deluge";
    return (
      '<label class="mt-select inline-flex items-center gap-1.5 text-[11px] ' +
      (lightSurface ? "text-on-surface-variant" : "text-tech-secondary") +
      ' cursor-pointer select-none">' +
      '<input type="checkbox" class="h-4 w-4 accent-primary" data-torrent-select ' +
      'data-dedupe-key="' + escapeAttr(key) + '"' +
      ' data-magnet="' + escapeAttr(d.magnet) + '"' +
      ' data-titulo="' + escapeAttr(d.title || "") + '"' +
      ' data-grupo-key="' + escapeAttr(grupoKey) + '"' +
      ' data-obra="' + escapeAttr(grupoTitulo) + '"' +
      ' data-temporada="' + escapeAttr(temporada) + '"' +
      ' data-es-temporada-completa="' + (d.is_full_season ? "true" : "false") + '"' +
      ' aria-label="' + escapeAttr(label) + '"' +
      (marcado ? " checked" : "") +
      "> <span>Seleccionar</span></label>"
    );
  }

  // Botones de acción (copiar magnet / enviar a Deluge). Idénticos a los
  // existentes; siguen usando delegación de eventos con data-* escapados.
  // `data-magnet-copy`, `data-magnet-deluge`, `data-role="deluge-icon"`,
  // `.btn-text`, `bg-primary`, `text-on-primary` se conservan intactos.
  function releaseActionsHTML(d) {
    var safeMagnet = escapeAttr(d.magnet || "");
    var copyBtnHTML = d.magnet
      ? '<button type="button" data-magnet-copy="' + safeMagnet + '" class="text-on-surface-variant hover:text-primary transition-colors p-3 rounded-lg bg-surface-container-low hover:bg-surface-container border border-outline-variant" title="Copiar Magnet" aria-label="Copiar magnet del release">' +
        '<span class="material-symbols-outlined text-[16px]" aria-hidden="true">content_copy</span></button>'
      : "";
    var delugeBtnHTML = d.magnet
      ? '<button type="button" data-magnet-deluge="' + safeMagnet + '" class="bg-primary text-on-primary hover:bg-primary-container px-4 py-3 rounded-lg text-sm font-medium flex items-center gap-2 transition-all flex-grow md:flex-grow-0 justify-center group/deluge shadow-control">' +
        '<span class="material-symbols-outlined text-[16px]" data-role="deluge-icon" aria-hidden="true">cloud_download</span> <span class="btn-text">Enviar a Deluge</span></button>'
      : '<span class="text-xs text-on-surface-variant">Sin link</span>';
    return copyBtnHTML + delugeBtnHTML;
  }

  // Chips etiquetados de los datos requeridos (solo los disponibles).
  // Se usan en la vista compacta; nunca se inventa contenido.
  function requiredChipsHTML(d) {
    var chips = [];
    if (d.fuente) chips.push(metaChip(FIELD_LABELS.fuente, d.fuente, null, "Fuente inferida del nombre"));
    if (d.video) chips.push(metaChip(FIELD_LABELS.video, d.video, null, "Resolución + códec + bits de color del backend"));
    if (d.hdr) chips.push(metaChip(FIELD_LABELS.hdr, d.hdr, "bg-secondary-fixed text-on-secondary-fixed border-secondary-fixed-dim", "Rango dinámico HDR detectado en el nombre"));
    if (d.audio) chips.push(metaChip(FIELD_LABELS.audio, d.audio, "bg-tertiary-fixed text-on-tertiary-fixed border-tertiary-fixed-dim", "Formato de audio detectado en el nombre"));
    if (d.size_gb !== null) chips.push(metaChip(FIELD_LABELS.size, formatSizeGB(d.size_gb), null, "Tamaño del release"));
    if (d.seeders !== null) chips.push(metaChip(FIELD_LABELS.seeders, String(d.seeders), null, "Seeders reportados por el indexer"));
    if (d.idioma) chips.push(metaChip(FIELD_LABELS.idioma, d.idioma, "bg-tertiary-fixed text-on-tertiary-fixed border-tertiary-fixed-dim", "Soporte de idioma detectado en el nombre"));
    if (d.bpp !== null) {
      chips.push(metaChip(FIELD_LABELS.bpp, formatBpp(d), null, "Bits por píxel estimados con " + (d.mbps !== null ? "bitrate " + d.mbps + " Mbps" : "tamaño÷duración") + ". Estimación, no medición del archivo."));
    } else if (d.bpp_note) {
      chips.push(metaChip(FIELD_LABELS.bpp, NOT_AVAILABLE, null, d.bpp_note));
    }
    if (d.tech_label && d.tier !== "sin_datos") {
      chips.push(metaChip(FIELD_LABELS.tech, formatTech(d), TECH_TIER_CLASSES[d.tier] || TECH_TIER_CLASSES.sin_datos, "Calidad estimada por el backend. Estimación, no medición del archivo."));
    } else if (d.tech_label) {
      chips.push(metaChip(FIELD_LABELS.tech, formatTech(d), TECH_TIER_CLASSES.sin_datos, "Sin datos suficientes para estimar la calidad técnica."));
    }
    return chips.join("");
  }

  // ===========================================================================
  // Presentación reorganizada (sin perder datos ni cambiar hooks funcionales)
  //
  // Campos ESENCIALES siempre visibles por release (título, resolución,
  // fuente, video, audio, tamaño, seeders, idioma, evaluación técnica) +
  // acción de descarga. Campo no disponible => NOT_AVAILABLE ("—"); nunca se
  // inventa. Tracker, edición, BPP y notas secundarias van en un <details>
  // accesible (nombre claro, estado nativo open/cerrado) sin salir del DOM.
  // ===========================================================================

  // Nota sr-only para marcar "mejor del grupo" sin depender solo del color.
  function bestSrOnly(label) {
    return '<span class="sr-only"> (' + escapeHtml(label || "Mejor del grupo") + ")</span>";
  }

  // Celda etiquetada (dt/dd) de la grilla; `valueHTML` va ya escapado.
  function fieldHTML(label, valueHTML, extraClass) {
    return (
      '<div class="release-field' + (extraClass ? " " + extraClass : "") + '">' +
      '<dt class="release-field-label">' + escapeHtml(label) + "</dt>" +
      '<dd class="release-field-value">' + valueHTML + "</dd>" +
      "</div>"
    );
  }

  // "Video": cadena real del backend `releaseData().video`
  // (resolución · códec · bits de color, solo lo entregado). La resolución
  // también se muestra en su propio campo; no duplica datos inventados.
  // Ausente => NOT_AVAILABLE.
  function videoDetailText(d) {
    return d.video ? escapeHtml(d.video) : NOT_AVAILABLE;
  }

  // Badge de evaluación técnica: etiqueta + score + ESTIMACIÓN explícita.
  function techBadgeHTML(d, lightSurface) {
    var cls =
      d.tier && d.tier !== "sin_datos" && TECH_TIER_CLASSES[d.tier]
        ? TECH_TIER_CLASSES[d.tier]
        : neutralBadgeClasses(lightSurface);
    var body = d.tech_label ? escapeHtml(formatTech(d)) : NOT_AVAILABLE;
    var title = d.tier === "sin_datos"
      ? "Sin datos suficientes para estimar la calidad técnica. Estimación, no medición del archivo."
      : "Calidad estimada por el backend. Estimación, no medición del archivo.";
    var estimation = d.tech_label
      ? ' <span class="mt-estimation">estimación</span>'
      : "";
    return (
      '<span class="mt-badge mt-badge-tech ' + cls + '" title="' + escapeAttr(title) + '">' +
      body + estimation + "</span>"
    );
  }

  // Grilla de campos esenciales; `marks` marca "mejor del grupo" (solo
  // seeders/score; BPP marcado dentro de detalles). `bestSrOnly` + clase
  // `is-best`: no se usa solo el color.
  function essentialFieldsHTML(d, lightSurface, marks) {
    marks = marks || {};
    var seedersValue = d.seeders === null ? NOT_AVAILABLE : escapeHtml(String(d.seeders));
    var idiomaValue = d.idioma ? spanishBadge(d.idioma, lightSurface) : NOT_AVAILABLE;
    var techExtraClass = "release-field-tech";
    var fields = [
      fieldHTML(FIELD_LABELS.resolucion, d.resolution ? escapeHtml(d.resolution) : NOT_AVAILABLE),
      fieldHTML(FIELD_LABELS.fuente, d.fuente ? escapeHtml(d.fuente) : NOT_AVAILABLE),
      fieldHTML(FIELD_LABELS.video, videoDetailText(d)),
      fieldHTML(FIELD_LABELS.audio, d.audio ? escapeHtml(d.audio) : NOT_AVAILABLE),
      fieldHTML(FIELD_LABELS.size, escapeHtml(formatSizeGB(d.size_gb))),
      fieldHTML(
        FIELD_LABELS.seeders,
        seedersValue + (marks.seeders ? bestSrOnly("Más seeders del grupo") : ""),
        marks.seeders ? "is-best" : ""
      ),
      fieldHTML(FIELD_LABELS.idioma, idiomaValue),
      fieldHTML(
        FIELD_LABELS.tech,
        techBadgeHTML(d, lightSurface) + (marks.score ? bestSrOnly("Mejor evaluación técnica del grupo") : ""),
        techExtraClass + (marks.score ? " is-best" : "")
      ),
    ];
    // HDR (DV/HDR10+/HDR10/HLG) solo si está detectado; no se afirma SDR por
    // ausencia (no se pierde el dato actual).
    if (d.hdr) fields.push(fieldHTML(FIELD_LABELS.hdr, escapeHtml(d.hdr), "release-field-hdr"));
    return '<dl class="release-essentials">' + fields.join("") + "</dl>";
  }

  // <details> accesible con tracker, edición, BPP y notas secundarias.
  // Nada se elimina del DOM; campo ausente => NOT_AVAILABLE.
  function secondaryDetailsHTML(d, lightSurface, marks) {
    marks = marks || {};
    // Notas secundarias reales que entrega el backend (no se inventa nada).
    var notes = [];
    if (d.release_group) notes.push("Grupo: " + escapeHtml(d.release_group));
    if (d.mbps !== null) notes.push(escapeHtml(String(d.mbps)) + " Mbps");
    if (d.is_full_season) notes.push("Temporada completa");
    // BPP (aquí, no entre los esenciales) con nota y marca de estimación.
    var bppValue = escapeHtml(formatBpp(d));
    var bppHTML = bppValue +
      (d.bpp !== null ? ' <span class="release-secondary-note">estimación, no medición del archivo</span>' : "");
    var bppNotes = [];
    if (d.bpp_note) bppNotes.push(escapeHtml(d.bpp_note));
    var bppTitle = "Bits por píxel estimados con " +
      (d.mbps !== null ? "bitrate " + d.mbps + " Mbps" : "tamaño÷duración") +
      ". Estimación, no medición del archivo.";
    var bppCellHTML = '<span title="' + escapeAttr(bppTitle) + '">' + bppHTML + "</span>" +
      (bppNotes.length ? '<span class="release-secondary-note block">' + bppNotes.join(" · ") + "</span>" : "");

    var rows = [
      fieldHTML(FIELD_LABELS.tracker, d.tracker ? escapeHtml(d.tracker) : NOT_AVAILABLE),
      fieldHTML(FIELD_LABELS.edicion, d.edition ? escapeHtml(d.edition) : NOT_AVAILABLE),
      fieldHTML(
        FIELD_LABELS.bpp,
        bppCellHTML + (marks.bpp ? bestSrOnly("Mejor BPP del grupo") : ""),
        marks.bpp ? "is-best" : ""
      ),
      fieldHTML(FIELD_LABELS.notas, notes.length ? notes.join(" · ") : NOT_AVAILABLE),
    ];
    return (
      '<details class="release-details">' +
      '<summary class="release-details-summary">' +
      '<span class="material-symbols-outlined text-[16px] release-details-icon" aria-hidden="true">tune</span>' +
      '<span class="release-details-name">Detalles adicionales</span>' +
      '<span class="release-details-hint">tracker · edición · BPP · notas</span>' +
      "</summary>" +
      '<dl class="release-secondary">' + rows.join("") + "</dl>" +
      "</details>"
    );
  }

  // Cabecera de identidad del release (título + badges + selección).
  function releaseHeaderHTML(d, badge, lightSurface, seleccion, selLight) {
    return (
      '<div class="release-card-header">' +
      '<div class="release-badges">' +
      fullSeasonBadge(d) +
      '<span class="mt-badge px-2 py-1 ' + badge.cls + ' flex-shrink-0 text-[10px] font-medium rounded border">' + escapeHtml(badge.text) + "</span>" +
      spanishBadge(d.idioma, lightSurface) +
      "</div>" +
      seleccionCheckboxHTML(d, seleccion, selLight) +
      '<h4 class="release-title" title="' + escapeAttr(d.title) + '">' + escapeHtml(d.title) + "</h4>" +
      "</div>"
    );
  }

  // --- Vista compacta --------------------------------------------------------
  // Tarjeta por release: identidad (título+badges+selección), grilla de
  // esenciales, detalles expandibles y acciones separadas. Más breve que el
  // modo detallado. Lista real (role="list"), sin tabla.
  function renderCompactTorrents(torrents, seleccion) {
    var list = (torrents || []).map(function (t) {
      var d = releaseData(t);
      var badge = qualityBadge(d.title);
      return (
        '<li class="release-compact release-card release-card-compact bg-tech-surface rounded-lg p-2.5 border border-tech-border">' +
        releaseHeaderHTML(d, badge, false, seleccion, false) +
        essentialFieldsHTML(d, false, null) +
        secondaryDetailsHTML(d, false, null) +
        '<div class="release-actions flex flex-wrap items-center gap-2">' + releaseActionsHTML(d) + "</div>" +
        "</li>"
      );
    }).join("");
    return '<ul class="release-list-compact flex flex-col gap-2" role="list">' + list + "</ul>";
  }

  // --- Vista detallada: composición adaptable por release (sin tabla) --------
  // Mantiene comparabilidad: misma información + marca de "mejor del grupo"
  // (sr-only + clase is-best; requiere 2+ releases). NO usa tabla de doce
  // columnas; NO requiere scroll horizontal; no se pierde ningún dato.
  function renderDetailedTorrents(torrents, captionTitle, seleccion) {
    var items = (torrents || []).map(function (t) { return releaseData(t); });
    if (items.length === 0) return "";

    // Mejores valores del grupo para comparar de forma clara (datos reales).
    var best = { seeders: null, bpp: null, score: null };
    items.forEach(function (d) {
      if (d.seeders !== null && (best.seeders === null || d.seeders > best.seeders)) best.seeders = d.seeders;
      if (d.bpp !== null && (best.bpp === null || d.bpp > best.bpp)) best.bpp = d.bpp;
      if (d.score !== null && (best.score === null || d.score > best.score)) best.score = d.score;
    });
    // Marcar "mejor del grupo" solo tiene sentido si hay 2+ releases que comparar.
    var tied = function (value, bestValue) {
      return items.length > 1 && value !== null && bestValue !== null && value === bestValue;
    };

    var cards = items.map(function (d) {
      var badge = qualityBadge(d.title, true);
      var marks = {
        seeders: tied(d.seeders, best.seeders),
        bpp: tied(d.bpp, best.bpp),
        score: tied(d.score, best.score),
      };
      return (
        '<li class="release-card release-card-detailed">' +
        releaseHeaderHTML(d, badge, true, seleccion, true) +
        essentialFieldsHTML(d, true, marks) +
        secondaryDetailsHTML(d, true, marks) +
        '<div class="release-actions flex flex-wrap items-center gap-2">' + releaseActionsHTML(d) + "</div>" +
        "</li>"
      );
    }).join("");

    return (
      '<div class="release-compare-wrap" role="region" aria-label="Comparación de releases del grupo" tabindex="0">' +
      '<p class="release-compare-caption">Comparación de releases' +
      (captionTitle ? " de " + escapeHtml(captionTitle) : "") +
      ". Los campos no entregados por el backend se marcan " + NOT_AVAILABLE + ". Las estimaciones técnicas no son mediciones del archivo.</p>" +
      '<ul class="release-list release-list-detailed release-compare text-on-surface bg-surface-container-low rounded-lg" role="list">' + cards + "</ul>" +
      "</div>"
    );
  }

  // Punto de entrada: renderiza las releases de un grupo según el modo.
  // `torrents` NO se muta. mode: "compacta" | "detallada".
  function renderTorrentsForGroup(torrents, mode, captionTitle, seleccion) {
    var lista = Array.isArray(torrents) ? torrents : [];
    if (mode === VIEW_MODES.compacta) {
      return renderCompactTorrents(lista, seleccion);
    }
    return renderDetailedTorrents(lista, captionTitle, seleccion);
  }

  return {
    escapeHtml: escapeHtml,
    escapeAttr: escapeAttr,
    FIELD_LABELS: FIELD_LABELS,
    NOT_AVAILABLE: NOT_AVAILABLE,
    VIEW_MODES: VIEW_MODES,
    TECH_TIER_CLASSES: TECH_TIER_CLASSES,
    releaseData: releaseData,
    renderCompactTorrents: renderCompactTorrents,
    renderDetailedTorrents: renderDetailedTorrents,
    renderTorrentsForGroup: renderTorrentsForGroup,
    // Fase 4: selección múltiple
    dedupeKey: dedupeKey,
    pruneSelection: pruneSelection,
    infohashDeMagnet: infohashDeMagnet,
    esSeleccionable: esSeleccionable,
    seleccionCheckboxHTML: seleccionCheckboxHTML,
  };
});
