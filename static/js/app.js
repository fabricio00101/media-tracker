const filterBtns = document.querySelectorAll(".filter-btn");
      const qualityInput = document.getElementById("quality_tag");
      const visibleMinSize = document.getElementById("visible_min_size");
      const hiddenMinSize = document.getElementById("min_size_gb");

      // --- Escapado de HTML ---
      // Los títulos, sinopsis y trackers provienen de Prowlarr (datos externos),
      // por lo que NUNCA deben insertarse sin escapar en innerHTML.
      const escapeHtml = (value) =>
        String(value ?? "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");

      // Codifica un objeto para transportarlo en un atributo data-*
      const encodeData = (value) => encodeURIComponent(JSON.stringify(value));

      // --- Indicador de carga global (barra superior) ---
      // La plantilla ya incluye #globalProgressBar: se reutiliza para no duplicar
      // el elemento (fallback solo por si la plantilla cambia).
      const globalProgressBar =
        document.getElementById("globalProgressBar") ||
        (() => {
          const el = document.createElement("div");
          el.className =
            "fixed top-0 left-0 h-1 bg-primary z-[60] transition-all duration-300 opacity-0 w-0";
          document.body.appendChild(el);
          return el;
        })();

      // Token opcional inyectado por el servidor (solo si API_SECRET_TOKEN está
      // configurado). Nunca se hardcodea en el JS estático.
      const apiToken =
        document.querySelector('meta[name="api-token"]')?.content || "";

      // Id del timer de ocultamiento: si se muestra de nuevo el loader antes
      // de que termine la animación, hay que cancelarlo o la barra nueva
      // desaparecería igual (condición de carrera).
      let hideGlobalLoaderTimer = null;

      const showGlobalLoader = () => {
        if (hideGlobalLoaderTimer !== null) {
          clearTimeout(hideGlobalLoaderTimer);
          hideGlobalLoaderTimer = null;
        }
        globalProgressBar.classList.remove("opacity-0");
        globalProgressBar.style.width = "70%";
      };

      const hideGlobalLoader = () => {
        globalProgressBar.style.width = "100%";
        if (hideGlobalLoaderTimer !== null) clearTimeout(hideGlobalLoaderTimer);
        hideGlobalLoaderTimer = setTimeout(() => {
          globalProgressBar.classList.add("opacity-0");
          globalProgressBar.style.width = "0";
          hideGlobalLoaderTimer = null;
        }, 300);
      };

      // --- Control de búsquedas concurrentes (evita condiciones de carrera) ---
      let searchSequence = 0;
      let activeSearchController = null;
      let activeLoadMoreController = null;
      
      // ESTADO GLOBAL
      let globalCurrentResults = [];
      let globalRenderedCount = 0;
      const RESULTS_PER_PAGE = 16;

      // --- Historial de Búsquedas Recientes (LocalStorage) ---
      const MAX_SEARCH_HISTORY = 8;
      const loadSearchHistory = () => {
          try {
              const raw = localStorage.getItem('mt_search_history');
              const parsed = raw ? JSON.parse(raw) : [];
              if (!Array.isArray(parsed)) return [];
              const valid = parsed.filter((item) =>
                  typeof item === "string" && item.trim() && item.trim().length <= 500
              ).map((item) => item.trim());
              const unique = [...new Map(valid.map((item) => [item.toLocaleLowerCase(), item])).values()];
              if (unique.length !== parsed.length) {
                  console.warn("Se descartaron entradas inválidas o repetidas del historial.");
              }
              return unique.slice(0, MAX_SEARCH_HISTORY);
          } catch (err) {
              console.warn('Historial no legible, se reinicia:', err);
              return [];
          }
      };
      let searchHistory = loadSearchHistory();

      const saveSearchHistory = () => {
          try {
              localStorage.setItem('mt_search_history', JSON.stringify(searchHistory));
          } catch (err) {
              console.warn('No se pudo guardar el historial:', err);
          }
      };

      const addSearchHistory = (queryText) => {
          const q = queryText.trim();
          if (!q) return;
          searchHistory = [q, ...searchHistory.filter(item => item.toLowerCase() !== q.toLowerCase())].slice(0, MAX_SEARCH_HISTORY);
          saveSearchHistory();
          renderSearchHistory();
      };

      const renderSearchHistory = () => {
          const container = document.getElementById("searchHistoryContainer");
          const tagsDiv = document.getElementById("searchHistoryTags");
          if (!container || !tagsDiv) return;

          if (searchHistory.length === 0) {
              container.classList.add("hidden");
              tagsDiv.innerHTML = "";
              return;
          }

          container.classList.remove("hidden");
          tagsDiv.innerHTML = searchHistory.map(item => `
              <button
                  type="button"
                  class="history-tag-btn px-3 py-1 bg-surface-container-low border border-outline-variant text-on-surface-variant hover:text-primary hover:bg-surface-container hover:border-outline rounded-full text-xs font-medium transition-all flex items-center gap-1.5"
                  data-query="${escapeHtml(item)}"
              >
                  <span>${escapeHtml(item)}</span>
              </button>
          `).join("");
      };

      document.getElementById("clearHistoryBtn")?.addEventListener("click", () => {
          searchHistory = [];
          saveSearchHistory();
          renderSearchHistory();
      });

      document.getElementById("searchHistoryTags")?.addEventListener("click", (e) => {
          const btn = e.target.closest(".history-tag-btn");
          if (!btn) return;
          const q = btn.dataset.query;
          const input = document.getElementById("query");
          if (input && q) {
              input.value = q;
              document.getElementById("searchForm")?.dispatchEvent(new Event("submit"));
          }
      });

      // Render inicial del historial
      renderSearchHistory();

      // localStorage puede estar corrupto: nunca debe romper el arranque de la
      // página. Además del array, se valida la forma de cada favorito (null,
      // strings u objetos sin "info") para que renderFavorites no reviente.
      const esFavoritoValido = (f) =>
          Boolean(f) && typeof f === "object" &&
          typeof f.key === "string" && f.key &&
          f.info && typeof f.info === "object";

      const loadFavorites = () => {
          try {
              const raw = localStorage.getItem('mt_favorites');
              const parsed = raw ? JSON.parse(raw) : [];
              if (!Array.isArray(parsed)) return [];
              const validos = parsed.filter(esFavoritoValido);
              if (validos.length !== parsed.length) {
                  console.warn(`Se descartaron ${parsed.length - validos.length} favoritos corruptos.`);
              }
              return validos;
          } catch (err) {
              console.warn('Favoritos no legibles, se reinician:', err);
              return [];
          }
      };
      let favorites = loadFavorites();

      // Datos crudos de la última búsqueda (para exportar)
      let globalRawResults = [];
      let globalLastQuery = "";

      // Estado de paginación server-side
      let globalPage = 1;
      let globalHasMore = false;
      let globalTotalGroups = 0;
      let globalSearchParams = null;
      let globalLoadingMore = false;

      // --- Fase 2: vista compacta / detallada -------------------------------
      // No cambia filtros, orden ni paginación: solo el renderizado por grupo.
      const VIEW_MODE_KEY = "mt_view_mode";
      const VIEW_MODES_VALIDAS = ["compacta", "detallada"];
      let viewMode = (() => {
        try {
          const guardado = localStorage.getItem(VIEW_MODE_KEY);
          if (VIEW_MODES_VALIDAS.includes(guardado)) return guardado;
        } catch (err) { /* localStorage no disponible: usar valor por defecto */ }
        return "detallada";
      })();

      // --- Fase 4: selección múltiple hacia Deluge --------------------------
      // Selección de varios releases (solo torrents ACEPTABLES y ACCESIBLES:
      // visibles + magnet/URL válida). Se conserva durante re-render y durante
      // la confirmación, sin cambios destructivos. Clave = dedupeKey del
      // módulo release_compare (infohash > magnet > url); duplicados no se
      // seleccionan dos veces ni se cuentan. El backend revalida todo.
      const seleccionados = new Map(); // clave -> { magnet, titulo, grupo_key, obra, temporada, es_temporada_completa }
      let selectionSearchPending = false;

      // --- Fase 2: marcar / guardar filtros actuales ------------------------
      // Decisión: los filtros se guardan SOLO en la URL (history.replaceState
      // + copia al portapapeles). No hay almacenamiento adicional en servidor
      // ni localStorage para esto: un enlace marcado restaura la búsqueda.
      // (La vista compacta/detallada sí persiste aparte en localStorage.)

      // Funciones de Favoritos
      const saveFavorites = () => {
          try {
              localStorage.setItem('mt_favorites', JSON.stringify(favorites));
          } catch (err) {
              console.warn('No se pudieron guardar los favoritos:', err);
          }
      };
      
      // Recibe el objeto info directamente: nunca se interpola en HTML
      const toggleFavorite = (groupKey, groupInfo) => {
          const idx = favorites.findIndex(f => f.key === groupKey);
          
          if (idx > -1) {
              favorites.splice(idx, 1);
          } else {
              favorites.push({
                  key: groupKey,
                  info: groupInfo,
                  added_at: new Date().toISOString()
              });
          }
          saveFavorites();
          renderFavorites();
          
          // Actualizar botón en el dom principal si existe
          const btn = document.querySelector(`.fav-btn[data-key="${CSS.escape(groupKey)}"]`);
          if(btn) updateFavBtnVisual(btn, idx === -1);
      };
      
      const updateFavBtnVisual = (btn, isFav) => {
          if(isFav) {
              btn.innerHTML = '<span class="material-symbols-outlined">favorite</span>';
              btn.classList.add('text-primary');
              btn.classList.remove('text-on-surface-variant');
          } else {
              btn.innerHTML = '<span class="material-symbols-outlined">favorite_border</span>';
              btn.classList.remove('text-primary');
              btn.classList.add('text-on-surface-variant');
          }
      };

      const syncFavoriteButtons = () => {
          document.querySelectorAll(".fav-btn[data-key]").forEach((btn) => {
              const isFavorite = favorites.some((favorite) => favorite.key === btn.dataset.key);
              updateFavBtnVisual(btn, isFavorite);
          });
      };

      // Render defensivo: si un favorito quedó mal formado (o falta el nodo
      // del modal) se muestra la lista vacía en lugar de romper el modal.
      const renderFavorites = () => {
          try {
              renderFavoritesInterno();
          } catch (err) {
              console.warn('No se pudieron renderizar los favoritos:', err);
              const container = document.getElementById('favoritesList');
              if (container) container.innerHTML = '';
              document.getElementById('emptyFavoritesMessage')?.classList.remove('hidden');
          }
      };

      const renderFavoritesInterno = () => {
          const container = document.getElementById('favoritesList');
          const emptyMsg = document.getElementById('emptyFavoritesMessage');
          if (!container || !emptyMsg) return;
          container.innerHTML = '';

          const lista = favorites.filter(esFavoritoValido);

          if (lista.length === 0) {
              emptyMsg.classList.remove('hidden');
              return;
          }
          emptyMsg.classList.add('hidden');

          lista.sort((a,b) => new Date(b.added_at) - new Date(a.added_at)).forEach(fav => {
              const info = fav.info;
              const posterImg = info.poster_url
                ? `<img src="${escapeHtml(info.poster_url)}" alt="${escapeHtml(info.title)}" class="w-24 h-36 object-cover rounded-md shadow-poster flex-shrink-0 border border-outline-variant">`
                : `<div class="w-24 h-36 bg-tech-surface rounded-md flex-shrink-0 flex items-center justify-center border border-tech-border"><span class="material-symbols-outlined text-tech-secondary text-3xl" aria-hidden="true">movie</span></div>`;
                
              const card = document.createElement('div');
              card.className = "bg-surface-container-low rounded-lg p-4 border border-outline-variant flex gap-4 items-start hover:border-primary transition-colors shadow-poster";
              card.innerHTML = `
                  ${posterImg}
                  <div class="flex flex-col flex-grow h-full">
                      <div class="flex justify-between items-start mb-2">
                           <h3 class="font-headline text-headline-md text-on-surface leading-tight mb-1">${escapeHtml(info.title)} <span class="font-sans text-on-surface-variant text-sm">(${escapeHtml(info.year || "?")})</span></h3>
                           <button type="button" data-fav-remove="${escapeHtml(fav.key)}" data-fav-info="${escapeHtml(encodeData(info))}" class="text-error hover:text-on-error-container p-2 ml-2 bg-error/10 rounded-full transition-colors" title="Eliminar de favoritos">
                               <span class="material-symbols-outlined text-[18px]">delete</span>
                           </button>
                      </div>
                      <p class="text-body-sm text-on-surface-variant line-clamp-3 mb-3">${escapeHtml(info.overview || "Sin sinopsis disponible.")}</p>
                      
                      <button type="button" data-fav-search="${escapeHtml(info.title)}" class="mt-auto bg-primary text-on-primary hover:bg-primary-container px-4 py-2 rounded-lg text-sm font-medium transition-all w-full flex items-center justify-center gap-2 shadow-control">
                          <span class="material-symbols-outlined text-[16px]">search</span> Buscar Torrents
                      </button>
                  </div>
              `;
              container.appendChild(card);
          });
      };

      // --- Accesibilidad de modales ---------------------------------------
      // Atrapa el foco dentro del modal, cierra con Escape y devuelve el foco
      // al elemento que lo abrió.
      const modalFocus = new WeakMap();

      const trapModalFocus = (modal, onClose) => {
          const previo = document.activeElement;
          const focusables = () =>
              [...modal.querySelectorAll(
                  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
              )].filter((el) => el.offsetParent !== null);

          const onKeydown = (event) => {
              if (event.key === "Escape") {
                  event.preventDefault();
                  onClose();
                  return;
              }
              if (event.key !== "Tab") return;
              const items = focusables();
              if (items.length === 0) return;
              const primero = items[0];
              const ultimo = items[items.length - 1];
              if (event.shiftKey && document.activeElement === primero) {
                  event.preventDefault();
                  ultimo.focus();
              } else if (!event.shiftKey && document.activeElement === ultimo) {
                  event.preventDefault();
                  primero.focus();
              }
          };

          document.addEventListener("keydown", onKeydown);
          modalFocus.set(modal, () => {
              document.removeEventListener("keydown", onKeydown);
              if (previo && typeof previo.focus === "function") previo.focus();
          });
          const items = focusables();
          if (items.length) items[0].focus();
      };

      const releaseModalFocus = (modal) => {
          const release = modalFocus.get(modal);
          if (release) {
              release();
              modalFocus.delete(modal);
          }
      };

      // Control del Modal de Favoritos
      const favModal = document.getElementById('favoritesModal');
      const favModalInner = document.getElementById('favoritesModalInner');
      
      document.getElementById('openFavoritesBtn').addEventListener('click', () => {
          renderFavorites();
          favModal.classList.remove('hidden');
          // Pequeño delay para animacion
          setTimeout(() => {
              favModal.classList.remove('opacity-0');
              favModalInner.classList.remove('scale-95');
          }, 10);
          trapModalFocus(favModal, () => document.getElementById('closeFavoritesBtn').click());
      });
      
      document.getElementById('closeFavoritesBtn').addEventListener('click', () => {
          releaseModalFocus(favModal);
          favModal.classList.add('opacity-0');
          favModalInner.classList.add('scale-95');
          setTimeout(() => favModal.classList.add('hidden'), 300);
      });
      
      // Cerrar modal clickeando afuera
      favModal.addEventListener('click', (e) => {
          if(e.target === favModal) document.getElementById('closeFavoritesBtn').click();
      });

      const backupStatus = document.getElementById("collectionBackupStatus");
      const backupPreview = document.getElementById("collectionImportPreview");
      const backupFileInput = document.getElementById("collectionImportFile");
      const MAX_BACKUP_FILE_BYTES = 32 * 1024 * 1024;
      let pendingCollectionBackup = null;

      const setBackupStatus = (message, isError = false) => {
          backupStatus.textContent = message;
          backupStatus.classList.toggle("text-error", isError);
          backupStatus.classList.toggle("text-on-surface-variant", !isError);
      };

      const setImportPreviewEnabled = (enabled) => {
          document.getElementById("mergeCollectionBtn").disabled = !enabled;
          document.getElementById("replaceCollectionBtn").disabled = !enabled;
      };

      const closeImportPreview = () => {
          pendingCollectionBackup = null;
          backupPreview.classList.add("hidden");
          setImportPreviewEnabled(false);
      };

      const persistImportedCollection = (next) => {
          window.MTCollectionBackup.persistCollections(
              localStorage,
              next.favorites,
              next.search_history
          );
      };

      document.getElementById("exportCollectionBtn").addEventListener("click", () => {
          try {
              const backup = window.MTCollectionBackup.createBackup(favorites, searchHistory);
              const date = new Date().toISOString().slice(0, 10);
              downloadBlob(
                  JSON.stringify(backup, null, 2),
                  `media-tracker_coleccion_${date}.json`,
                  "application/json;charset=utf-8"
              );
              setBackupStatus("Copia JSON descargada. Incluye favoritos e historial locales.");
          } catch (error) {
              setBackupStatus(error.message || "No se pudo crear la copia JSON.", true);
          }
      });

      document.getElementById("importCollectionBtn").addEventListener("click", () => {
          backupFileInput.click();
      });

      backupFileInput.addEventListener("change", async () => {
          const file = backupFileInput.files && backupFileInput.files[0];
          closeImportPreview();
          if (!file) return;
          if (file.size > MAX_BACKUP_FILE_BYTES) {
              setBackupStatus("El archivo supera el límite de 32 MB.", true);
              backupFileInput.value = "";
              return;
          }

          try {
              const parsed = JSON.parse(await file.text());
              pendingCollectionBackup = window.MTCollectionBackup.validateBackup(parsed);
              document.getElementById("collectionImportSummary").textContent =
                  `Copia válida (versión ${pendingCollectionBackup.version}): ` +
                  `${pendingCollectionBackup.favorites.length} favoritos y ` +
                  `${pendingCollectionBackup.search_history.length} búsquedas.`;
              backupPreview.classList.remove("hidden");
              setImportPreviewEnabled(true);
              setBackupStatus("Revisa el resumen y elige combinar o reemplazar.");
          } catch (error) {
              setBackupStatus(error.message || "No se pudo leer la copia JSON.", true);
          } finally {
              backupFileInput.value = "";
          }
      });

      const applyCollectionImport = (mode) => {
          if (!pendingCollectionBackup) {
              setBackupStatus("Selecciona y valida una copia antes de importarla.", true);
              return;
          }
          if (mode === "replace" &&
              !window.confirm("Esto reemplazará los favoritos y el historial actuales. ¿Continuar?")) {
              setBackupStatus("Reemplazo cancelado; tus datos actuales no cambiaron.");
              return;
          }

          try {
              const next = mode === "merge"
                  ? window.MTCollectionBackup.mergeCollections(
                      favorites,
                      searchHistory,
                      pendingCollectionBackup
                  )
                  : {
                      favorites: pendingCollectionBackup.favorites,
                      search_history: pendingCollectionBackup.search_history,
                  };
              persistImportedCollection(next);
              favorites = next.favorites;
              searchHistory = next.search_history;
              renderFavorites();
              renderSearchHistory();
              syncFavoriteButtons();
              closeImportPreview();
              setBackupStatus(
                  mode === "merge"
                      ? "Copia combinada; se conservaron los datos actuales y el historial respeta el límite de 8."
                      : "Copia importada; favoritos e historial fueron reemplazados."
              );
          } catch (error) {
              setBackupStatus(error.message || "No se pudo importar la copia.", true);
          }
      };

      document.getElementById("mergeCollectionBtn").addEventListener("click", () => {
          applyCollectionImport("merge");
      });
      document.getElementById("replaceCollectionBtn").addEventListener("click", () => {
          applyCollectionImport("replace");
      });
      document.getElementById("cancelCollectionImportBtn").addEventListener("click", () => {
          closeImportPreview();
          setBackupStatus("Importación cancelada; tus datos actuales no cambiaron.");
      });

      // Control del Modal de Subtítulos
      const subModal = document.getElementById('subtitlesModal');
      const subModalInner = document.getElementById('subtitlesModalInner');

      // Abre el modal y busca subtítulos. En series se busca por
      // parent_tmdb_id + temporada/episodio (nunca por tmdb_id: OpenSubtitles
      // devolvería resultados de cualquier otra cosa).
      window.openSubtitlesModal = (tmdbId, title, mediaType = "movie", episodes = []) => {
          const esSerie = mediaType === "tv";
          const lista = Array.isArray(episodes) ? episodes : [];
          const picker = document.getElementById('subtitlesEpisodePicker');
          const select = document.getElementById('subtitlesEpisodeSelect');
          const titulo = document.getElementById('subtitlesModalTitle');
          const languageFilter = document.getElementById('subtitleLanguageFilter');
          const formatFilter = document.getElementById('subtitleFormatFilter');
          const translationFilter = document.getElementById('subtitleTranslationFilter');
          const resultsSummary = document.getElementById('subtitleResultsSummary');
          const subtitleTools = window.MTSubtitleFilters;

          let seleccion = esSerie && lista.length ? lista[0] : null;
          let activeController = null;
          let rawSubtitleResults = [];

          const etiquetaEpisodio = (ep) => `Temporada ${ep.season} · Episodio ${ep.episode}`;

          const actualizarTitulo = () => {
              const sufijo = seleccion ? ` <span class="text-primary text-lg font-medium">(${escapeHtml(etiquetaEpisodio(seleccion))})</span>` : "";
              titulo.innerHTML = `<span class="material-symbols-outlined text-[20px] text-primary mr-1">closed_caption</span> Subtítulos para "${escapeHtml(title)}"${sufijo}`;
          };

          // Selector de episodio: solo aparece si el grupo trae varios.
          select.innerHTML = lista
              .map((ep, i) => `<option value="${i}">${escapeHtml(etiquetaEpisodio(ep))}</option>`)
              .join("");
          select.value = "0";
          picker.classList.toggle('hidden', !(esSerie && lista.length > 1));
          languageFilter.value = "es";
          formatFilter.value = "all";
          translationFilter.value = "all";
          resultsSummary.textContent = "";

          actualizarTitulo();
          document.getElementById('subtitlesList').innerHTML = '';
          document.getElementById('emptySubtitlesMessage').classList.add('hidden');
          document.getElementById('errorSubtitlesMessage').classList.add('hidden');
          document.getElementById('subtitlesLoading').classList.remove('hidden');

          subModal.classList.remove('hidden');
          setTimeout(() => {
              subModal.classList.remove('opacity-0');
              subModalInner.classList.remove('scale-95');
          }, 10);
          trapModalFocus(subModal, () => document.getElementById('closeSubtitlesBtn').click());

          const renderFilteredResults = () => {
              const results = subtitleTools.filterSubtitles(rawSubtitleResults, {
                  format: formatFilter.value,
                  translation: translationFilter.value,
              });
              const emptyMessage = document.getElementById('emptySubtitlesMessage');
              const emptyText = emptyMessage.querySelector("p");
              const listElement = document.getElementById('subtitlesList');
              listElement.innerHTML = "";

              if (!rawSubtitleResults.length) {
                  resultsSummary.textContent = "";
                  emptyText.textContent = "No se encontraron subtítulos para el idioma seleccionado.";
                  emptyMessage.classList.remove('hidden');
                  return;
              }
              if (!results.length) {
                  resultsSummary.textContent = `0 de ${rawSubtitleResults.length} subtítulos coinciden.`;
                  emptyText.textContent = "No hay resultados con estos filtros. Probá otro formato o tipo de traducción.";
                  emptyMessage.classList.remove('hidden');
                  return;
              }

              emptyMessage.classList.add('hidden');
              resultsSummary.textContent =
                  `Mostrando ${results.length} de ${rawSubtitleResults.length} subtítulos.`;
              listElement.innerHTML = results.map((sub) => {
                  const attrs = sub.attributes;
                  const language = subtitleTools.getLanguageLabel(attrs.language);
                  const file = Array.isArray(attrs.files)
                      ? attrs.files.find((item) =>
                          item && item.file_id !== undefined && typeof item.file_name === "string"
                      ) || attrs.files.find((item) => item && item.file_id !== undefined)
                      : null;
                  const fileName =
                      (file && typeof file.file_name === "string" && file.file_name) ||
                      subtitleTools.getFileName(sub) ||
                      "Subtítulo";
                  const format = subtitleTools.getFormat(fileName);
                  const fileId = file ? String(file.file_id) : "";
                  const canDownload = /^[1-9]\d*$/.test(fileId);
                  const rating = attrs.ratings ?? 0;
                  const labels = subtitleTools.getTranslationLabels(attrs);
                  const detailLabels = [
                      format ? `Formato ${format.toUpperCase()}` : "Formato no indicado",
                      ...labels,
                  ];
                  const detailsHtml = detailLabels.map((label) =>
                      `<span class="rounded bg-surface-container px-2 py-0.5 text-[10px] text-on-surface-variant">${escapeHtml(label)}</span>`
                  ).join("");
                  const downloadControl = canDownload
                      ? `<button type="button" data-sub-file="${escapeHtml(fileId)}" class="bg-primary text-on-primary hover:bg-primary-container px-4 py-2 rounded-lg text-sm font-medium transition-all flex items-center gap-2 flex-shrink-0 shadow-control">
                                  <span class="material-symbols-outlined text-[16px]">download</span> Descargar
                              </button>`
                      : `<span class="text-xs text-on-surface-variant">Descarga no disponible</span>`;

                  return `
                      <div class="bg-tech-surface border border-tech-border rounded-lg p-4 flex flex-col md:flex-row items-start md:items-center justify-between gap-3 hover:bg-tech-dark/50 transition-colors">
                          <div class="flex-grow overflow-hidden">
                              <div class="flex flex-wrap items-center gap-2 mb-2">
                                  <span class="px-2 py-0.5 bg-tech-border text-tech-text rounded text-[10px] font-medium border border-tech-border/50">${escapeHtml(language)}</span>
                                  <span class="text-[10px] text-tertiary-fixed-dim"><span class="material-symbols-outlined text-[10px]">star</span> ${escapeHtml(rating)}</span>
                              </div>
                              <p class="text-body-sm text-tech-text break-all" title="${escapeHtml(fileName)}">${escapeHtml(fileName)}</p>
                              <div class="mt-2 flex flex-wrap gap-1">${detailsHtml}</div>
                          </div>
                          ${downloadControl}
                      </div>
                  `;
              }).join("");
          };

          const buscar = async () => {
              if (activeController) activeController.abort();
              const controller = new AbortController();
              activeController = controller;
              rawSubtitleResults = [];

              document.getElementById('subtitlesList').innerHTML = '';
              document.getElementById('emptySubtitlesMessage').classList.add('hidden');
              document.getElementById('errorSubtitlesMessage').classList.add('hidden');
              document.getElementById('subtitlesLoading').classList.remove('hidden');
              resultsSummary.textContent = "Buscando subtítulos...";
              actualizarTitulo();

              let timedOut = false;
              const timeoutId = setTimeout(() => {
                  timedOut = true;
                  controller.abort();
              }, 15000);

              const params = new URLSearchParams({
                  tmdb_id: String(tmdbId),
                  media_type: esSerie ? "tv" : "movie",
                  language: languageFilter.value,
              });
              if (seleccion) {
                  params.set("season", String(seleccion.season));
                  params.set("episode", String(seleccion.episode));
              }

              try {
                  const res = await fetch(`/api/subtitles/search?${params.toString()}`, { signal: controller.signal });
                  clearTimeout(timeoutId);
                  const data = await res.json();
                  if (!res.ok) throw new Error(data.error || "Error buscando subtítulos");

                  document.getElementById('subtitlesLoading').classList.add('hidden');
                  rawSubtitleResults = Array.isArray(data.data) ? data.data : [];
                  renderFilteredResults();

              } catch (err) {
                  clearTimeout(timeoutId);
                  // Una búsqueda reemplazada por otra más reciente no es un error.
                  if (!timedOut && controller !== activeController) return;
                  document.getElementById('subtitlesLoading').classList.add('hidden');
                  resultsSummary.textContent = "";
                  const errorMsg = timedOut ? "La búsqueda de subtítulos tardó demasiado (Timeout de 15s)." : err.message;
                  document.getElementById('errorSubtitlesText').textContent = errorMsg;
                  // Búsqueda manual por nombre: usar el TMDB ID acá mandaba a
                  // páginas sin relación (OpenSubtitles espera un IMDb ID).
                  const nombre = encodeURIComponent(title).replace(/%20/g, "+");
                  document.getElementById('fallbackSubtitlesLink').href = `https://www.opensubtitles.org/en/search/moviename-${nombre}`;
                  document.getElementById('errorSubtitlesMessage').classList.remove('hidden');
              }
          };

          select.onchange = () => {
              seleccion = lista[Number(select.value)] || null;
              buscar();
          };
          languageFilter.onchange = buscar;
          formatFilter.onchange = renderFilteredResults;
          translationFilter.onchange = renderFilteredResults;

          buscar();
      };
      
      window.downloadSubtitle = async (fileId, btnEl) => {
          const originalText = btnEl.innerHTML;
          btnEl.innerHTML = '<span class="material-symbols-outlined text-[16px] mr-1 animate-pulse">refresh</span> Obteniendo...';
          btnEl.disabled = true;
          
          const controller = new AbortController();
          const timeoutId = setTimeout(() => controller.abort(), 15000);

          try {
              const res = await fetch(`/api/subtitles/download?file_id=${fileId}`, { signal: controller.signal });
              clearTimeout(timeoutId);
              const data = await res.json();
              if(!res.ok) throw new Error(data.error || "Error obteniendo link");
              
              // Abrir en nueva pestaña o iniciar descarga (sin acceso al opener)
              window.open(data.link, '_blank', 'noopener,noreferrer');
              setTimeout(() => {
                  btnEl.innerHTML = '<span class="material-symbols-outlined text-[16px] mr-1">check_circle</span> Listo';
                  btnEl.classList.remove("bg-primary", "hover:bg-primary-container");
                  btnEl.classList.add("bg-tertiary-fixed/30", "text-on-tertiary-fixed");
              }, 1000);
          } catch(err) {
              clearTimeout(timeoutId);
              const errorMsg = err.name === 'AbortError' ? "La descarga tardó demasiado (Timeout de 15s)." : err.message;
              alert(errorMsg);
              btnEl.innerHTML = originalText;
              btnEl.disabled = false;
          }
      };
      
      document.getElementById('closeSubtitlesBtn').addEventListener('click', () => {
          releaseModalFocus(subModal);
          subModal.classList.add('opacity-0');
          subModalInner.classList.add('scale-95');
          setTimeout(() => subModal.classList.add('hidden'), 300);
      });
      
      // Cerrar modal clickeando afuera
      subModal.addEventListener('click', (e) => {
          if(e.target === subModal) document.getElementById('closeSubtitlesBtn').click();
      });

      // Sincroniza el input oculto y, con el mismo debounce que el resto de los
      // filtros, repite la búsqueda cuando cambia el tamaño mínimo.
      visibleMinSize.addEventListener("input", (e) => {
        hiddenMinSize.value = e.target.value;
        refrescarBusquedaFiltrada();
      });

      // Panel de filtros avanzados: visible/oculto con una clase (sin onclick
      // inline) y estado accesible en aria-expanded.
      const advancedSettings = document.getElementById("advancedSettings");
      const toggleAdvancedSettings = document.getElementById("toggleAdvancedSettings");
      if (advancedSettings && toggleAdvancedSettings) {
        toggleAdvancedSettings.addEventListener("click", () => {
          const oculto = advancedSettings.classList.toggle("hidden");
          toggleAdvancedSettings.setAttribute("aria-expanded", String(!oculto));
        });
      }

      // --- Filtros: al cambiar uno se repite la búsqueda ---
      // Los filtros se leían solo al enviar el formulario, así que un cambio
      // sobre resultados ya renderizados no tenía efecto visible. Con debounce
      // se evita gastar la cuota de rate limit (60 req/min) si el usuario
      // marca varios filtros seguidos.
      let filterRefreshTimer = null;
      // Búsqueda en vuelo (mientras dura, globalSearchParams es null) y refresh
      // pedido durante esa vuelo: se acumula en un único flag y se dispara al
      // terminar la búsqueda, como máximo una vez.
      let busquedaEnCurso = false;
      let filtroPendiente = false;

      // Lanza el refresh pendiente una sola vez: limpia el flag antes de
      // disparar para no encadenar submits en bucle infinito.
      const dispararRefreshPendiente = () => {
        if (!filtroPendiente) return;
        filtroPendiente = false;
        document.getElementById("searchForm")?.requestSubmit();
      };

      const refrescarBusquedaFiltrada = () => {
        // Sin búsqueda previa no hay nada que refrescar (no lanzar búsquedas solas)
        if (!globalSearchParams) {
          // Hay una búsqueda en curso: el cambio se aplica cuando termine
          if (busquedaEnCurso) filtroPendiente = true;
          return;
        }
        clearTimeout(filterRefreshTimer);
        filterRefreshTimer = setTimeout(() => {
          filterRefreshTimer = null;
          document.getElementById("searchForm")?.requestSubmit();
        }, 600);
      };

      filterBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
          filterBtns.forEach((b) => {
            b.classList.remove("active");
            b.setAttribute("aria-pressed", "false");
          });
          btn.classList.add("active");
          btn.setAttribute("aria-pressed", "true");
          qualityInput.value = btn.getAttribute("data-value");
          refrescarBusquedaFiltrada();
        });
      });

      // Checkboxes y selects de filtros: re-búsqueda (con debounce) al cambiar
      [
        "langLatino",
        "langCastellano",
        "langSub",
        "langOtro",
        "filterHDR",
        "filterHEVC",
        "filterSDR",
        "filterMinBpp",
      ].forEach((id) => {
        document.getElementById(id)?.addEventListener("change", refrescarBusquedaFiltrada);
      });

      // Categoría (radios): cambiar de categoría también repite la búsqueda
      // con el mismo debounce que el resto de los filtros.
      document
        .querySelectorAll('input[name="category"]')
        .forEach((radio) =>
          radio.addEventListener("change", refrescarBusquedaFiltrada),
        );

      // --- Procesamiento de grupos (reutilizado por la paginación server-side) ---
      // El renderizado de releases (Fase 2, vista compacta/detallada y
      // comparación por grupo con escapado seguro) vive en
      // static/js/release_compare.js (window.MTReleaseCompare).

      // Episodios individuales presentes en un grupo (para buscar subtítulos).
      // Los packs de temporada completa no traen episodio y se omiten.
      // Ojo: Number(null) === 0, así que null/"" se tratan explícitamente como
      // "sin episodio" para no inventar S01E00.
      const toEpisodeNumber = (value) => {
        if (value === null || value === undefined || value === "") return null;
        const num = Number(value);
        return Number.isInteger(num) ? num : null;
      };

      const buildEpisodeList = (torrents) => {
        const vistos = new Map();
        (torrents || []).forEach((t) => {
          const season = toEpisodeNumber(t.season);
          const episode = toEpisodeNumber(t.episode);
          if (season !== null && episode !== null) {
            vistos.set(`${season}-${episode}`, { season, episode });
          }
        });
        return [...vistos.values()].sort(
          (a, b) => a.season - b.season || a.episode - b.episode,
        );
      };

      // Botón "Buscar Subtítulos". Se desactiva si falta el TMDB ID (sin
      // TMDB_API_KEY no hay a qué apuntar) o si la serie solo tiene packs de
      // temporada completa (no existe "el" subtítulo de una temporada).
      const buildSubtitlesButton = (info, episodes) => {
        const deshabilitado =
          "bg-outline-variant/20 border border-outline text-on-surface-variant px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-2 cursor-not-allowed";

        if (!info.id) {
          return `<button type="button" disabled title="Falta TMDB_API_KEY en el servidor; no hay TMDB ID para buscar" class="${deshabilitado}">
                      <span class="material-symbols-outlined text-[16px] mr-1">closed_caption</span> Subtítulos no disponibles
                  </button>`;
        }

        const mediaType = info.media_type === "tv" ? "tv" : "movie";
        if (mediaType === "tv" && episodes.length === 0) {
          return `<button type="button" disabled title="Este grupo solo tiene packs de temporada completa; elegí un episodio individual" class="${deshabilitado}">
                      <span class="material-symbols-outlined text-[16px] mr-1">closed_caption</span> Subtítulos por episodio
                  </button>`;
        }

        return `<button type="button" data-sub-id="${escapeHtml(info.id)}" data-sub-title="${escapeHtml(info.title)}" data-sub-media="${mediaType}" data-sub-episodes="${escapeHtml(encodeData(episodes))}" class="bg-secondary-container/20 border border-outline text-on-surface hover:bg-secondary-container hover:border-outline px-4 py-2 rounded-lg text-sm font-medium transition-all flex items-center gap-2">
                    <span class="material-symbols-outlined text-[16px] mr-1">closed_caption</span> Buscar Subtítulos
                </button>`;
      };

      const buildValidGroups = (rawResults) => {
        const isLatino = document.getElementById("langLatino").checked;
        const isCastellano = document.getElementById("langCastellano").checked;
        const isSub = document.getElementById("langSub").checked;
        const isOtro = document.getElementById("langOtro").checked;
        const noLanguageFilterApplied = !isLatino && !isCastellano && !isSub && !isOtro;

        const validGroups = [];

        (rawResults || []).forEach((group) => {
          const info = group.group_info;

          // Fase 2: no se prerenderiza HTML aquí. Se conserva el torrent crudo
          // (nada se pierde al cambiar de vista o de orden) y el renderizado
          // seguro (escapado) ocurre en static/js/release_compare.js.
          const visibleTorrents = [];
          group.torrents.forEach((t) => {
            const support = t.spanish_support;
            let show = false;

            if (noLanguageFilterApplied) {
              show = true;
            } else {
              if (support === "Latino" && isLatino) show = true;
              else if (support === "Castellano" && isCastellano) show = true;
              else if (support === "Subtitulado" && isSub) show = true;
              else if (!support && isOtro) show = true;
            }

            if (!show) return;
            visibleTorrents.push(t);
          });

          if (visibleTorrents.length > 0) {
            validGroups.push({
              info: info,
              torrents: visibleTorrents,
              visibleCount: visibleTorrents.length,
              groupKey: `fav_${info.title.replace(/\s+/g, "_")}_${info.year}`,
              episodes: buildEpisodeList(group.torrents),
            });
          }
        });

        return validGroups;
      };

      // Estado vacío de resultados: NO es un error de red ni del servidor, así
      // que nunca se muestra en errorBox (evita mezclar "sin resultados" con
      // fallos reales).
      const mostrarResultadosVacios = (mensaje) => {
          const resultsSection = document.getElementById("resultsSection");
          const resultsCount = document.getElementById("resultsCount");
          const resultsList = document.getElementById("resultsList");
          if (!resultsSection || !resultsCount || !resultsList) return;
          resultsCount.textContent = "SIN RESULTADOS";
          resultsList.innerHTML = `<div class="bg-surface-container-low border border-outline-variant rounded-lg p-6 text-center text-on-surface-variant text-body-md">${escapeHtml(mensaje)}</div>`;
          resultsSection.classList.remove("hidden");
          document.getElementById('loadMoreContainer')?.classList.add('hidden');
      };

      // =====================================================================
      // Fase 2: marcar / guardar filtros actuales + restaurar desde la URL.
      //
      // Decisión de almacenamiento: SOLO se usa la URL (sin almacenamiento
      // adicional en servidor y sin base de datos). "Guardar filtros actuales"
      // escribe los parámetros de la búsqueda actual en la query string con
      // history.replaceState (marca la URL actual) y copia el enlace completo
      // al portapapeles; al abrir ese enlace, los filtros se restauran y se
      // re-ejecuta la búsqueda si hay `query`. No se guarda nada sensible:
      // solo los mismos parámetros públicos que ya recibe /api/search.
      // =====================================================================

      // Mismos parámetros que envía el submit (sin `page`): nada nuevo al backend.
      function leerFiltrosActuales() {
          const query = document.getElementById("query")?.value || "";
          const minSize = hiddenMinSize.value;
          const qualityTag = qualityInput.value;
          const category =
              document.querySelector('input[name="category"]:checked')?.value || "all";
          const requireHdr = document.getElementById("filterHDR")?.checked || false;
          const requireHevc = document.getElementById("filterHEVC")?.checked || false;
          const sdrOnly = document.getElementById("filterSDR")?.checked || false;
          const minBpp = document.getElementById("filterMinBpp")?.value || "0";
          const sortMode =
              document.getElementById("sortSelector")?.value || "seeders_desc";

          const selectedLangs = [];
          if (document.getElementById("langLatino")?.checked) selectedLangs.push("latino");
          if (document.getElementById("langCastellano")?.checked) selectedLangs.push("castellano");
          if (document.getElementById("langSub")?.checked) selectedLangs.push("sub");
          if (document.getElementById("langOtro")?.checked) selectedLangs.push("otros");
          const langFilterVal = selectedLangs.length > 0 ? selectedLangs.join(",") : "all";

          return new URLSearchParams({
              query: query,
              min_size_gb: minSize,
              quality_tag: qualityTag,
              category: category,
              hdr: String(requireHdr),
              hevc: String(requireHevc),
              sdr_only: String(sdrOnly),
              min_bpp: minBpp,
              sort: sortMode,
              lang_filter: langFilterVal,
          });
      }

      // Refleja los filtros actuales (+ vista) en la URL sin recargar ni enviar nada.
      function sincronizarUrlFiltros() {
          try {
              const params = leerFiltrosActuales();
              params.set('view', viewMode);
              const qs = params.toString();
              const url = window.location.pathname + (qs ? `?${qs}` : "");
              window.history.replaceState(null, "", url);
          } catch (err) {
              console.warn('No se pudo sincronizar la URL de filtros:', err);
          }
      }

      // Marca los botones de calidad según el quality_tag restaurado.
      function aplicarBotonFiltroCalidad(valor) {
          filterBtns.forEach((btn) => {
              const activo = (btn.getAttribute("data-value") || "") === (valor || "");
              btn.classList.toggle("active", activo);
              btn.setAttribute("aria-pressed", String(activo));
          });
      }

      function setChecked(id, checked) {
          const el = document.getElementById(id);
          if (el) el.checked = Boolean(checked);
      }

      // Aplica filtros (todos opcionales: solo se toca lo que venga en la URL).
      function aplicarFiltros(params) {
          const queryEl = document.getElementById("query");
          if (params.has('query') && queryEl) queryEl.value = params.get('query') || "";

          const category = params.get('category');
          if (category) {
              document.querySelectorAll('input[name="category"]').forEach((radio) => {
                  radio.checked = radio.value === category;
              });
          }

          const minSize = params.get('min_size_gb');
          if (minSize !== null && minSize !== "") {
              hiddenMinSize.value = minSize;
              const visible = document.getElementById("visible_min_size");
              if (visible) visible.value = minSize;
          }

          const qualityTag = params.get('quality_tag');
          if (qualityTag !== null) {
              qualityInput.value = qualityTag;
              aplicarBotonFiltroCalidad(qualityTag);
          }

          // Booleanos: solo se tocan si vienen explícitos en la URL.
          if (params.has('hdr')) setChecked("filterHDR", params.get('hdr') === 'true');
          if (params.has('hevc')) setChecked("filterHEVC", params.get('hevc') === 'true');
          if (params.has('sdr_only')) setChecked("filterSDR", params.get('sdr_only') === 'true');

          const minBpp = params.get('min_bpp');
          if (minBpp !== null) {
              const bppSel = document.getElementById("filterMinBpp");
              if (bppSel && Array.from(bppSel.options).some((o) => o.value === minBpp)) {
                  bppSel.value = minBpp;
              }
          }

          if (params.has('lang_filter')) {
              const langs = (params.get('lang_filter') || 'all').split(',').map((s) => s.trim().toLowerCase());
              const all = langs.includes('all');
              setChecked("langLatino", !all && langs.includes('latino'));
              setChecked("langCastellano", !all && langs.includes('castellano'));
              setChecked("langSub", !all && langs.includes('sub'));
              setChecked("langOtro", !all && langs.includes('otros'));
          }

          const sort = params.get('sort');
          if (sort) {
              const sortSel = document.getElementById("sortSelector");
              if (sortSel && Array.from(sortSel.options).some((o) => o.value === sort)) {
                  sortSel.value = sort;
              }
          }
      }

      // Acción del botón "Guardar filtros actuales".
      function guardarFiltrosActuales() {
          sincronizarUrlFiltros();
          const status = document.getElementById('savedFiltersStatus');
          const url = window.location.href;
          copiarAlPortapapeles(url).then((ok) => {
              if (status) {
                  status.textContent = ok
                      ? "Filtros guardados en la URL y enlace copiado. Podés marcar esta página como favorito."
                      : "Filtros guardados en la URL. Copiá el enlace desde la barra de direcciones.";
              }
          }).catch(() => {
              if (status) status.textContent = "Filtros guardados en la URL. Copiá el enlace desde la barra de direcciones.";
          });
      }

      // Al cargar: restaura filtros + vista desde la URL (marcador guardado).
      function restaurarFiltrosDesdeUrl() {
          let params;
          try {
              params = new URLSearchParams(window.location.search);
          } catch (err) {
              aplicarVistaUI();
              return;
          }
          if (Array.from(params.keys()).length === 0) {
              aplicarVistaUI();
              return;
          }

          aplicarFiltros(params);

          const view = params.get('view');
          if (VIEW_MODES_VALIDAS.includes(view)) {
              viewMode = view;
              try { localStorage.setItem(VIEW_MODE_KEY, viewMode); } catch (err) { /* noop */ }
          }
          aplicarVistaUI();

          // Un marcador con búsqueda guardada vuelve a ejecutarla.
          if ((params.get('query') || '').trim()) {
              document.getElementById("searchForm")?.requestSubmit();
          }
      }

      document
        .getElementById("searchForm")
        .addEventListener("submit", async (e) => {
          e.preventDefault();

          // Cancela cualquier búsqueda anterior en curso antes de lanzar la nueva
          const mySequence = ++searchSequence;
          if (activeSearchController) activeSearchController.abort();
          if (activeLoadMoreController) activeLoadMoreController.abort();
          activeSearchController = new AbortController();
          const searchSignal = activeSearchController.signal;
          showGlobalLoader();

          // Marca la búsqueda como en vuelo: si el usuario toca un filtro
          // mientras la UI dice "Buscando...", el refresh queda pendiente.
          busquedaEnCurso = true;

          const query = document.getElementById("query").value;
          const minSize = hiddenMinSize.value;
          const qualityTag = qualityInput.value;
          const category =
            document.querySelector('input[name="category"]:checked')?.value ||
            "all";
          const requireHdr = document.getElementById("filterHDR").checked;
          const requireHevc = document.getElementById("filterHEVC").checked;
          const sdrOnly = document.getElementById("filterSDR")?.checked || false;
          const minBpp = document.getElementById("filterMinBpp")?.value || "0";
          const sortMode =
            document.getElementById("sortSelector")?.value || "seeders_desc";

          const btnText = document.getElementById("btnText");
          const btnSpinner = document.getElementById("btnSpinner");
          const searchBtn = document.getElementById("searchBtn");
          const resultsSection = document.getElementById("resultsSection");
          const resultsList = document.getElementById("resultsList");
          const resultsCount = document.getElementById("resultsCount");
          const errorBox = document.getElementById("errorBox");
          const errorMessage = document.getElementById("errorMessage");

          searchBtn.disabled = true;
          selectionSearchPending = true;
          actualizarBarraSeleccion();
          searchBtn.classList.add("opacity-75", "cursor-not-allowed");
          btnText.textContent = "Buscando...";
          btnSpinner.classList.remove("hidden");

          resultsSection.classList.add("hidden");
          errorBox.classList.add("hidden");
          resultsList.innerHTML = "";
          document.getElementById('loadMoreContainer').classList.add('hidden');
          
          // INIT VARS
          globalCurrentResults = [];
          globalRenderedCount = 0;
          globalPage = 1;
          globalHasMore = false;
          globalTotalGroups = 0;
          globalSearchParams = null;
          // Esta búsqueda ya lee los filtros actuales del DOM: descarta el
          // refresh pendiente y el debounce armado (evita peticiones duplicadas).
          filtroPendiente = false;
          clearTimeout(filterRefreshTimer);
          filterRefreshTimer = null;

          // Función con reintentos para lidiar con el Timeout de Cloudflare (504 o 502) en Jackett.
          // SOLO se reintentan errores transitorios: fallos de red (TypeError),
          // 502 y 504. Los 4xx (400/401/403/404/429) y el resto de 5xx se
          // lanzan de inmediato: reintentarlos solo repite el mismo fallo y
          // gasta la cuota de rate limit (60 req/min), pudiendo provocar un 429.
          const fetchWithRetry = async (url, retries = 1) => {
              for (let i = 0; i <= retries; i++) {
                  btnText.textContent = i > 0 ? `Reintentando (${i}/${retries})...` : "Buscando...";

                  let response;
                  try {
                      response = await fetch(url, { signal: searchSignal });
                  } catch (error) {
                      // Cancelación del usuario o de una búsqueda más reciente.
                      if (error.name === "AbortError") throw error;
                      // fetch lanza TypeError ante errores de red: es lo único
                      // que se reintenta si quedan intentos.
                      if (error instanceof TypeError && i < retries) {
                          console.warn(`Intento ${i + 1} falló por error de red. Reintentando...`, error);
                          await new Promise((resolve) => setTimeout(resolve, 500 * (i + 1)));
                          continue;
                      }
                      throw error;
                  }

                  if (response.ok) {
                      try {
                          return await response.json();
                      } catch (_) {
                          throw new Error("El servidor devolvió una respuesta inválida.");
                      }
                  }

                  // 502/504: error transitorio del proxy (Cloudflare/Jackett).
                  if ((response.status === 502 || response.status === 504) && i < retries) {
                      console.warn(`Intento ${i + 1} falló con HTTP ${response.status}. Reintentando...`);
                      await new Promise((resolve) => setTimeout(resolve, 500 * (i + 1)));
                      continue;
                  }

                  // Cualquier otro caso: fallar ya, sin reintentar.
                  let payload = {};
                  try {
                      payload = await response.json();
                  } catch (_) {
                      // Cuerpo sin JSON: se usa el mensaje genérico.
                  }
                  const mensaje =
                      payload.error || `Error HTTP ${response.status} del servidor backend.`;
                  throw new Error(
                      response.status === 429
                          ? `${mensaje} Esperá un momento antes de volver a buscar.`
                          : mensaje,
                  );
              }
              throw new Error("No se pudo completar la búsqueda.");
          };

          try {
            const isLatino = document.getElementById("langLatino").checked;
            const isCastellano = document.getElementById("langCastellano").checked;
            const isSub = document.getElementById("langSub").checked;
            const isOtro = document.getElementById("langOtro").checked;

            const selectedLangs = [];
            if (isLatino) selectedLangs.push("latino");
            if (isCastellano) selectedLangs.push("castellano");
            if (isSub) selectedLangs.push("sub");
            if (isOtro) selectedLangs.push("otros");

            const langFilterVal = selectedLangs.length > 0 ? selectedLangs.join(",") : "all";

            const params = new URLSearchParams({
              query: query,
              min_size_gb: minSize,
              quality_tag: qualityTag,
              category: category,
              hdr: requireHdr,
              hevc: requireHevc,
              sdr_only: sdrOnly,
              min_bpp: minBpp,
              sort: sortMode,
              lang_filter: langFilterVal,
              page: 1,
              per_page: RESULTS_PER_PAGE,
            });

            const data = await fetchWithRetry(`/api/search?${params.toString()}`);

            // Se guarda ya con la página vacía: así un cambio de filtro posterior
            // sigue repitiendo la búsqueda en lugar de quedar sin efecto.
            globalSearchParams = params;

            // Guardar datos crudos para la exportación
            globalRawResults = data.results;
            globalLastQuery = query;
            addSearchHistory(query);

            // 200 con página vacía: es "sin resultados", no un error del servidor
            if (data.results.length === 0) {
              globalCurrentResults = [];
              podarSeleccionActual();
              mostrarResultadosVacios(
                "No se encontraron resultados para esta búsqueda. Probá con otros términos o relajá los filtros de tamaño y calidad.",
              );
              return;
            }

            const validGroups = buildValidGroups(data.results);

            if (validGroups.length === 0) {
              globalCurrentResults = [];
              podarSeleccionActual();
              mostrarResultadosVacios(
                "No se encontraron resultados tras aplicar los filtros locales de idioma (Intenta habilitar Otros, Latino, etc).",
              );
              return;
            }

            // Estado de paginación server-side
            globalPage = data.page || 1;
            globalHasMore = Boolean(data.has_more);
            globalTotalGroups =
              typeof data.total_groups === "number"
                ? data.total_groups
                : validGroups.length;

            globalCurrentResults = validGroups;
            podarSeleccionActual();
            globalRenderedCount = 0;
            resultsList.innerHTML = "";

            // El ordenamiento lo aplica el servidor (parámetro "sort"): no se
            // reordena acá para no duplicar el criterio ni desordenar la
            // paginación de "Cargar más".

            resultsCount.textContent = `${globalTotalGroups} OBRA${globalTotalGroups !== 1 ? "S" : ""} ENCONTRADA${globalTotalGroups !== 1 ? "S" : ""}`;
            resultsSection.classList.remove("hidden");

            renderNextBatch();
          } catch (error) {
            // Ignora errores de búsquedas canceladas o reemplazadas por una más reciente
            if (error.name === "AbortError" || mySequence !== searchSequence) return;
            errorMessage.textContent = error.message;
            errorBox.classList.remove("hidden");
          } finally {
            // Solo la búsqueda más reciente puede restaurar la UI
            if (mySequence === searchSequence) {
              searchBtn.disabled = false;
              searchBtn.classList.remove("opacity-75", "cursor-not-allowed");
              btnText.textContent = "Buscar";
              btnSpinner.classList.add("hidden");
              hideGlobalLoader();
              // Terminó la búsqueda (éxito o error): si el usuario tocó un
              // filtro mientras estaba en vuelo, se repite una sola vez.
              busquedaEnCurso = false;
              selectionSearchPending = false;
              podarSeleccionActual();
              actualizarBarraSeleccion();
              dispararRefreshPendiente();
            }
          }
        });
        
        // Al cambiar el criterio se repite la búsqueda: la paginación es del
        // servidor, así que ordenar solo lo ya cargado daría resultados engañosos.
        // Usa el mismo debounce (600 ms) que el resto de los filtros.
        document
          .getElementById("sortSelector")
          ?.addEventListener("change", refrescarBusquedaFiltrada);

        // --- Fase 2: cambio de vista compacta / detallada ---------------------
        // OJO: los botones usan `data-view-mode`; el contenedor usa
        // `data-view-current` (nombre distinto) para que `closest()` no
        // confunda el contenedor con un botón y no robe otros clics internos.
        function aplicarVistaUI() {
            document.querySelectorAll('button[data-view-mode]').forEach((btn) => {
                const activo = btn.getAttribute('data-view-mode') === viewMode;
                btn.setAttribute('aria-pressed', String(activo));
                btn.classList.toggle('active', activo);
            });
            document.getElementById('resultsList')?.setAttribute('data-view-current', viewMode);
        }

        function setViewMode(mode) {
            if (!VIEW_MODES_VALIDAS.includes(mode) || mode === viewMode) {
                aplicarVistaUI();
                return;
            }
            viewMode = mode;
            try { localStorage.setItem(VIEW_MODE_KEY, viewMode); } catch (err) { /* noop */ }
            aplicarVistaUI();
            sincronizarUrlFiltros(); // refleja la vista en la URL guardable
            renderResults();         // re-renderiza sin perder metadatos
        }

        // Re-render completo conservando todo el estado actual (orden, página,
        // filtros y metadatos por release): solo cambia la presentación.
        function renderResults() {
            const resultsList = document.getElementById("resultsList");
            if (!resultsList) return;
            resultsList.innerHTML = "";
            globalRenderedCount = 0;
            renderNextBatch();
            podarSeleccionActual();
        }

        function podarSeleccionActual() {
            const rc = window.MTReleaseCompare;
            if (!rc || typeof rc.pruneSelection !== "function") return;
            const torrents = globalCurrentResults.flatMap((group) =>
                Array.isArray(group.torrents) ? group.torrents : []
            );
            const pruned = rc.pruneSelection(seleccionados, torrents);
            if (pruned.size === seleccionados.size) return;
            seleccionados.forEach((_value, key) => {
                if (!pruned.has(key)) seleccionados.delete(key);
            });
            actualizarBarraSeleccion();
        }

        // FUNCIÓN DE RENDERIZADO POR LOTES (LAZY LOADING MANUAL)
        function renderNextBatch() {
            const fragment = document.createDocumentFragment();
            const resultsList = document.getElementById("resultsList");
            const loadMoreContainer = document.getElementById('loadMoreContainer');
            
            const nextBatch = globalCurrentResults.slice(globalRenderedCount, globalRenderedCount + RESULTS_PER_PAGE);
            
            nextBatch.forEach((groupObj) => {
               const { info, torrents, visibleCount, groupKey, episodes } = groupObj;

               // Fase 2: render seguro (escapado) compacto o detallado por grupo.
               const rc = window.MTReleaseCompare;
               const visibleTorrentsHTML = rc
                 ? rc.renderTorrentsForGroup(torrents || [], viewMode, info.title, {
                     // Fase 4: selección múltiple; se restaura tras re-render.
                     activa: true,
                     seleccionadas: seleccionados,
                     grupoKey: groupKey || "",
                     grupoTitulo: info.title || "",
                   })
                 : "";
               
               const posterImg = info.poster_url
                ? `<img src="${escapeHtml(info.poster_url)}" alt="${escapeHtml(info.title)}" class="w-full h-[400px] object-cover object-top border-b border-outline-variant" loading="lazy">`
                : `<div class="w-full h-[400px] bg-surface-container-low flex items-center justify-center border-b border-outline-variant">
                               <span class="material-symbols-outlined text-on-surface-variant text-6xl" aria-hidden="true">movie</span>
                           </div>`;

              const card = document.createElement("div");
              card.className = `movie-group-card group bg-surface-container-low border border-outline-variant rounded-lg overflow-hidden flex flex-col shadow-poster`;

              const isFav = favorites.some(f => f.key === groupKey);
              const favIcon = isFav ? '<span class="material-symbols-outlined">favorite</span>' : '<span class="material-symbols-outlined">favorite_border</span>';
              const favClass = isFav ? 'text-primary' : 'text-on-surface-variant';

              card.innerHTML = `
                        <div class="relative group/poster">
                            ${posterImg}
                            <div class="absolute inset-0 bg-black/60 opacity-0 group-hover/poster:opacity-100 transition-opacity flex items-center justify-center backdrop-blur-sm">
                                <button type="button" class="fav-btn ${favClass} bg-surface-container-low hover:bg-surface-container p-3 rounded-full text-3xl transition-all transform hover:scale-110 shadow-control border border-outline-variant" data-key="${escapeHtml(groupKey)}" data-fav-info="${escapeHtml(encodeData(info))}" title="Guardar / Quitar Favorito">
                                    ${favIcon}
                                </button>
                            </div>
                        </div>
                        <div class="p-6 flex flex-col flex-grow">
                            <h3 class="font-headline text-headline-lg text-on-surface mb-2 leading-tight">${escapeHtml(info.title)} <span class="font-sans text-on-surface-variant">(${escapeHtml(info.year || "?")})</span></h3>
                            <p class="text-body-md text-on-surface-variant mb-6 line-clamp-3" title="${escapeHtml(info.overview || "")}">${escapeHtml(info.overview || "Sin sinopsis disponible.")}</p>
                            
                            <div class="flex gap-2 mt-auto mb-4">
                                ${buildSubtitlesButton(info, episodes || [])}
                            </div>

                            <details class="group/details">
                                <summary class="list-none cursor-pointer bg-surface-container-low hover:bg-surface-container border border-outline-variant rounded-lg p-4 font-medium text-center transition-colors flex items-center justify-center gap-2">
                                    <span class="font-sans text-on-surface">Ver ${visibleCount} Torrents Disponibles</span>
                                    <span class="material-symbols-outlined text-[16px] group-open/details:rotate-180 transition-transform text-on-surface-variant">expand_more</span>
                                </summary>
                                <div class="mt-4 pt-4 border-t border-outline-variant/50">
                                    ${visibleTorrentsHTML}
                                </div>
                            </details>
                        </div>
                    `;
              fragment.appendChild(card);
            });
            
            resultsList.appendChild(fragment);
            globalRenderedCount += nextBatch.length;
            
            // La visibilidad la controla el servidor (has_more), no el conteo local
            if (globalHasMore) {
                loadMoreContainer.classList.remove('hidden');
            } else {
                loadMoreContainer.classList.add('hidden');
            }

            // Fase 4 (carga incremental): tras anexar el lote, quitar de la
            // selección lo que ya no corresponda a los resultados vigentes y
            // refrescar contador/barra. Antes solo se hacía en renderResults.
            podarSeleccionActual();
            actualizarBarraSeleccion();
        }
        
        // Carga de la siguiente página desde el servidor
        document.getElementById('loadMoreBtn').addEventListener('click', async () => {
            if (!globalHasMore || globalLoadingMore || !globalSearchParams) return;

            // Guardia de secuencia: si arranca una búsqueda nueva, esta página
            // vieja se descarta en lugar de anexarse a la nueva.
            const mySequence = searchSequence;
            if (activeLoadMoreController) activeLoadMoreController.abort();
            const controller = new AbortController();
            activeLoadMoreController = controller;

            globalLoadingMore = true;
            const btn = document.getElementById('loadMoreBtn');
            const originalHTML = btn.innerHTML;
            btn.disabled = true;
            btn.classList.add('opacity-75', 'cursor-not-allowed');
            btn.innerHTML = '<span class="material-symbols-outlined text-[16px] mr-2">refresh</span> Cargando más...';

            try {
                const nextPage = (globalPage || 1) + 1;
                const params = new URLSearchParams(globalSearchParams);
                params.set('page', nextPage);

                const response = await fetch(`/api/search?${params.toString()}`, {
                    signal: controller.signal,
                });
                const data = await response.json();
                if (!response.ok) {
                    throw new Error(data.error || 'Error cargando más resultados.');
                }

                // Una búsqueda más reciente reemplazó a esta: no mezclar lotes.
                if (mySequence !== searchSequence) return;

                const newGroups = buildValidGroups(data.results || []);

                // Acumular resultados para renderizado y exportación
                globalCurrentResults = globalCurrentResults.concat(newGroups);
                globalRawResults = (globalRawResults || []).concat(data.results || []);
                globalPage = data.page || nextPage;
                globalHasMore = Boolean(data.has_more);
                if (typeof data.total_groups === 'number') {
                    globalTotalGroups = data.total_groups;
                }

                // Posicionar el cursor de renderizado al inicio del nuevo lote
                globalRenderedCount = globalCurrentResults.length - newGroups.length;
                renderNextBatch();
            } catch (error) {
                // Cancelaciones y respuestas viejas no son errores para el usuario.
                if (error.name === 'AbortError' || mySequence !== searchSequence) return;
                alert(error.message);
            } finally {
                if (activeLoadMoreController === controller) {
                    activeLoadMoreController = null;
                }
                btn.disabled = false;
                btn.classList.remove('opacity-75', 'cursor-not-allowed');
                btn.innerHTML = originalHTML;
                globalLoadingMore = false;
            }
        });

        // Función RPC Enviar a Deluge Remoto
        async function sendToDeluge(magnetUrl, btnElement) {
            let originalHTML = null;
            let originalClasses = null;

            try {
                // TODO el acceso/manipulación del DOM va dentro del try: si falta
                // el icono o el texto, el catch lo informa y el finally restaura.
                originalHTML = btnElement.innerHTML;
                originalClasses = btnElement.className;
                const textSpan = btnElement.querySelector('.btn-text');
                const icon =
                    btnElement.querySelector('[data-role="deluge-icon"]') ||
                    btnElement.querySelector('.material-symbols-outlined');

                if (icon) {
                    icon.className = 'material-symbols-outlined animate-pulse';
                    icon.textContent = 'refresh';
                    icon.style.fontVariationSettings = "'FILL' 0, 'wght' 400, 'GRAD' 0, 'opsz' 24";
                }
                if (textSpan) textSpan.textContent = 'Enviando...';
                btnElement.disabled = true;
                btnElement.classList.add('opacity-75', 'cursor-not-allowed');

                // Timeout generoso: Deluge remoto puede tardar (añadir + verificar
                // estado), pero sin escape el botón queda clavado en "Enviando...".
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 150000);

                try {
                    const res = await fetch('/api/deluge/add', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            ...(apiToken ? { 'X-Api-Token': apiToken } : {}),
                        },
                        body: JSON.stringify({ magnet: magnetUrl }),
                        signal: controller.signal,
                    });

                    const data = await res.json();

                    if (!res.ok) {
                        throw new Error(data.error || 'Ocurrió un error de red o de clave incorrecta.');
                    }

                    // Éxito: feedback verde breve antes de que el finally restaure.
                    btnElement.innerHTML = '<span class="material-symbols-outlined text-[16px] mr-1">check_circle</span> <span class="btn-text">Añadido!</span>';
                    btnElement.className = 'bg-tertiary-container text-on-tertiary-container px-4 py-3 rounded-lg text-sm font-bold flex items-center gap-2 transition-all flex-grow md:flex-grow-0 justify-center';

                    await new Promise((resolve) => setTimeout(resolve, 1200));
                } catch (error) {
                    if (error.name === 'AbortError') {
                        throw new Error('El servidor tardó demasiado en responder (timeout de 150s). El torrent puede haberse añadido igual: revisá Deluge.');
                    }
                    throw error;
                } finally {
                    clearTimeout(timeoutId);
                }

            } catch (error) {
                alert("Error interactuando con Deluge:\n" + error.message);
            } finally {
                // Restaura SIEMPRE: innerHTML, clases, disabled y texto.
                if (originalHTML !== null) {
                    btnElement.innerHTML = originalHTML;
                    btnElement.className = originalClasses;
                } else {
                    const textSpanFinal = btnElement.querySelector('.btn-text');
                    if (textSpanFinal) textSpanFinal.textContent = 'Enviar a Deluge';
                }
                btnElement.disabled = false;
                btnElement.classList.remove('opacity-75', 'cursor-not-allowed');
            }
        }

        // =====================================================================
        // Fase 4: selección y envío de MULTIPLES torrents a Deluge
        //
        // - Solo se seleccionan torrents aceptables y accesibles (visibles +
        //   magnet/URL válida; el checkbox solo se renderiza para esos).
        // - La selección se conserva durante re-renderizados y durante la
        //   confirmación; cancelar no la toca; nada se hace destructivo hasta
        //   confirmar explícitamente.
        // - Duplicados por magnet/infohash: no se cuentan ni se envían dos
        //   veces (además, el backend revalida y deduplica el lote).
        // - Confirmación antes de enviar; resultado individual por torrent;
        //   los fallos parciales no se presentan como éxito total.
        // =====================================================================

        const MULTI_ESTADOS = {
            enviado: { label: "Enviado", clase: "text-tertiary-fixed-dim" },
            duplicado: { label: "Ya existente / duplicado", clase: "text-on-surface-variant" },
            rechazado: { label: "Rechazado por validación", clase: "text-error" },
            error: { label: "Error del servicio", clase: "text-error" },
        };

        // Resultados seguros se renderizan con textContent (nada sin escapar).
        // Resumen de la selección preservando separación por obra/temporada.
        function resumenSeleccion() {
            const items = Array.from(seleccionados.values());
            const lotes = new Map();
            items.forEach((it) => {
                const clave = (it.grupo_key || it.obra || "") + "|" +
                    (it.temporada === null || it.temporada === undefined || it.temporada === "" ? "" : String(it.temporada)) + "|" +
                    (it.es_temporada_completa ? "1" : "0");
                if (!lotes.has(clave)) {
                    lotes.set(clave, {
                        obra: it.obra || it.grupo_key || "(sin obra)",
                        temporada: it.temporada,
                        es_temporada_completa: !!it.es_temporada_completa,
                        n: 0,
                    });
                }
                lotes.get(clave).n += 1;
            });
            return { total: items.length, lotes: Array.from(lotes.values()) };
        }

        function actualizarBarraSeleccion() {
            const bar = document.getElementById("multiSelectBar");
            const countEl = document.getElementById("multiCount");
            const sendBtn = document.getElementById("multiSendBtn");
            const n = seleccionados.size;
            if (countEl) countEl.textContent = String(n);
            if (sendBtn) sendBtn.disabled = n === 0 || selectionSearchPending;
            if (bar) bar.hidden = n === 0;
            // Si la selección cambia, la confirmación pendiente se cierra
            // (sin tocar la selección).
            ocultarConfirmacionMulti();
        }

        function ocultarConfirmacionMulti() {
            const panel = document.getElementById("multiConfirmPanel");
            if (panel) panel.hidden = true;
        }

        // Paso 1: mostrar confirmación. NO se toca ni se limpia la selección.
        function mostrarConfirmacionMulti() {
            if (seleccionados.size === 0) return; // lote vacío: no se envía nada
            const panel = document.getElementById("multiConfirmPanel");
            const resumenEl = document.getElementById("multiConfirmResumen");
            const info = resumenSeleccion();
            if (resumenEl) {
                // textContent: nada dinámico se inserta como HTML.
                const lineas = info.lotes.map((l) => {
                    const t = (l.temporada === null || l.temporada === undefined || l.temporada === "" ? "" : (" · temporada " + l.temporada));
                    const pack = l.es_temporada_completa ? " · temporada completa" : "";
                    return "• " + l.n + " en " + l.obra + t + pack;
                });
                resumenEl.textContent =
                    "Se enviarán " + info.total + " torrent(s), sin duplicados, a Deluge. " +
                    "La selección no se pierde. " + lineas.join(" ");
            }
            if (panel) panel.hidden = false;
        }

        // Paso 2 (tras confirmar): POST /api/deluge/add-batch con los items.
        // La selección NO se limpia; los resultados se muestran por torrent.
        async function enviarSeleccionados() {
            const confirmBtn = document.getElementById("multiConfirmBtn");
            if (seleccionados.size === 0) { ocultarConfirmacionMulti(); return; } // lote vacío seguro
            const items = Array.from(seleccionados.values()).map((it) => ({
                magnet: it.magnet,
                titulo: it.titulo || undefined,
                grupo_key: it.grupo_key || undefined,
                obra: it.obra || undefined,
                temporada: (it.temporada === "" || it.temporada === undefined) ? null : it.temporada,
                es_temporada_completa: !!it.es_temporada_completa,
            }));

            ocultarConfirmacionMulti();
            if (confirmBtn) confirmBtn.disabled = true;
            setMultiStatus("Enviando lote a Deluge…");
            try {
                const res = await fetch("/api/deluge/add-batch", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        ...(apiToken ? { "X-Api-Token": apiToken } : {}),
                    },
                    body: JSON.stringify({ items }),
                });
                const data = await res.json().catch(() => null);
                if (!res.ok) {
                    // Error de lote (p. ej. lote vacío/no autorizado): no se
                    // reporta éxito; la selección se conserva.
                    const msg = (data && (data.error || data.mensaje)) || "Error en el envío por lotes.";
                    setMultiStatus("No se envió nada: " + msg);
                    renderResultadosMulti(null, msg);
                    return;
                }
                // Fallos parciales NO hacen parecer exitoso todo el lote.
                if (data && data.ok === true) {
                    setMultiStatus("Lote procesado sin fallos.");
                } else {
                    const r = (data && data.resumen) || {};
                    setMultiStatus(
                        "Lote procesado con fallos: " +
                        (r.enviado || 0) + " enviado(s), " +
                        (r.duplicado || 0) + " duplicado(s), " +
                        (r.rechazado || 0) + " rechazado(s), " +
                        (r.error || 0) + " error(es). No se reporta éxito total."
                    );
                }
                renderResultadosMulti(data, null);
            } catch (err) {
                // Error de red: no se sabe si algo se envió; NO se dice éxito.
                const msg = "No se pudo completar el envío por lotes. Revisá Deluge antes de reintentar.";
                setMultiStatus(msg);
                renderResultadosMulti(null, msg);
            } finally {
                if (confirmBtn) confirmBtn.disabled = false;
            }
        }

        function setMultiStatus(texto) {
            const el = document.getElementById("multiStatus");
            if (el) el.textContent = texto;
        }

        // Renderizado SEGURO de resultados individuales (textContent; nada sin escapar).
        function renderResultadosMulti(data, errorMsg) {
            const cont = document.getElementById("multiResults");
            if (!cont) return;
            cont.textContent = "";
            if (errorMsg) {
                const p = document.createElement("p");
                p.className = "text-error text-xs";
                p.textContent = errorMsg; // textContent: seguro
                cont.appendChild(p);
                return;
            }
            const resultados = (data && Array.isArray(data.resultados)) ? data.resultados : [];
            if (resultados.length === 0) return;

            const ul = document.createElement("ul");
            ul.className = "flex flex-col gap-1 mt-2";
            resultados.forEach((r) => {
                const li = document.createElement("li");
                li.className = "text-xs flex flex-wrap items-center gap-2";
                const meta = MULTI_ESTADOS[r.resultado] || { label: String(r.resultado || ""), clase: "" };
                const estado = document.createElement("span");
                estado.className = "font-semibold " + meta.clase;
                estado.textContent = meta.label; // textContent: seguro
                const titulo = document.createElement("span");
                titulo.className = "text-on-surface-variant break-words";
                titulo.textContent = r.titulo || "(sin título)";
                const detalle = document.createElement("span");
                detalle.className = "text-on-surface-variant";
                detalle.textContent = r.detalle ? "— " + r.detalle : "";
                li.appendChild(estado);
                li.appendChild(titulo);
                if (detalle.textContent) li.appendChild(detalle);
                ul.appendChild(li);
            });
            cont.appendChild(ul);
        }

        function limpiarSeleccionMulti() {
            seleccionados.clear();
            // refleja el estado en los checkboxes actualmente renderizados
            document.querySelectorAll('input[data-torrent-select]').forEach((cb) => { cb.checked = false; });
            actualizarBarraSeleccion();
            setMultiStatus("");
            renderResultadosMulti(null, null);
        }

        // --- Delegación de eventos ---
        // Toda acción que depende de datos externos se resuelve por atributos data-*,
        // nunca interpolando código dentro de un atributo onclick.

        // Copia al portapapeles con fallbacks: navigator.clipboard no existe en
        // contextos no seguros (http://<IP-LAN>), y sin catch habría una
        // promesa rechazada sin manejar.
        const copiarAlPortapapeles = async (texto) => {
            if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
                try {
                    await navigator.clipboard.writeText(texto);
                    return true;
                } catch (err) {
                    console.warn('Clipboard API falló, se intenta fallback:', err);
                }
            }
            // Fallback: textarea temporal + execCommand (sigue disponible en http)
            try {
                const ta = document.createElement('textarea');
                ta.value = texto;
                ta.setAttribute('readonly', '');
                ta.style.position = 'fixed';
                ta.style.top = '-9999px';
                document.body.appendChild(ta);
                ta.select();
                const ok = document.execCommand('copy');
                document.body.removeChild(ta);
                return ok;
            } catch (err) {
                console.warn('Fallback de copia falló:', err);
                return false;
            }
        };

        // Fase 4: cambios en la selección múltiple (delegado; no re-renderiza
        // ni re-consulta; la selección sobrevive a re-renderizados y confirmación).
        document.addEventListener('change', (e) => {
    const cb = e.target.closest('input[data-torrent-select]');
    if (!cb) return;
    const key = cb.getAttribute('data-dedupe-key');
    if (!key) return;
    if (cb.checked) {
        // `magnet` crudo en atributo escapado; no se inserta como HTML.
        const temporada = cb.getAttribute('data-temporada');
        seleccionados.set(key, {
            magnet: cb.getAttribute('data-magnet') || "",
            titulo: cb.getAttribute('data-titulo') || undefined,
            grupo_key: cb.getAttribute('data-grupo-key') || undefined,
            obra: cb.getAttribute('data-obra') || undefined,
            temporada: temporada === "" || temporada === null ? null : temporada,
            es_temporada_completa: cb.getAttribute('data-es-temporada-completa') === 'true',
        });
    } else {
        seleccionados.delete(key);
    }
    actualizarBarraSeleccion();
});

        document.addEventListener('click', (e) => {
    // Fase 4: controles de selección múltiple (delegados; sin handlers inline)
    // Confirmación antes de enviar; cancelar no toca la selección.
    const multiSend = e.target.closest('[data-multi-send]');
    if (multiSend) { mostrarConfirmacionMulti(); return; }
    const multiConfirm = e.target.closest('[data-multi-confirm]');
    if (multiConfirm) { enviarSeleccionados(); return; }
    const multiCancel = e.target.closest('[data-multi-cancel]');
    if (multiCancel) { ocultarConfirmacionMulti(); return; } // selección intacta
    const multiClear = e.target.closest('[data-multi-clear]');
    if (multiClear) { limpiarSeleccionMulti(); return; }

    // Fase 2: cambio de vista compacta/detallada (delegado, accesible por teclado)
    const viewBtn = e.target.closest('button[data-view-mode]');
    if (viewBtn) {
        setViewMode(viewBtn.getAttribute('data-view-mode'));
        return;
    }

    // NOTA: data-magnet-deluge="..." y data-magnet-copy="..." los renderiza
    // MTReleaseCompare (static/js/release_compare.js) con escapado; aquí solo
    // se resuelven por delegación con closest('[data-magnet-deluge]') /
    // closest('[data-magnet-copy]'). Nunca handlers inline.

    // Fase 2: marcar / guardar filtros actuales (sin almacenamiento en servidor)
    const saveFiltersBtn = e.target.closest('[data-save-filters]');
    if (saveFiltersBtn) {
        guardarFiltrosActuales();
        return;
    }

    const copyBtn = e.target.closest('[data-magnet-copy]');
    if (copyBtn) {
        const magnet = copyBtn.getAttribute('data-magnet-copy');
        copiarAlPortapapeles(magnet).then((ok) => {
            if (ok) {
                alert('¡Enlace Magnet copiado!');
            } else {
                // Último recurso: el usuario puede copiarlo a mano.
                window.prompt('No se pudo copiar automáticamente. Copiá el Magnet:', magnet);
            }
        });
        return;
    }
    
    const delugeBtn = e.target.closest('[data-magnet-deluge]');
    if (delugeBtn) {
        const magnet = delugeBtn.getAttribute('data-magnet-deluge');
        sendToDeluge(magnet, delugeBtn);
        return;
    }

    // Favorito desde la tarjeta de resultados
    const favBtn = e.target.closest('.fav-btn');
    if (favBtn) {
        const rawInfo = favBtn.getAttribute('data-fav-info');
        if (!rawInfo) return;
        try {
            toggleFavorite(favBtn.getAttribute('data-key'), JSON.parse(decodeURIComponent(rawInfo)));
        } catch (err) {
            console.warn('No se pudo actualizar el favorito:', err);
        }
        return;
    }

    // Quitar favorito desde el modal de favoritos
    const favRemove = e.target.closest('[data-fav-remove]');
    if (favRemove) {
        const rawInfo = favRemove.getAttribute('data-fav-info');
        if (!rawInfo) return;
        try {
            toggleFavorite(favRemove.getAttribute('data-fav-remove'), JSON.parse(decodeURIComponent(rawInfo)));
        } catch (err) {
            console.warn('No se pudo eliminar el favorito:', err);
        }
        return;
    }

    // Buscar torrents desde una tarjeta de favoritos
    const favSearch = e.target.closest('[data-fav-search]');
    if (favSearch) {
        document.getElementById('query').value = favSearch.getAttribute('data-fav-search');
        document.getElementById('closeFavoritesBtn').click();
        document.getElementById('searchBtn').click();
        return;
    }

    // Abrir modal de subtítulos
    const subBtn = e.target.closest('[data-sub-id]');
    if (subBtn) {
        let episodes = [];
        try {
            episodes = JSON.parse(decodeURIComponent(subBtn.getAttribute('data-sub-episodes') || '[]'));
        } catch (_) {
            episodes = [];
        }
        window.openSubtitlesModal(
            subBtn.getAttribute('data-sub-id'),
            subBtn.getAttribute('data-sub-title'),
            subBtn.getAttribute('data-sub-media') || 'movie',
            Array.isArray(episodes) ? episodes : [],
        );
        return;
    }

    // Descargar subtítulo
    const subDownload = e.target.closest('[data-sub-file]');
    if (subDownload) {
        window.downloadSubtitle(subDownload.getAttribute('data-sub-file'), subDownload);
    }
});

// --- Búsqueda en tiempo real con debounce ---
// Espera 1200ms tras la última pulsación, exige al menos 4 caracteres
// y evita repetir la misma búsqueda. Las búsquedas previas se cancelan
// automáticamente gracias al AbortController del handler de "submit".
let realtimeSearchTimer = null;
let lastRealtimeQuery = "";
const realtimeQueryInput = document.getElementById("query");

realtimeQueryInput.addEventListener("input", () => {
    clearTimeout(realtimeSearchTimer);
    const value = realtimeQueryInput.value.trim();

    // No buscar con términos demasiado cortos
    if (value.length < 4) {
        lastRealtimeQuery = "";
        return;
    }

    realtimeSearchTimer = setTimeout(() => {
        if (value === lastRealtimeQuery) return;
        lastRealtimeQuery = value;
        document.getElementById("searchForm").requestSubmit();
    }, 1200);
});

// --- Exportación de resultados (JSON / CSV) ---
const downloadBlob = (content, filename, mimeType) => {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
};

const csvEscape = (value) => {
    let text = value === null || value === undefined ? "" : String(value);
    // Neutraliza la inyección de fórmulas al abrir el CSV en Excel/Sheets:
    // un valor que empieza con = + - @ (o tab/CR) se interpreta como fórmula.
    if (/^[=+\-@\t\r]/.test(text)) {
        text = "'" + text;
    }
    return `"${text.replace(/"/g, '""')}"`;
};

const buildExportSlug = () => {
    const slug = (globalLastQuery || "resultados")
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .replace(/[^a-z0-9]+/gi, "_")
        .replace(/^_+|_+$/g, "")
        .toLowerCase();
    return slug || "resultados";
};

const exportResults = (format) => {
    if (!globalRawResults || globalRawResults.length === 0) {
        alert("No hay resultados para exportar. Realiza una búsqueda primero.");
        return;
    }

    const slug = buildExportSlug();
    const date = new Date().toISOString().slice(0, 10);
    const baseName = `media-tracker_${slug}_${date}`;

    if (format === "json") {
        const payload = globalRawResults.map((group) => ({
            title: group.group_info?.title,
            year: group.group_info?.year,
            tmdb_id: group.group_info?.id,
            overview: group.group_info?.overview,
            poster_url: group.group_info?.poster_url,
            torrents: (group.torrents || []).map((t) => ({
                title: t.title,
                size_gb: t.size_gb,
                seeders: t.seeders,
                tracker: t.tracker,
                quality: t.quality,
                codec: t.codec,
                spanish_support: t.spanish_support,
                audio_support: t.audio_support,
                is_full_season: t.is_full_season,
                season: t.season,
                episode: t.episode,
                magnet: t.magnet,
                tech: t.tech,
            })),
        }));
        downloadBlob(
            JSON.stringify(payload, null, 2),
            `${baseName}.json`,
            "application/json;charset=utf-8"
        );
        return;
    }

    // CSV
    const headers = [
        "Obra",
        "Año",
        "Título del torrent",
        "Tamaño (GB)",
        "Seeders",
        "Tracker",
        "Calidad",
        "Codec",
        "Idioma",
        "Audio",
        "Fuente",
        "Bits",
        "HDR",
        "Mbps",
        "bpp",
        "Veredicto",
        "Temporada completa",
        "Magnet",
    ];
    const rows = [headers.map(csvEscape).join(",")];

    globalRawResults.forEach((group) => {
        (group.torrents || []).forEach((t) => {
            const tech = t.tech || {};
            rows.push(
                [
                    group.group_info?.title,
                    group.group_info?.year,
                    t.title,
                    t.size_gb,
                    t.seeders,
                    t.tracker,
                    t.quality,
                    t.codec,
                    t.spanish_support || "",
                    t.audio_support || "",
                    tech.source || "",
                    tech.bit_depth || "",
                    tech.hdr || "",
                    typeof tech.mbps === "number" ? tech.mbps : "",
                    typeof tech.bpp === "number" ? tech.bpp : "",
                    tech.tier_label || "",
                    t.is_full_season ? "Sí" : "No",
                    t.magnet || "",
                ]
                    .map(csvEscape)
                    .join(",")
            );
        });
    });

    // BOM UTF-8 para que Excel reconozca los acentos
    downloadBlob(
        "\uFEFF" + rows.join("\r\n"),
        `${baseName}.csv`,
        "text/csv;charset=utf-8"
    );
};

document.getElementById("exportJsonBtn")?.addEventListener("click", () => exportResults("json"));
document.getElementById("exportCsvBtn")?.addEventListener("click", () => exportResults("csv"));

// Fase 2: aplicar vista y restaurar filtros guardados en la URL al cargar.
restaurarFiltrosDesdeUrl();
