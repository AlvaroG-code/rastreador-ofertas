// Copiar, confirmar, filtros automáticos y aviso de espera.
document.addEventListener("click", async (e) => {
  const boton = e.target.closest("[data-copiar]");
  if (!boton) return;
  const origen = document.querySelector(boton.dataset.copiar);
  const antes = boton.textContent;
  try {
    await navigator.clipboard.writeText(origen.value ?? origen.textContent);
    boton.textContent = "Copiado";
  } catch {
    boton.textContent = "No se ha podido copiar";
  }
  setTimeout(() => { boton.textContent = antes; }, 1800);
});

document.addEventListener("change", (e) => {
  if (e.target.matches("[data-auto]")) e.target.form.requestSubmit();
});

document.addEventListener("submit", (e) => {
  const boton = e.submitter;
  const pregunta = boton?.dataset.confirma || e.target.dataset.confirma;
  if (pregunta && !confirm(pregunta)) { e.preventDefault(); return; }
  // La pestaña pulsada sustituye al valor guardado del filtro.
  if (boton?.name === "v") e.target.querySelector("[data-valor]")?.remove();
  if (boton?.dataset.espera) {
    setTimeout(() => { boton.disabled = true; boton.textContent = boton.dataset.espera; }, 0);
  }
});

// Al pegar una página se envía su HTML, que conserva los enlaces de las ofertas.
document.addEventListener("paste", (e) => {
  if (!e.target.matches?.("[data-pegar]")) return;
  e.preventDefault();
  const form = e.target.form;
  form.elements.html.value = e.clipboardData.getData("text/html") || e.clipboardData.getData("text/plain");
  e.target.value = "Leyendo las ofertas…";
  form.requestSubmit();
});
