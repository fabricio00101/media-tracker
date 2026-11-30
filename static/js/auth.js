"use strict";

const authForm = document.getElementById("authForm");
if (authForm) {
  authForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const tokenField = authForm.elements.namedItem("token");
    const status = document.getElementById("authError");
    const submit = document.getElementById("authSubmit");
    if (!tokenField || !status || !submit) return;

    status.textContent = "";
    submit.disabled = true;
    try {
      const response = await fetch(authForm.action, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: tokenField.value }),
      });
      if (response.ok) {
        window.location.assign("/");
        return;
      }
      status.textContent = "No se pudo iniciar sesión. Revisa el token e inténtalo de nuevo.";
      tokenField.value = "";
      tokenField.focus();
    } catch {
      status.textContent = "No se pudo completar el inicio de sesión. Inténtalo de nuevo.";
    } finally {
      submit.disabled = false;
    }
  });
}
