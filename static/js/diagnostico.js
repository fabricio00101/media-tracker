// Diagnóstico de integraciones (Fase 1). JavaScript vanilla, sin frameworks.
// Seguridad: nunca se inserta contenido dinámico con innerHTML; se usa
// textContent para no abrir XSS con mensajes de servicios externos.
(function () {
  "use strict";

  var ESTADOS = {
    disponible: "Disponible",
    "no disponible": "No disponible",
    "no configurado": "No configurado",
  };

  var apiToken =
    document.querySelector('meta[name="api-token"]')?.content || "";

  function etiquetaEstado(estado) {
    return ESTADOS[estado] || String(estado || "desconocido");
  }

  function formatearLatencia(latenciaMs) {
    if (typeof latenciaMs !== "number" || !isFinite(latenciaMs)) return "—";
    return latenciaMs.toFixed(1) + " ms";
  }

  function renderServicios(servicios) {
    var cuerpo = document.getElementById("cuerpo");
    var tabla = document.getElementById("tabla");
    while (cuerpo.firstChild) cuerpo.removeChild(cuerpo.firstChild);

    (servicios || []).forEach(function (servicio) {
      var tr = document.createElement("tr");

      var tdNombre = document.createElement("td");
      tdNombre.textContent = servicio.name || "";
      tr.appendChild(tdNombre);

      var tdEstado = document.createElement("td");
      tdEstado.className =
        "estado " + String(servicio.state || "").replace(/\s+/g, "_");
      tdEstado.textContent = etiquetaEstado(servicio.state);
      tr.appendChild(tdEstado);

      var tdLatencia = document.createElement("td");
      tdLatencia.textContent = formatearLatencia(servicio.latency_ms);
      tr.appendChild(tdLatencia);

      var tdMensaje = document.createElement("td");
      tdMensaje.textContent = servicio.message || "";
      tr.appendChild(tdMensaje);

      cuerpo.appendChild(tr);
    });

    tabla.hidden = (servicios || []).length === 0;
  }

  function cargar() {
    var estado = document.getElementById("estado");
    var generado = document.getElementById("generado");
    estado.textContent = "Comprobando…";

    fetch("/api/internal/status", {
      headers: apiToken ? { "X-Api-Token": apiToken } : {},
      credentials: "same-origin",
    })
      .then(function (resp) {
        if (!resp.ok) {
          throw new Error("HTTP " + resp.status);
        }
        return resp.json();
      })
      .then(function (datos) {
        renderServicios(datos.services || []);
        estado.textContent = "Comprobación completada.";
        generado.textContent = datos.generated_at
          ? "Generado: " + datos.generated_at +
            " · timeout por comprobación: " +
            (datos.timeout_seconds != null ? datos.timeout_seconds + " s" : "—")
          : "";
      })
      .catch(function () {
        // Los errores no tumban la página ni exponen detalles técnicos.
        renderServicios([]);
        estado.textContent =
          "No se pudo obtener el diagnóstico. La aplicación sigue disponible; reintenta más tarde.";
        generado.textContent = "";
      });
  }

  document.getElementById("recheckBtn").addEventListener("click", cargar);
  cargar();
})();
