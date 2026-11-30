(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  root.MTSubtitleFilters = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const LANGUAGE_LABELS = {
    de: "Alemán",
    en: "Inglés",
    es: "Español",
    "es-la": "Latino",
    "es-mx": "Latino",
    fr: "Francés",
    it: "Italiano",
    pt: "Portugués",
  };
  const SUPPORTED_FORMATS = new Set(["ass", "srt", "ssa", "sub", "vtt"]);

  const getFileName = (subtitle) => {
    const files = subtitle?.attributes?.files;
    if (!Array.isArray(files)) return "";
    const file = files.find((item) => item && typeof item.file_name === "string");
    return file ? file.file_name : "";
  };

  const getFormat = (fileName) => {
    const match = /\.([a-z0-9]{1,8})$/i.exec(fileName.trim());
    return match ? match[1].toLowerCase() : "";
  };

  const isAutomaticallyTranslated = (attributes) =>
    attributes?.machine_translated === true || attributes?.ai_translated === true;

  const filterSubtitles = (subtitles, options = {}) => {
    if (!Array.isArray(subtitles)) return [];
    const format = typeof options.format === "string" ? options.format.toLowerCase() : "all";
    const translation =
      typeof options.translation === "string" ? options.translation : "all";

    return subtitles.filter((subtitle) => {
      const attributes = subtitle?.attributes;
      if (!attributes || typeof attributes !== "object" || Array.isArray(attributes)) {
        return false;
      }

      const subtitleFormat = getFormat(getFileName(subtitle));
      if (format === "other" && SUPPORTED_FORMATS.has(subtitleFormat)) return false;
      if (format !== "all" && format !== "other" && subtitleFormat !== format) {
        return false;
      }

      const automatic = isAutomaticallyTranslated(attributes);
      if (translation === "without-automatic" && automatic) return false;
      if (translation === "automatic" && !automatic) return false;
      if (translation === "foreign-parts" && attributes.foreign_parts_only !== true) {
        return false;
      }

      return true;
    });
  };

  const getLanguageLabel = (language) => {
    if (typeof language !== "string" || !language.trim()) return "Idioma no indicado";
    const code = language.trim().toLowerCase();
    return LANGUAGE_LABELS[code] || `Idioma: ${code}`;
  };

  const getTranslationLabels = (attributes) => {
    if (!attributes || typeof attributes !== "object") return [];
    const labels = [];
    if (attributes.ai_translated === true) labels.push("Traducido por IA");
    else if (attributes.machine_translated === true) labels.push("Traducción automática");
    if (attributes.foreign_parts_only === true) labels.push("Partes extranjeras");
    if (attributes.hearing_impaired === true) labels.push("Accesible");
    return labels;
  };

  return {
    filterSubtitles,
    getFileName,
    getFormat,
    getLanguageLabel,
    getTranslationLabels,
  };
});
