"use strict";

// Behavior that HTML and HTMX do not cover. All listeners sit on the document,
// because HTMX replaces parts of the page.

const byId = (id) => document.getElementById(id);

/* Filter form. Everything outside of the form changes its fields and lets the
   form send them, so the form always holds the whole state. */

function applyFields(fields) {
  const form = byId("filters");
  for (const [name, value] of Object.entries(fields)) form.elements[name].value = value;
  htmx.trigger(form, "change");
}

// Returns false when the panel has no box for the value.
function removeFilter({ removeName, removeValue }) {
  const box = [...byId("filters").querySelectorAll("input[type=checkbox]")].find(
    (input) => input.name === removeName && input.value === removeValue,
  );
  if (!box) return false;
  box.checked = false;
  applyFields({});
  return true;
}

function resetFilters() {
  for (const box of byId("filters").querySelectorAll(".tile input, .set-menu input")) {
    box.checked = false;
  }
  applyFields({ q: "" });
}

document.addEventListener("click", (event) => {
  const setBox = byId("set-box");
  if (setBox?.open && !setBox.contains(event.target)) setBox.open = false;

  const target = event.target.closest("button, a");
  if (!target) return;
  const { sort, direction, view, removeName, reset, close } = target.dataset;

  if (target.id === "more-filters") {
    target.setAttribute("aria-expanded", String(target.getAttribute("aria-expanded") !== "true"));
  } else if (target.id === "to-filters") {
    scrollTo({ top: 0 });
  } else if (close !== undefined) {
    byId("window").close();
  } else if (sort) {
    applyFields({ sort, direction });
  } else if (view) {
    applyFields({ view });
  } else if (event.metaKey || event.ctrlKey || event.shiftKey) {
    // The links below also work on their own, for example in a new tab.
  } else if (removeName !== undefined) {
    if (removeFilter(target.dataset)) event.preventDefault();
  } else if (reset !== undefined) {
    resetFilters();
    event.preventDefault();
  }
});

document.addEventListener("change", (event) => {
  if (event.target.id !== "sort-select") return;
  const option = event.target.selectedOptions[0];
  applyFields({ sort: option.value, direction: option.dataset.direction });
});

document.addEventListener("keydown", (event) => {
  const setBox = byId("set-box");
  if (event.key === "Escape" && setBox?.open) {
    setBox.open = false;
    byId("set-summary").focus();
  }
});

/* Windows. HTMX puts their content into #modal: the dialog around it opens when
   there is some and closes when it is gone. */

document.addEventListener("DOMContentLoaded", () => {
  const dialog = byId("window");
  const content = byId("modal");

  new MutationObserver(() => {
    const filled = content.childElementCount > 0;
    if (filled && !dialog.open) dialog.showModal();
    if (!filled && dialog.open) dialog.close();
  }).observe(content, { childList: true });

  dialog.addEventListener("close", () => content.replaceChildren());

  // Close on a click outside, but not when a text selection only ends there.
  let pressedOutside = false;
  dialog.addEventListener("pointerdown", (event) => {
    pressedOutside = event.target === dialog;
  });
  dialog.addEventListener("click", (event) => {
    if (pressedOutside && event.target === dialog) dialog.close();
  });
});

/* The result bar stays on screen; the table head sticks right below it. */

function trackResultBar() {
  const bar = byId("result-bar");
  if (!bar) return;
  const root = document.documentElement;
  root.classList.toggle("scrolled", scrollY > 0 && bar.getBoundingClientRect().top <= 0);
  root.style.setProperty("--bar-height", `${bar.offsetHeight}px`);
}

document.addEventListener("DOMContentLoaded", trackResultBar);
document.addEventListener("htmx:afterSettle", trackResultBar);
addEventListener("scroll", trackResultBar, { passive: true });
addEventListener("resize", trackResultBar);

/* A card image that does not load: try the stored one, then leave the name.
   Error events do not bubble, so the listener has to capture them. */

document.addEventListener(
  "error",
  (event) => {
    const image = event.target;
    if (!(image instanceof HTMLImageElement)) return;
    const { stored } = image.dataset;
    if (stored && image.src !== stored) image.src = stored;
    else image.remove();
  },
  true,
);
