"use strict";

// Behavior that HTML and HTMX do not cover. All listeners sit on the document,
// because HTMX replaces parts of the page.

const byId = (id) => document.getElementById(id);

document.addEventListener("click", (event) => {
  const setBox = byId("set-box");
  if (setBox?.open && !setBox.contains(event.target)) setBox.open = false;

  const more = event.target.closest("#more-filters");
  if (more) more.setAttribute("aria-expanded", String(more.ariaExpanded !== "true"));
});

document.addEventListener("keydown", (event) => {
  const setBox = byId("set-box");
  if (event.key === "Escape" && setBox?.open) {
    setBox.open = false;
    byId("set-summary").focus();
  }
});
