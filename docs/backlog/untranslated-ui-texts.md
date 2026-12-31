---
worth: yes
where: kardscm/locales
added: 2026-12-31
---
# 46 UI texts are still in English in ten locales

`de`, `es`, `fr`, `it`, `ja`, `ko`, `pl`, `pt`, `zh` and `zh-Hant` lack the same 46 keys of `[ui_strings]`, so the
English text is shown. They belong to the admin form and its banner, the edit button, the window that confirms
saved quantities, and the windows for a sync error and for an API change (`admin_*`, `edit_toggle_*`, `save_*`,
`schema_drift_*`, `sync_drift_*`, `sync_error_*`, plus `filter_extra_abilities` and `sync_field_exile`).

`factions.Neutral` and `diff_headers.removed_from_decks` are missing there too. `abilities.pincer` is as well, but it
belongs to `wrong-names-in-locales.md`.

`en` and `ru` are complete. The gap is older than the web UI redesign of 0.10.0, which translated its own texts.
