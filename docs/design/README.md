# Design docs (Stage 18)

These files are the source of truth for how the salon website looks and behaves visually. They were produced in the Stage 18 design pass (mockups on a claude.ai design canvas, which you cannot access).

How to use:
- Read only the file relevant to the current task (for example booking.md when working on the booking flow). Do not read all files every time.
- foundations.md applies to every frontend task.
- Build from these rules, not from pixel values seen in screenshots. Spacing, font sizes, radii and colours must come only from named tokens defined in foundations.md (no arbitrary numbers in components).
- Phone and desktop share the same markup and look; only sizes and placement differ. Desktop sizes come only from the "Desktop" values. Phone-only rules never apply on desktop.
- Product and behaviour decisions live in docs/DECISIONS.md, not here.
- Ukrainian specialist wording follows the salon setting (feminine by default); the design files show the feminine form. Russian always uses "мастер".

Files (added one by one):
- foundations.md: colours, themes, palettes, fonts, type scale, spacing, radii, glass, overlays
- components.md: buttons, fields, windows and sheets, capsule messages, status chips, cards, loading skeletons
- home.md: salon home page and the "All ..." pages
- booking.md: booking flow, payment, guest booking page
- account.md: login, registration, "Мої записи", profile
- system.md: error states, service pages (404, pause, demo, salon not found, server down, offline), emails
- assistant.md: AI assistant button and chat
