# Translations

English is complete. Hebrew and Arabic now have every string (a test fails if one is missing) but **are machine-style first drafts: have a native speaker review them before customers see them.** Right-to-left layout switches automatically.

To see what is still untranslated, call `untranslated("he")` or `untranslated("ar")` (exported from `frontend/src/i18n.tsx`). To add or fix text, edit the `he` / `ar` blocks in the same file.

Known gaps: PDFs print Hebrew and Arabic with an embedded font, but nobody who reads those languages has checked a real invoice, and the payment, upload, delivery-log and uptime strings have never been reviewed by a native speaker.
