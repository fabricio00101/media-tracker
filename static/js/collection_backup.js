(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  root.MTCollectionBackup = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const FORMAT = "media-tracker-collection";
  const VERSION = 1;
  const MAX_FAVORITES = 5000;
  const MAX_HISTORY = 8;
  const MAX_QUERY_LENGTH = 500;
  const MAX_TITLE_LENGTH = 300;
  const MAX_OVERVIEW_LENGTH = 5000;

  const isObject = (value) =>
    value !== null && typeof value === "object" && !Array.isArray(value);

  const normalizeFavorite = (favorite, index) => {
    const number = index + 1;
    if (!isObject(favorite) || typeof favorite.key !== "string") {
      throw new Error(`El favorito ${number} no tiene una clave válida.`);
    }

    const key = favorite.key.trim();
    const info = favorite.info;
    if (!key || key.length > 512 || !isObject(info)) {
      throw new Error(`El favorito ${number} tiene datos incompletos.`);
    }

    if (typeof info.title !== "string" || !info.title.trim() ||
        info.title.trim().length > MAX_TITLE_LENGTH) {
      throw new Error(`El favorito ${number} no tiene un título válido.`);
    }

    const normalizedInfo = { title: info.title.trim() };
    if ((typeof info.year === "string" && info.year.length <= 20) ||
        (typeof info.year === "number" && Number.isFinite(info.year))) {
      normalizedInfo.year = info.year;
    }
    if (typeof info.overview === "string") {
      if (info.overview.length > MAX_OVERVIEW_LENGTH) {
        throw new Error(`La sinopsis del favorito ${number} es demasiado extensa.`);
      }
      normalizedInfo.overview = info.overview;
    }
    if (info.poster_url !== undefined && info.poster_url !== null && info.poster_url !== "") {
      if (typeof info.poster_url !== "string" || info.poster_url.length > 2048) {
        throw new Error(`El póster del favorito ${number} no es válido.`);
      }
      let poster;
      try {
        poster = new URL(info.poster_url);
      } catch (_) {
        throw new Error(`El póster del favorito ${number} no es una URL válida.`);
      }
      if (poster.protocol !== "https:" || poster.hostname !== "image.tmdb.org" ||
          poster.username || poster.password) {
        throw new Error(`El póster del favorito ${number} no pertenece a TMDB.`);
      }
      normalizedInfo.poster_url = poster.href;
    }

    if (info.id !== undefined) {
      if ((typeof info.id !== "string" && typeof info.id !== "number") ||
          (typeof info.id === "number" && !Number.isFinite(info.id)) ||
          String(info.id).length > 100) {
        throw new Error(`El ID del favorito ${number} no es válido.`);
      }
      normalizedInfo.id = info.id;
    }
    if (info.media_type === "movie" || info.media_type === "tv") {
      normalizedInfo.media_type = info.media_type;
    }

    let addedAt = "1970-01-01T00:00:00.000Z";
    if (favorite.added_at !== undefined) {
      if (typeof favorite.added_at !== "string" || favorite.added_at.length > 50 ||
          !Number.isFinite(Date.parse(favorite.added_at))) {
        throw new Error(`La fecha del favorito ${number} no es válida.`);
      }
      addedAt = new Date(favorite.added_at).toISOString();
    }

    return { key, info: normalizedInfo, added_at: addedAt };
  };

  const normalizeFavorites = (favorites) => {
    if (!Array.isArray(favorites) || favorites.length > MAX_FAVORITES) {
      throw new Error(`La colección debe tener como máximo ${MAX_FAVORITES} favoritos.`);
    }
    const normalized = favorites.map(normalizeFavorite);
    const keys = new Set();
    for (const favorite of normalized) {
      if (keys.has(favorite.key)) {
        throw new Error("La colección contiene favoritos duplicados.");
      }
      keys.add(favorite.key);
    }
    return normalized;
  };

  const normalizeHistory = (history) => {
    if (!Array.isArray(history) || history.length > MAX_HISTORY) {
      throw new Error(`El historial debe tener como máximo ${MAX_HISTORY} búsquedas.`);
    }
    const normalized = [];
    const seen = new Set();
    for (const item of history) {
      if (typeof item !== "string" || !item.trim() ||
          item.trim().length > MAX_QUERY_LENGTH) {
        throw new Error("El historial contiene una búsqueda no válida.");
      }
      const query = item.trim();
      const key = query.toLocaleLowerCase();
      if (!seen.has(key)) {
        normalized.push(query);
        seen.add(key);
      }
    }
    return normalized;
  };

  const validateBackup = (backup) => {
    if (!isObject(backup) || backup.format !== FORMAT) {
      throw new Error("El archivo no es una copia de Media Tracker.");
    }
    if (backup.version !== VERSION) {
      throw new Error(`Versión de copia no compatible: ${String(backup.version)}.`);
    }
    if (typeof backup.exported_at !== "string" ||
        !Number.isFinite(Date.parse(backup.exported_at))) {
      throw new Error("La copia no contiene una fecha de exportación válida.");
    }
    if (!Array.isArray(backup.favorites) || !Array.isArray(backup.search_history)) {
      throw new Error("La copia debe incluir favoritos e historial en formato de listas.");
    }
    return {
      format: FORMAT,
      version: VERSION,
      exported_at: new Date(backup.exported_at).toISOString(),
      favorites: normalizeFavorites(backup.favorites),
      search_history: normalizeHistory(backup.search_history),
    };
  };

  const createBackup = (favorites, searchHistory, exportedAt = new Date().toISOString()) =>
    validateBackup({
      format: FORMAT,
      version: VERSION,
      exported_at: exportedAt,
      favorites,
      search_history: searchHistory,
    });

  const mergeCollections = (currentFavorites, currentHistory, imported) => {
    const backup = validateBackup(imported);
    const favorites = normalizeFavorites(currentFavorites);
    const existingKeys = new Set(favorites.map((favorite) => favorite.key));
    for (const favorite of backup.favorites) {
      if (!existingKeys.has(favorite.key)) {
        favorites.push(favorite);
        existingKeys.add(favorite.key);
      }
    }
    if (favorites.length > MAX_FAVORITES) {
      throw new Error(`La colección combinada supera el límite de ${MAX_FAVORITES} favoritos.`);
    }

    const history = normalizeHistory(currentHistory);
    const seenQueries = new Set(history.map((query) => query.toLocaleLowerCase()));
    for (const query of backup.search_history) {
      const key = query.toLocaleLowerCase();
      if (!seenQueries.has(key) && history.length < MAX_HISTORY) {
        history.push(query);
        seenQueries.add(key);
      }
    }

    return { favorites, search_history: history };
  };

  const persistCollections = (storage, favorites, searchHistory) => {
    const updates = [
      ["mt_favorites", JSON.stringify(favorites)],
      ["mt_search_history", JSON.stringify(searchHistory)],
    ];
    const previous = updates.map(([key]) => storage.getItem(key));

    try {
      updates.forEach(([key, value]) => storage.setItem(key, value));
    } catch (_) {
      const restoreErrors = [];
      updates.forEach(([key], index) => {
        try {
          if (previous[index] === null) storage.removeItem(key);
          else storage.setItem(key, previous[index]);
        } catch (error) {
          restoreErrors.push(error);
        }
      });
      if (restoreErrors.length) {
        throw new Error(
          "Falló el guardado y no se pudieron restaurar todos los datos previos. Revisa el almacenamiento del navegador."
        );
      }
      throw new Error("No se pudo guardar la copia; los datos anteriores se conservaron.");
    }
  };

  return {
    FORMAT,
    VERSION,
    MAX_HISTORY,
    createBackup,
    mergeCollections,
    persistCollections,
    validateBackup,
  };
});
