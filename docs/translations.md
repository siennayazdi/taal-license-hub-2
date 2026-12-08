# Translations

English is complete. Hebrew and Arabic cover the main screens and **are machine-style first drafts: have a native speaker review them before customers see them.** Anything missing falls back to English, so nothing shows as a blank or a raw key. Right-to-left layout switches automatically.

To see what is still untranslated, call `untranslated("he")` or `untranslated("ar")` (exported from `frontend/src/i18n.tsx`). To add or fix text, edit the `he` / `ar` blocks in the same file.

Known gaps: PDFs now print Hebrew and Arabic with an embedded font, but nobody who reads those languages has checked them, and the newer payment, upload, delivery-log and uptime strings are not reviewed either.
