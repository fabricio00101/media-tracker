const assert = require("node:assert/strict");
const backupTools = require("../static/js/collection_backup.js");

const favorite = {
  key: "tmdb_movie_example",
  info: {
    title: "Película",
    year: 2024,
    overview: "Una sinopsis",
    poster_url: "https://image.tmdb.org/t/p/w500/poster.jpg",
    id: 123,
  },
  added_at: "2024-01-02T03:04:05.000Z",
};
const backup = backupTools.createBackup([favorite], ["Búsqueda reciente"], "2025-01-01T00:00:00Z");

assert.equal(backup.format, "media-tracker-collection");
assert.equal(backup.version, 1);
assert.deepEqual(backupTools.validateBackup(backup), backup);

assert.throws(
  () => backupTools.validateBackup({ ...backup, version: 99 }),
  /no compatible/
);
assert.throws(
  () => backupTools.createBackup([{ ...favorite, info: { ...favorite.info, poster_url: "javascript:alert(1)" } }], []),
  /no pertenece a TMDB/
);
assert.throws(
  () => backupTools.createBackup([favorite], Array(9).fill("consulta")),
  /máximo 8/
);

const current = {
  ...favorite,
  info: { ...favorite.info, title: "Título local" },
};
const merged = backupTools.mergeCollections(
  [current],
  ["Consulta local"],
  { ...backup, favorites: [favorite, { ...favorite, key: "otra", info: { title: "Otra" } }],
    search_history: ["Consulta importada"] }
);
assert.equal(merged.favorites.length, 2);
assert.equal(merged.favorites[0].info.title, "Título local");
assert.deepEqual(merged.search_history, ["Consulta local", "Consulta importada"]);

const storage = new Map([
  ["mt_favorites", "favoritos anteriores"],
  ["mt_search_history", "historial anterior"],
]);
const failingStorage = {
  getItem: (key) => storage.has(key) ? storage.get(key) : null,
  setItem: (key, value) => {
    if (key === "mt_search_history" && value === '["nuevo"]') {
      throw new Error("cuota excedida");
    }
    storage.set(key, value);
  },
  removeItem: (key) => storage.delete(key),
};
assert.throws(
  () => backupTools.persistCollections(failingStorage, [favorite], ["nuevo"]),
  /los datos anteriores se conservaron/
);
assert.equal(storage.get("mt_favorites"), "favoritos anteriores");
assert.equal(storage.get("mt_search_history"), "historial anterior");

const emptyStorage = new Map();
const failingEmptyStorage = {
  getItem: (key) => emptyStorage.has(key) ? emptyStorage.get(key) : null,
  setItem: (key, value) => {
    if (key === "mt_search_history") throw new Error("cuota excedida");
    emptyStorage.set(key, value);
  },
  removeItem: (key) => emptyStorage.delete(key),
};
assert.throws(
  () => backupTools.persistCollections(failingEmptyStorage, [favorite], ["nuevo"]),
  /los datos anteriores se conservaron/
);
assert.equal(emptyStorage.has("mt_favorites"), false);
assert.equal(emptyStorage.has("mt_search_history"), false);
