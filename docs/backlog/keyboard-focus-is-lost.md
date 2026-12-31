---
worth: yes
where: kardscm/web/static/ui.js
added: 2026-12-31
---
# keyboard focus is lost when HTMX replaces the focused element

Two places in the web UI, both seen in a browser while checking the redesign:

- removing an active filter by its button in the result bar: the bar is swapped out of band, the button is gone,
  and focus moves to the page body, so the next Tab starts from the top of the page;
- the sync window: when the answer replaces its content, focus is on the page body. Esc still closes the window.

After removing a filter, focus could go to the next filter button, or to the reset link when it was the last one.
In the window it could go to the new title or the main button.

Mouse users see nothing. A keyboard or screen reader user has to walk through the page again each time.
