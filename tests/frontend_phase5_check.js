const assert = require("node:assert/strict");
const filters = require("../static/js/subtitle_filters.js");

const subtitles = [
  {
    attributes: {
      language: "es",
      machine_translated: false,
      files: [{ file_name: "pelicula.srt", file_id: 1 }],
    },
  },
  {
    attributes: {
      language: "en",
      ai_translated: true,
      files: [{ file_name: "movie.ass", file_id: 2 }],
    },
  },
  {
    attributes: {
      language: "pt",
      foreign_parts_only: true,
      files: [{ file_name: "movie.vtt", file_id: 3 }],
    },
  },
  {
    attributes: {
      language: "de",
      files: [{ file_name: "movie.unknown", file_id: 4 }],
    },
  },
  { attributes: null },
];

assert.deepEqual(filters.filterSubtitles(subtitles, { format: "srt" }), [subtitles[0]]);
assert.deepEqual(
  filters.filterSubtitles(subtitles, { translation: "automatic" }),
  [subtitles[1]]
);
assert.deepEqual(
  filters.filterSubtitles(subtitles, { translation: "without-automatic" }),
  [subtitles[0], subtitles[2], subtitles[3]]
);
assert.deepEqual(
  filters.filterSubtitles(subtitles, { translation: "foreign-parts" }),
  [subtitles[2]]
);
assert.deepEqual(
  filters.filterSubtitles(subtitles, { format: "other" }),
  [subtitles[3]]
);
assert.equal(filters.getLanguageLabel("pt"), "Portugués");
