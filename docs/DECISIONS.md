# Architectural Decisions

Source of truth for why the system is shaped the way it is. Read the
section for the area you are changing before changing anything structural
(tenancy, data-model shape, payment, notification or assistant
abstractions). If a decision here changes, update this file in the same
change: rewrite the rule in place, do not append a "superseded" note (git
history keeps the old wording).

How this file is organised:

- **By topic, not by stage.** Each rule lives in exactly one section.
- **Decisions, not implementation history.** Test counts, mutation runs,
  sub-step order and manual-check logs are not kept here; the code and its
  tests are the record of what was built. A short reason is kept wherever
  forgetting it would let someone re-break the thing.
- **Open work lives in "Open items register"**, grouped by when it is due.
  A topic section mentions an open item only when the rule cannot be read
  without it.
- **Presentation constants** (pixels, colours, animation timings, exact UI
  copy beyond the few texts recorded here) are not kept here. Until the
  frontend implements them they are documented in `docs/design/`; once
  implemented, code and tests are the source of truth and `docs/design/` is
  updated to match the code.

The full history up to 10.11.2026 is kept outside the repo.

---

## Stage order

Built one stage at a time, in this order. Do not implement ahead of the
current stage.

0. Scaffolding ✓
1. Backend architecture → `docs/ARCHITECTURE.md` ✓
2. Domain models and migrations ✓
3. Auth, roles, tenant isolation, guest identity ✓ (revised by 3-R ✓)
4. Catalog (categories, services) ✓
5. Specialists ✓
6. Availability engine ✓
7. Booking core ✓
8. Payments ✓
9. Celery and notifications (email and channel abstraction) ✓
10. Second notification channel: DEFERRED (see "Notifications")
11. Reviews ✓
11.5. Content localization ✓ (numbered 11.5 so no `Stage N` reference
    had to change)
12. Frontend skeleton: API client, auth ✓ (design system deferred)
13. Frontend catalog, specialists, reviews ✓
14. Frontend booking flow and payment ✓
15. Frontend customer account and guest token management ✓ (20.10.2026)
16. AI assistant backend ✓ (27.10.2026)
17. AI assistant frontend widget ✓ (10.11.2026)
18. Languages and design foundation ✓ (14.12.2026): design system on
    variables (colours, fonts, button shape, light/dark); translation
    mechanism for the four languages (next-intl), language prefix in the
    address, redirects, the switching mechanism and browser detection (the
    switcher UI is Stage 20's); the frontend's shared formatting helpers
    moved into translation files; price, date and plural formatting per
    language; backend: `ka` and `ru`, per-salon enabled languages and main
    language, the completeness check, main-language fallback, translatable
    `Service.description`, the account holder's language.
19. Salon content backend (scope decided 14.12.2026): one shared photo
    pipeline and file storage for the salon cover and logo, specialist
    photos, and gallery photos with their optional "before" photo, each
    with a focus point except the logo; `ServiceCategory.photo` removed; salon opening
    hours (content only); per-salon look settings; salon profile fields (contacts, translatable
    address, map coordinates, "how to find us" hint) and the translatable
    specialist role; gallery of works backend; the look fields in the salon
    info endpoint and a separate salon profile endpoint; the `.xlsx` salon
    import command; `bella-demo` moved to Batumi and loaded through the
    import with full look settings and photos, `seed_bella_demo` reduced to
    the demo reviews;
    Django admin safety fixes. Block D (salon contacts, address, map
    location, "how to find us" hint, opening hours and the specialist role,
    with their profile keys and assistant tools) closed 22.12.2026. Block E
    (gallery of works backend) closed 23.12.2026.
20. Salon site in the new design: salon home page and navigation; redesign
    of services, specialists, reviews, gallery, booking, customer cabinet and
    assistant widget; per-salon look settings applied everywhere; page-level
    items deferred to the design pass; every page on translation files, a
    test against Cyrillic outside them, and as the last step of the stage,
    once the texts are final, AI-drafted `en`, `ka`, `ru` translations,
    the email texts included (all of them as per-language Python dicts,
    `ka`/`ru` formatting tables, removing the temporary English guard).
21. Owner dashboard, pilot minimum: staff login and dashboard shell, per-user
    dashboard language, appointments list, in-app notifications, time blocks
    with note, customer CSV export.
22. Pilot readiness: 0% deposit flow with booking rate limiting, manual salon
    pause, demo mode with per-salon assistant limit, BellaBeauty demo
    content (GEL, Georgian texts, FAQ in English), `REVIEW_REQUEST`
    dispatch, privacy policy page with the data retention period (and the
    translator question), one-page
    marketing site, "Assistant quality before launch" gate; at the end, the
    Georgian native-speaker review of platform texts, before the marketing
    site and the demo are shown to owners.
23. Productionization: server, domain and salon subdomains, email, photo
    storage in production, backups, payments off without a real provider,
    `NUM_PROXIES`, streaming-capable server, Redis persistence, hosting
    layout, safe demo commands in production, CI/CD, README.
24. Production-readiness audit (fresh session).
25. Pilot launch: accountant check, prices, onboarding the first salon
    through the import command, feedback loop with founding salons.

**After the pilot** (numbered later, order set by pilot feedback): calendar
and salon-created appointments; services, specialists and working hours in
the dashboard; customers, reviews, statistics; look editor, templates 2 and
3, block order, paid design adaptation; full marketing site with prices,
sign-up, subscription billing and the owners' sales assistant; Georgian
payment provider and the "before a real payment provider" gate; external
notification channel for salons; Ukrainian wave (Ukrainian demo salon,
per-salon WayForPay).

**Roadmap gap planning completed 13.11.2026:** business model, salon
onboarding, salon look, languages, marketing site and demo mode are recorded
in their topic sections, and the stage order above is the result.

**Design pass (13.11.2026):** Stage 18 builds the design system on variables
and the translation mechanism, so every later page is built on them and
reworked copy is written into translation files once. Stage 20 redesigns the
client-facing salon site (home page, `/services`, `/specialists`, reviews,
gallery, `/booking`, `/client`, the assistant widget) with the per-salon look
settings; the owner dashboard (Stage 21) and the one-page marketing site
(Stage 22) are built on the same design system. The page-level scope of
Stage 20 is decided when it starts, using the salon-site visual references.
Until their Stage 20 redesign, existing pages keep their current Tailwind
classes (decided 03.12.2026, see "Frontend: Design system") and their
Ukrainian copy in the code (decided 30.11.2026, see Localization).

**Later features** (after the product is complete, not in a numbered stage):

- **Voice input in the assistant widget** (removed from Stage 17 on
  08.11.2026: phones already offer keyboard dictation). Decisions kept: the
  customer presses a microphone, sees the recognised text and can edit it
  before sending; transcription goes through our backend (OpenAI) with the
  same assistant-enabled check and per-customer `safety_identifier` as the
  chat; a recon settles model, maximum length and size, limits per session,
  IP and salon, and cost; audio is never stored; the privacy policy must then
  say that OpenAI processes voice input.

---

## Open items register

Every open, deferred and gated item in one place, grouped by where it is
due. One line each; the topic section named in brackets holds the detail.
When an item is done, delete its line here and update its topic section.

### Stage 19 (salon content backend)

- Salon import command (block F): one `.xlsx` workbook per salon with its
  photos, stable keys, create or update, full model validation and the
  shared completeness check (`core/translation_completeness.py`) on
  everything it writes, assistant starters included (a starter with text in
  any language is saved only with text in the main and every enabled
  language), plan-only without `--yes`, deactivation of missing rows
  (decided 14.12.2026, details 23.12.2026). [Salon onboarding, Localization]
- Block F sub-steps, in this order (decided 23.12.2026):
  - F1: slot and duration DB checks (done 23.12.2026).
  - F2: import keys (done 23.12.2026).
  - F2b: `reset_bella_demo` with an optional `--keep-account` (done
    23.12.2026).
  - F3: currency stored on the appointment (done 23.12.2026).
  - F4: specialist lock and re-check in booking (done 23.12.2026; see
    "Booking", "Creation").
  - F5: dependencies and the safe workbook reader (done 24.12.2026).
  - F6: the Salon sheet (done 24.12.2026).
  - F7a: OpeningHours, Categories, Services, Specialists, WorkingHours and
    the references between them (done 24.12.2026).
  - F7b: Gallery, FAQ and the assistant starters' own sheet (done
    24.12.2026).
  - F7c: the `#` marker of the explanation row, one error per merge, the
    focus warning for the cover and the specialist photo, and the hint about
    invisible characters (done 24.12.2026; see "Format", "Cell values",
    "Focus points", "Invisible characters").
  - F8, split in two (decided 24.12.2026):
    - F8a: a salon name with a different name per language, the
      Instructions sheet, and the warnings about FAQ letters and about two
      specialists with one name (done 24.12.2026; see "Salon sheet",
      "Sheets", "Content sheets", "Item sheets").
    - F8b: the command that writes the template (done 24.12.2026; see
      "Template").
  - F9: photo checks (done 24.12.2026; see "Photo checks").
  - F10: the shared rule for whether a period fits a specialist's working
    hours (done 24.12.2026; see "Scheduling", "Does a period fit the working
    hours").
  - F10b: the rule "specialist working hours must fit inside the salon's
    opening hours", for the import and Django admin (done 25.12.2026; see
    "Scheduling", "Specialist hours inside the opening hours").
  - F11: the booking conflict check, with the rule of F10. A booking during
    the specialist's time off is only a warning, as already outside before
    the import, since the import never changes time off (decided 24.12.2026).
  - F12: the plan and the command, read-only. The plan prints the final
    contact and map links that would be stored, so that the operator can open
    them before `--yes`: no format check can catch a mistyped but valid
    account name (decided 24.12.2026). It also prints the warnings of the
    sheets and photos (see "Item sheets", "Hours", "Content sheets", "Photo
    checks"), and the clearer photo name errors in place of the sheets' own. It groups the
    errors that one wrong `enabled_languages` cell causes: a forgotten
    language gives one error per filled cell of that language, about 75 in a
    large workbook (decided 24.12.2026). In the same way it groups the errors
    that one wrong day in OpeningHours causes: `10:00-13:00` typed instead of
    `10:00-23:00` gives one error per specialist who works later that day
    (decided 25.12.2026).
  - F12b: a new `Specialist.ordering`, set from the row position, so that the
    order of the sheet is the order on the site (decided 24.12.2026). The
    `Meta` change needs its own approval first. [Salon onboarding,
    Specialists]
  - F13: write rows.
  - F14: write photos. `set_photo` must accept a finished `ProcessedPhoto`:
    today it processes the source itself, and the import has already done
    that before its transaction (see "Photos before the transaction"; decided
    24.12.2026). `set_photo` writes the file to storage while it holds
    the row lock; for a specialist photo that is the row booking locks, so
    decide whether the write can move out of the lock (added 23.12.2026).
    [Salon look, Booking]
  - F15: concurrency tests. Also measure how long bookings wait while an
    import holds the specialist locks, and decide whether that wait needs a
    timeout (decided 23.12.2026; there is none now). Include two side
    effects of the wait: `now` is read before it, so a long wait shortens
    the 15-minute payment hold, and an account booking keeps its Account row
    locked meanwhile, so a password or email change waits too (added
    23.12.2026). [Booking]
  - F16: demo workbook and photos. Its specialist hours must fit its opening
    hours (added 25.12.2026). The hours of the seed do not fit the opening
    hours the demo salon has in the dev database (Monday to Friday
    10:00-20:00, Saturday 11:00-20:00, Sunday closed). Eight rows are
    outside: Anna Monday to Friday 9:00-18:00 (five rows), Mariia Saturday
    10:00-15:00, Iryna Wednesday 9:00-13:00, Sofiia Saturday 9:00-14:00.
  - F17: shrink the seed and close the docs.
- The import refuses a change of specialist working hours (a weekday
  changed to "off" included) that would leave existing bookings outside
  working time, and reports which bookings are affected (decided 13.11.2026;
  the full resolution flow comes after the pilot); it also refuses an active
  specialist's hours outside the salon's opening hours, overlapping or touching
  intervals of one specialist on one day (the dashboard write API checks overlaps too,
  after the pilot), and deactivating a specialist with future bookings
  (decided 14.12.2026). [Salon onboarding,
  Business rules, Scheduling]
- In block F (the import): the import requires the salon's opening hours,
  since it validates specialist hours against them (decided 19.12.2026).
  [Salon onboarding, Scheduling]
- In block F (the import): removing a client's photo on request must be
  quick, since the only way is to remove its row and re-import (added
  22.12.2026). [Django admin, Salon onboarding]
- `bella-demo` loaded through the import from a demo workbook in the repo
  (fictional data, free-licence or generated photos) with full look
  settings and photos, as a Batumi salon; `seed_bella_demo` reduced to the
  demo reviews with their customers and completed appointments (decided
  14.12.2026, details 23.12.2026). In F16, confirm from an official source
  the UK number range reserved for fiction that the demo phone uses. [Demo
  salon]

### Stage 20 (salon site in the new design)

- Every Stage 20 page written on translation files from the start; at the
  end of the stage a test fails if Cyrillic appears in frontend source
  outside translation files; then the `en`, `ka`, `ru` translations are
  AI-drafted from the final texts (decided 30.11.2026), into
  `frontend/messages/{en,ka,ru}.json` with a missing-key test, which removes
  the guard that gives those languages the Ukrainian messages
  (`src/i18n/request.ts`). [Localization]
- Rating number in the page language (decided 03.12.2026): `toFixed(1)`
  prints "4.9" in every language, the design shows "4,9" (SpecialistCard,
  the assistant card). [Frontend: site language]
- Check the booking calendar's time buttons and other tight places in
  English (decided 03.12.2026): "2:30 PM" is wider than "14:30".
  [Localization]
- Email texts in that same translation step (moved from Stage 18 step 7,
  decided 01.12.2026): the account emails (verification, password reset,
  email change, password changed) as per-language dicts chosen by
  `Account.language`; `ka` and `ru` texts for every email; the `ka` and `ru`
  formatting tables in `core/formatting.py`; a test that fails if any
  language is missing a key, for every email dict and formatting table;
  then removing the temporary English guard. Until then the account emails
  stay Ukrainian (salon name resolved for `uk` with the main-language
  fallback) and `Account.language` is stored but not used for them; booking
  emails and reminders already use it. [Notifications, Localization,
  Identity]
- Email links in that same translation step (decided 02.12.2026): every
  link in an email carries the recipient's email language as its address
  prefix. Until then the links have no prefix and the redirect sends them to
  the remembered choice or the browser language, not the recipient's.
  [Notifications, Frontend: site language]
- Language switcher in the header (decided 03.12.2026: Stage 18 step 9
  built only the mechanism, `switchLanguage`, with no UI): shown per
  `docs/design/home.md`, listing the salon's enabled languages, which the
  client does not have yet. Whether it shows on the booking steps decides
  whether typed guest contacts can be lost: the switch is a full page load.
  Then the real-browser check that the manage, pay and reset-password pages
  still find their token after a switch. [Frontend: site language]
- Salon home page (today "Сторінка салону в розробці."). [Frontend]
- An "About the salon" block on the home page for `Salon.about`, above "how
  to find us", hidden when the text is empty (decided 24.12.2026). [Salon
  look]
- Site navigation: nothing links to `/specialists` or `/services`. [Frontend]
- Per-salon look settings applied on every page of the pilot template.
  [Salon look]
- Gallery of works page: photo grid, large view on tap, filters by category
  and specialist, linked works shown on specialist pages; add "Роботи" to the
  assistant widget allowlist. [Salon look]
- Navigation links ("← Профіль", "← Вхід") reworked into something minimal.
- Booking step 3: "Далі →" has no upper bound; needs `max_advance_days` in the
  salon info endpoint (a contract change with its own test). Also revisit the
  full-page reload when paging windows. [Booking UI]
- Booking step 4 shows price and deposit before "Підтвердити запис"; the
  deposit comes from the backend, same code as booking creation, never
  computed in the frontend. Built with the Stage 22 0% flow in mind.
  [Booking UI]
- Slot-taken window on step 4 (decided 16.11.2026): replace the current
  return to step 3 with `notice=slot_taken` (`ContactInfoForm.tsx` and its
  tests) with the window described in Booking flow. [Booking]
- Endpoint for the nearest free time of a service, returned per specialist
  and overall; used in the expanded service row on the home page and on the
  master step (decided 14.11.2026). Until it exists, the home-page service
  row shows only the booking button and the master step shows no time.
  [Booking]
- Appointment reminder choice field ("За день" | "Не нагадувати", decided
  23.11.2026); the reminder sweep respects it. [Booking, Notifications]
- Appointment "comment for the salon" field, up to 300 characters; the owner
  dashboard shows it (Stage 21); never shown to the assistant (decided
  17.11.2026). [Booking]
- Remaining amount to pay in the salon and the free-cancellation deadline
  shown on step 4 before the booking exists. [Booking, Payments]
- `/login` for an already authenticated user renders the form, which looks
  like a logout; consider redirecting (option E). [Auth: session]
- Where logout goes (today plain `/login`). [Auth: session]
- Login notice ("Пароль змінено...") pops in after hydration; consider reading
  it server-side together with option E. [Auth: session]
- Remove the repeat-password field from `/register` (and its error)
  (decided 15.11.2026).
- Verification banner goes below the shared header, design-system width.
- Assistant widget visual design: built neutral; styled tooltip for desktop
  header buttons if wanted. [Assistant widget]
- Assistant widget texts into the translation files with the widget
  redesign (decided 03.12.2026): the status lines ("Дивлюся послуги…",
  "Перевіряю вільний час…", "Дивлюся інформацію про майстрів…", "Шукаю
  відповідь…", "Уточнюю деталі салону…", "Готую пропозицію…"), the hidden
  "Асистентка пише…" and the rest of the widget's own UI text. They are
  widget UI, not assistant replies, so they follow the site language once
  the translations at the end of Stage 20 are in; until then they stay
  Ukrainian. [Assistant widget, Localization]
- Desktop design of the assistant hint bubble. [Assistant]
- Guest manage page: a banner "create an account with this email to see all
  your bookings in one place" (verifying that email links the old guest
  bookings automatically). [Frontend: guest manage page]
- Self-service account deletion from the profile (decided 15.11.2026):
  confirm with password; if there are future bookings, the customer must
  cancel them first ('Спершу скасуйте записи'); personal data is anonymised,
  not deleted, because Customer, Appointment, Payment and Review are
  PROTECT-linked. [Salon / Accounts]
- Adding name and phone from the profile when no Customer is linked yet:
  create and link a Customer instead of answering 404
  (`PATCH auth/me/customer/`). [Accounts]
- Store the pending new email so `me` can show "Очікує підтвердження: …"
  (email change is a stateless token today). [Accounts]
- Return whether a booking has a review, and the review itself, in
  `GET appointments/mine/` and in the guest booking detail, so "Ваш відгук"
  can be shown and "Залишити відгук" hidden. [Reviews]
- HTML email templates (multipart, card, button, heading font) instead of
  plain text. [Notifications]
- Email text changes (decided 17.11.2026): "Переглянути запис", "Оплатити"
  and "Записатися знову" buttons, the cabinet line removed, and the
  specialist label per the salon's specialist wording (decided 28.11.2026).
  Moved here from Stage 18 (03.12.2026): the buttons need the HTML emails.
  The specialist wording is `Salon.specialist_wording` (see "Salon look").
  [Notifications]
- Theme toggle (decided 03.12.2026: Stage 18 builds only the mechanism):
  its look and place are designed and built here. [Frontend: Design system]
- The exception list of the "no hardcoded colours or arbitrary sizes in
  the frontend source" test is empty at the end of the stage (decided 03.12.2026).
  [Frontend: Design system]
- Cabinet pay route for account bookings: opens the bank payment directly,
  login first if needed, the same error screens as "Мої записи"; the
  `BOOKING_CREATED` and `PAYMENT_FAILED` account links point to it (decided
  17.11.2026). [Payments]
- `todayIsoDate()` in booking step 3 uses the UTC date, not the salon's (in
  Batumi, UTC+4, it shows yesterday between 00:00 and 04:00).
- Review dates (`ReviewsList`) have no `timeZone`, so they can shift a day.
- `apiRequest` throws a raw `SyntaxError` on an empty or non-JSON error body.
- `/booking/pay` redesign: the client-side push from the booking form to
  `/booking/pay` shows the dev-only React error "Encountered a script tag
  while rendering React component" (since 11.11.2026; nothing is broken: the
  pay token is in sessionStorage before the push). Render
  `FragmentTokenScript` only into the server HTML, so a client-side
  navigation does not recreate it. [Booking flow, Guest token]
- Palette set revisited, to be settled before the Stage 20 pages are built
  on the tokens (postponed 03.12.2026: the Stage 18 code is built with the
  current colour roles): the five palettes are too similar (same light warm
  bg + dark muted accent). Explore more distinct palettes and a secondary
  colour role for large areas (60-30-10: bg / secondary / accent). If a
  secondary role is added later, it is one new token in every palette and
  one more entry in the completeness and contrast tests; components are not
  affected. Palette values are tokens, so changing them later does not touch
  components. [Frontend: Design system, Salon look]
- Consider a thin scrollbar in palette colours (`scrollbar-width`,
  `scrollbar-color`), decided with the page designs; not so thin it is hard
  to grab (decided 13.12.2026). [Frontend: Design system]
- The chat error card's backdrop brightness .93 (`docs/design/components.md`
  § "Cards and banners") becomes a token with the chat redesign; it is not
  one of the Stage 18 levels (decided 13.12.2026). [Frontend: Design system]
- Glass checked on the first real pages (decided 14.12.2026): glass-window,
  glass-float (including its border in dark) and the overlay compared with
  the mockups by eye, light and dark; adjust the `globals.css` values if
  needed. [Frontend: Design system]
- Georgian uppercase headings (decided 14.12.2026): with real Georgian
  headings, check Chrome's support for Georgian `text-transform: uppercase`;
  if still missing, decide between accepting lowercase Mkhedruli in Chrome
  and Firefox and converting the text itself. [Frontend: Design system]
- On-page map (added 14.12.2026): an embedded map plus one "open in maps"
  button (decided 19.12.2026, see "Contacts and specialists on the site");
  still open is which map is embedded: a Google embed needs an API key and
  sets cookies, which affects the privacy policy; an OpenStreetMap-based
  map needs neither. [Salon look]
- Where "open now" is computed from the salon's opening hours (added
  14.12.2026; the profile endpoint has no time zone key, decided
  19.12.2026). [Scheduling]
- Whether booking step 2 shows the specialist role: the availability
  specialists endpoint does not return it in Stage 19 (decided
  19.12.2026). [Salon look, Booking UI]
- Customer phone inputs (booking, account): a country-code picker, and
  whether customer phones also move to E.164 with `phonenumbers`
  validation like the salon contacts, existing data included (added
  19.12.2026). [Salon look, Accounts]
- The home page must look complete in all four combinations of cover and
  headline: both, only one of them, or neither (decided 23.12.2026). How it
  looks without a cover is still to be designed. [Salon look]
- Whether photos use Next.js image optimisation (remote patterns) (added
  14.12.2026). [Salon onboarding]
- No endpoint exposes the specialist photo's focus point yet
  (`photo_focus_x`, `photo_focus_y`); the specialist pages need it to crop
  around the face. [Salon onboarding, Specialists]
- Where customer replies to booking and reminder emails go: `Reply-To` set
  to the salon's `contact_email`, or a clear "do not reply, contact us via
  ..." line in the email (added 14.12.2026). [Notifications]
- Whether a specialist's page shows her works when `show_gallery` is off
  (added 22.12.2026). [Salon look]
- How the page knows that a specialist has works (the design shows them only
  when there is at least one): a request per specialist, or a new field in
  the specialist API (added 22.12.2026). [Salon look, Specialists]
- Loading more works on the "Роботи" page: not designed (added 22.12.2026).
  [Salon look]
- The empty result when the category and specialist filters together match no
  work: not designed (added 22.12.2026). [Salon look]
- The before/after slider when the two photos have different proportions; the
  API returns no width or height (added 22.12.2026). [Salon look]
- The work viewer's booking action: `docs/design/booking.md` (line 6) has a
  time button that goes straight to confirmation, `docs/design/home.md`
  (line 41) only "Записатися на цю послугу" (added 22.12.2026). [Salon look,
  Booking UI]
- Whether `GET reviews/` keeps returning the names of inactive specialists:
  it does today, while the gallery hides them (added 22.12.2026). [Reviews]

#### Frontend error handling (found 17.11.2026, fix with the Stage 20 redesign at the latest)

- `/register` can show raw English backend messages ("Request failed.", "An
  unexpected error occurred.", the `unique_violation` text) for a 400 without
  field details and for a 500. [Frontend]
- Messages that blame the user's internet for server failures: guest manage
  cancel shows "Перевірте інтернет..." for 5xx; dashboard Pay shows "Сервіс
  оплати тимчасово не відповідає" for 401/403/500. [Frontend]
- `/verify-email` shows "Посилання недійсне або застаріле." for any failure,
  including network, 429 and 500. [Frontend]
- `/reset-password` link check treats 429, 500 and network errors as a valid
  link; the problem only appears on submit. [Frontend]
- `/booking/pay` shows "Посилання недійсне або застаріле." for any detail-load
  failure, including 5xx and network. [Frontend]
- No app-level `error.tsx` or root `not-found.tsx`: a failed server-rendered
  fetch shows the default English Next.js error page, and `notFound()` outside
  `/specialists/[id]` shows the default English 404. [Frontend]

### Stage 21 (owner dashboard, pilot minimum)

- Salon owner dashboard: staff login and shell, appointments list, in-app
  notifications, time blocks with note. [Salon onboarding]
- Time blocks reuse the specialist lock that booking and the salon import
  take (decided 23.12.2026). [Booking]
- Setting `is_active=false` on a specialist through `PATCH` or the Django
  admin skips the future-bookings check that `DELETE` makes (409). Close
  it in this stage (decided 23.12.2026). Also there: `PATCH` saves the whole
  specialist from an object loaded earlier and takes no lock, so one that
  overlaps a `DELETE` can set `is_active` back to true (added 23.12.2026).
  [Specialists]
- Setting `is_active=true` through the staff API (`PATCH`) must check that
  the specialist's hours lie inside the salon's opening hours, with the rule
  Django admin uses. Until then the API can reactivate a specialist whose
  hours are outside (decided 25.12.2026). [Scheduling, Specialists]
- Staff dashboard language, chosen per user. [Localization]
- Customer-base CSV export, a download in the owner dashboard: only the
  salon's own owner, only that salon's data, two-salon isolation tests.
  [Business model]
- May a salon admin book or pay as a customer? If "no", the role check goes
  into both `POST appointments/` and `POST appointments/<id>/pay/`. [Booking]
- The `/client` layout does not check the role, so an admin Account can reach
  client pages.

### Stage 22 (pilot readiness)

- 0% deposit flow (decided: no payment step, booking confirmed at once, no
  slot hold). Its emails (decided 17.11.2026, see "Notifications"):
  `BOOKING_CONFIRMED` sent at creation, with no deposit line, the full price
  as "Оплата при візиті" and the no-deposit sentence; `BOOKING_CREATED`,
  `PAYMENT_FAILED`, `BOOKING_EXPIRED` and the refund email not sent.
  [Business model, Notifications]
- The default of `Salon.deposit_percentage` changes from 20 to 0 together
  with that flow, not before: until then a booking at 0% still waits for a
  payment. No real salon is imported before it (decided 24.12.2026).
  [Business rules, Salon onboarding]
- Two `Salon` rules that only the import checks today, so Django admin still
  accepts the wrong values: `deposit_percentage` 0-100 and a `slug` that can
  be a subdomain (`salon_slug_validator`; `Bella_Spa` or `www` gives a site
  that never opens). Both need a model change and a migration, so approval
  first (the slug added 24.12.2026). [Money, Salon onboarding, Routing and
  hosts]
- Rate limiting on booking creation (guest and account): with 0% a booking is
  confirmed at once with no hold, so without a limit a bot can fill a
  salon's calendar. [Booking]
- `hold_expires_at` in the guest pay/detail response for the hold line on
  the payment page. [Payments]
- Manual salon pause flag (late payment, see Business model).
- Demo mode: the last booking step creates nothing in a demo salon,
  customer accounts are off (no email sent); the assistant's daily limit per
  salon (small for the demo). [Demo salon, Business model]
- Pause and demo flags in the salon info endpoint for the pause page (503),
  the hidden booking buttons in "Мої записи", and the demo plate, hidden
  login and last step. [Salon]
- The assistant is off while the salon is paused (widget loader and chat
  endpoints). [Assistant, Business model]
- BellaBeauty demo content (its city and time zone move in Stage 19; decided
  23.12.2026): GEL prices, content in Georgian and every language the
  marketing site offers, real SalonHub business contacts instead of the
  fictional number, and a visible notice that this is a SalonHub demo, with
  a way to contact SalonHub. [Marketing site, Demo salon]
- BellaBeauty FAQ in English (FAQ is English-only), with more items (salon
  content, not code). [Demo salon, Localization]
- `REVIEW_REQUEST` is never dispatched: the message text exists, but the
  `CONFIRMED -> COMPLETED` sweep sends nothing. Its star links open the
  review page with the rating preselected and never write; the review is
  saved only after "Надіслати". [Notifications]
- Data retention and deletion of a salon: a command that deletes one salon
  with all its data and photo files, for a salon that asks for it, one that
  left or stayed paused long ago, or one created by mistake. Without `--yes`
  it only shows what would be deleted. To decide: exporting the customer
  base first; the retention period before deletion (the privacy policy
  states it); what happens to backups; whether anything must be kept by law
  (extended 23.12.2026). [Business model, Identity]
- Privacy policy page: one policy per salon from a template filled with the
  salon's data; the salon is the controller, SalonHub the processor
  (decided 15.11.2026). It must mention the `safety_identifier` sent to OpenAI,
  and it lists every cookie (including `site_language`, the marker
  `site_language_pending` and `site_theme`, decided 03.12.2026).
  The chat's ⓘ popover links to `/privacy` (404 until then).
  The assistant is not enabled for real customers without it. [Assistant]
- Whether legal texts (privacy policy) need a professional translator.
  [Localization]
- Lawyer check whether the AI greeting plus the ⓘ popover is enough AI
  disclosure. [Assistant, Legal]
- Gate "Assistant quality before launch": model and reasoning effort (today
  `gpt-6-luna`, `low`; try `medium`), budget per salon, and whether to give
  the model a whole-salon snapshot instead of tools only (size, cost with
  caching, latency, cap for large salons, two-salon test). Recheck the live
  issues: narrow reading of data ("майстрині не працюють" when only one
  specialist is off, missed nail design in a bio), overall tone, "any" with
  one specialist, "Ви працюєте в неділю?", "after 17". On 22.12.2026 the
  question "do you work on Sunday" (salon closed that day) got the nearest
  open day in only 2 of 4 live chats, although the instructions ask for it;
  the other answers were correct but only offered to tell the hours. Include
  this question in the pre-launch evaluation set. Includes the manual
  review of 10-15 real questions in each of the four languages (Georgian,
  Russian, English, Ukrainian) required before the assistant is enabled for
  real customers, and a live check of names in another language (decided
  30.11.2026): a salon whose names are only in Georgian, asked in Ukrainian,
  Russian and English, keeps each original service and category name with an
  explanation in the reply language and writes specialist names in the
  reply's alphabet. [Assistant]
- One-page marketing site on the apex domain, content and contact channels
  as decided (no prices, sign-up or payment). [Marketing site]
- On the apex (no salon) `AuthProvider` still calls `auth/me/` with an
  empty slug (`salons//auth/me/`, a 404 the browser blocks by CORS), since
  18.09.2026: the marketing site's layout mounts no salon-only provider
  without a salon. Nine more client files fall back to an empty slug with
  `?? ""` and send a request only on a user action on the apex:
  `client/page.tsx`, `VerificationBanner.tsx`, `EditProfileField.tsx`,
  `ChangeEmailForm.tsx`, `ChangePasswordForm.tsx`, `ForgotPasswordForm.tsx`,
  `login/page.tsx`, `register/page.tsx`, `switchLanguage.ts`. The apex
  origin is deliberately not in the backend's CORS allowlist.
  [Frontend: routing and hosts]
- At the end of the stage, before the marketing site and the demo are shown
  to owners: Georgian platform texts reviewed by a native speaker.
  [Localization]

### Stage 23 (productionization)

- Turn off the DRF browsable API in production (JSON only). Found in Stage
  18 sub-step 3a: it renders FK dropdowns through `__str__` for logged-in
  staff on write forms. [Frontend: API client]

- Check that `/dev/tokens` gives a 404 in the first production build
  (decided 13.12.2026). [Frontend: Design system]

- Security requirement (decided 13.11.2026): in production without a real
  payment provider, the payment endpoints and the payment webhook are off,
  and the server refuses to start with `MockPaymentProvider` (its webhook
  accepts any signature). [Payments]
- A safe way to load the demo salon on the production server: the salon
  import of the demo workbook, the reduced `seed_bella_demo` (demo reviews)
  and `reset_bella_demo`, for the demo salon only. [Demo salon]
- Photo storage in production. The storage or proxy that serves the photos
  must send `Content-Type` `image/webp` for photos and `image/png` for logos,
  `X-Content-Type-Options: nosniff`, and never `Content-Disposition:
  attachment`. Still to be decided: `Cache-Control` (a long lifetime is
  faster, but a photo removed at a client's request could stay in caches)
  (added 23.12.2026). [Salon onboarding]
- Keep Pillow updated: it parses untrusted files (added 14.12.2026).
  [Salon onboarding]
- Lock every Python package version for production, indirect ones included:
  only direct dependencies are pinned, so a rebuild can change the others (it
  moved four on 23.12.2026) (added 24.12.2026). [Dependency pins]
- Where salon import folders live on the server (added 14.12.2026).
  [Salon onboarding]
- `NUM_PROXIES` / `X-Forwarded-For`: spoofable while unset; affects every
  IP-keyed throttle and the assistant's `safety_identifier`. [Security]
- `auth/refresh` has no throttle. [Auth: session]
- `salon_id` guard on the registration verification token (the email-change
  token already has one). [Auth]
- Production hosting layout: same hostname for API and each tenant frontend,
  or a separate API host; a shared API host makes salon A's cookie answer 401
  on salon B's public endpoints; CORS origins for production. [Hosting]
- With the hosting layout (decided 11.12.2026): the reverse proxy passes the
  original `Host` and accepts only the apex and `*.<platform domain>`;
  `X-Forwarded-Host` stays untrusted unless the reverse proxy always
  replaces it and Next is reachable only through it; decide whether the
  `<label>.localhost` rule is limited to development or covered by that
  host allowlist; the frontend and backend platform domain values must
  match (a manual check today). [Frontend: Routing and hosts]
- Streaming-capable production server (threaded workers, no proxy
  buffering); Redis persistence decision (snapshots could hold conversation
  text). [Assistant]
- Finite `EMAIL_TIMEOUT` (sends run inside the `Notification` row lock).
  [Notifications]
- Notification retry loop integration test with a real broker.
  [Notifications]
- CSP: there is none today. When one is added, the token-moving inline
  scripts on the manage, pay and reset-password pages need the nonce (or a
  hash), like Next's own inline scripts (see "Booking > Guest token").
  [Frontend]
- Log `assistant_busy` so the ASGI trigger can be seen. [Assistant]
- Error monitoring and alerting in production (server errors reported to us
  automatically). [Ops]
- Measure whether the proxy's per-page-view lookup of the salon's languages
  needs caching. [Frontend: site language]
- CI must mount the repository's `shared/` folder at `/shared` for both the
  backend and the frontend test suites (the price format cases,
  `palettes.json`, `salon_look.json`): without it the drift and identity
  tests fail. The production images do not need it (see "Salon look",
  "Allowlists"). [Localization, Salon look]
- Once the site is deployed, repeat the email-link check in Firefox and in
  Safari on a phone: the five links with a `#` token (manage, pay,
  reset-password, verify-email, confirm-email-change) opened without a
  language prefix must redirect to the prefixed page and keep the token
  (checked only in Chrome, 02.12.2026). [Frontend: site language, Guest
  token]
- Run an offline `next build` under Turbopack to see whether a failed font
  fetch breaks the build, then choose between `next/font/google` and
  `next/font/local` for production (decided 11.12.2026). [Frontend: Design
  system]
- If a shared cache (CDN) is ever put in front of HTML pages, it must not
  share a page across different `site_theme` cookie values (decided 06.12.2026). [Frontend: Design system]

### Stage 24 (production-readiness audit)

- Malformed input that still answers 500 (added 22.12.2026). [Catalog API,
  Specialists, Scheduling, Booking, Identity, Django admin, Payments,
  Assistant]
  - Public: the first and last possible dates (`0001-01-01`, `9999-12-31`)
    in both availability endpoints; the assistant's `check_availability`
    raises on them too.
  - Public: a codec that is not a text encoding as the `charset` of the
    Content-Type header (`hex`, `rot13`).
  - A lone surrogate (`"\ud800"`) in the `language` and `source` fields.
  - Staff write API: a NUL character or a lone surrogate in a translated
    text; a `duration_minutes` too large for the DB column.
  - Django admin: a NUL in a list filter (`?role__exact=%00`).
  - Django admin change forms: a number, a string or a list instead of an
    object in the `name` of `ServiceCategory`, `Service`, `Specialist` or
    `Salon` (found 23.12.2026). The shape error is found, but showing the
    page again calls `__str__`, which reads the name as an object. The other
    per-language fields and the add forms show the error correctly.
  - Payment webhook body: deeply nested JSON and numbers of more than 4300
    digits.

### Stage 25 (pilot launch)

- Before the first paid salon: check with a Georgian accountant how the
  platform receives payments (Georgian individual entrepreneur, Ukrainian
  salons paying abroad). [Business model]
- Actual subscription prices per country, set after talking to salon
  owners. [Business model]
- How long the founding price stays fixed (decided after talking to salons),
  and whether future paid add-ons are included in it. [Business model]

### After the pilot (numbered later, order set by pilot feedback)

- Full salon-created appointments (with a customer). [Salon onboarding]
- Staff `TimeOff`/`WorkingHours` changes that conflict with a booked slot:
  detection and resolution flow (rebook another specialist, rebook later, or
  cancel with full refund). Also revisit the Stage 5 rule that refuses to
  deactivate a specialist with future appointments (409). [Business rules]
- Salon closure/holiday model (until then, time blocks per specialist stand
  in); then the buffer rule becomes "fits before the earlier of shift end and
  salon close". [Scheduling]
- `no_show` cards: no badge, no money line today. [Client dashboard]
- Blocker provenance: the engine flattens all blocking sources, so a calendar
  that must explain why a slot is unavailable reads the rows directly.
  [Scheduling]
- Specialist experience as a structured field; lean toward a career-start
  date over a stored number of years. [Specialists]
- Lost update: saving salon settings must detect that the record changed
  since the form was opened. [Salon]
- Guest `Customer.email` is stored as typed (case-sensitive uniqueness):
  normalize at write time plus a data migration that checks collisions first;
  any constraint change needs approval. [Identity]
- Verification and password-reset emails bypass the `Notification` journal
  (`accounts/tasks.py` uses `send_mail`); route them through it so the admin
  notifications screen is complete. [Notifications]
- After a password and email change by someone else, staff have no tool to
  restore the account. [Auth]
- Merging two Customers when an email change hits an address already used.
  [Identity]
- Owner analytics dashboard for assistant counters; decide which appointment
  statuses count as "bookings after a conversation". [Assistant]
- Opt-in sharing of a conversation with the salon (explicit consent,
  retention, deletion), with the salon admin UI. [Assistant]
- Starter FAQ template (health, payment, cancellation, preparation) that a
  new salon owner edits. [Assistant]
- Hold countdown on the client dashboard (no hold at 0%).
- Idea, not decided: the assistant's grammatical gender per salon. [Assistant]
- Templates 2 and 3; order of blocks on the home page. [Salon look]
- Owner look editor in the dashboard. [Salon look]
- Owner crop tool in the dashboard that sets a photo's focus point (zoom
  only if the pilot shows a need) (added 14.12.2026). [Salon onboarding]
- Manual order of the gallery (added 14.12.2026). [Salon look]
- Category photos, if a later template uses them (added 14.12.2026).
  [Salon look]
- Paid design-adaptation service: price and scope. [Salon look]
- Full marketing site with prices, sign-up and subscription payment.
  [Marketing site]
- Testimonials from founding salons on the marketing site. [Marketing site]
- Assistant on the marketing site answering salon owners' questions about
  SalonHub, built with the full marketing site. [Marketing site]
- External notification channel for salons (today the salon gets no email
  about bookings, cancellations, expiries or late refunds): decided after
  the pilot conversations. [Salon onboarding, Notifications]
- Ukrainian wave: Ukrainian demo salon. [Demo salon]
- Ukrainian wave: local-time presentation across a DST transition
  (spring-forward gap in the slot list); Georgia has no DST. [Scheduling]

### Gate: before a real payment provider is enabled (after the pilot)

Passed together with the Georgian payment provider.

- Switch the views to `get_payment_provider()` (today they use
  `provider_class = MockPaymentProvider`; only the retry sweep uses the
  factory), so payments and refunds never go through different providers.
- `PaymentWebhookView` calls `initiate_refund` without a try: a provider
  failure gives a 502, which only triggers the provider's own webhook retry
  (safe, the event ledger makes it a no-op). Not urgent.
- `initiate_payment` writes the Payment outside its lock (two concurrent
  "pay" requests); it also does not check `hold_expires_at`.
- `WayForPayProvider` cleanup: remove the "TEMPORARY" response-body logging,
  review `refund()` logging, reconcile who wraps provider errors.
- The `flag_stuck_refunds` race test uses a savepoint, not a second
  connection.
- The Payment list in Django admin shows the amount without its currency,
  which is unclear once a salon has payments in two currencies (added
  23.12.2026). [Django admin, Payments]
- Resume payment after lost frontend state; check first how much the
  "Оплатити" endpoint already covers.
- Payment provider and its credentials per salon (today one global set of
  WayForPay env vars): deposits go to each salon's own merchant account
  (also needed for per-salon WayForPay in the Ukrainian wave). [Business
  model]

### After deployment, on a real phone (Stages 23-24)

Re-check each item after the Stage 20 widget redesign.

- Keyboard closes after sending (checked only in DevTools).
- Chat input against the iPhone home indicator (`safe-area-inset-bottom` is 0
  until `viewport-fit=cover`).
- The keyboard changes the message-list height without a scroll event, so the
  80 px "at the bottom" check is not re-run.
- "+ Нове бронювання" safe-area offset.
- Password manager save prompt with the password field shown (redo on HTTPS).

### Trigger-based (revisit only when the trigger happens)

- Modular monolith: a concrete scaling or team-boundary problem.
- `ruff format` instead of black: byte-identical black output required.
- ASGI: the concurrent-stream cap is actually being hit.
- Reviews: server-side pagination on `/reviews` and in the API once a salon's
  review volume makes one fetch costly.
- Generated API client and TypeScript 7.1 re-pin: when 7.1 stabilizes.
- `forwardedRequestHeaders` test helper (17.3a) mirrors Next.js internals:
  re-check on every Next.js upgrade.
- Dependency pins: re-check `requires_dist` for redis/kombu, mypy/django-stubs
  on any bump.
- Salon FAQ beyond 50 active items: move to search (RAG).
- `IsAuthenticatedCustomer` and `IsOwnCustomer` exist but no view uses them;
  before first use, move `IsOwnCustomer`'s check into `has_permission` (it
  checks only in `has_object_permission`, the pattern `CLAUDE.md` warns about).
- `PaymentStatus.PROCESSING` and `EXPIRED` exist but nothing sets them: use
  or remove them when the real provider is wired.
- `django-filter`: add deliberately when the first list filter needs it.
- OpenAPI/Swagger: add with the stage that needs it.
- A restored desktop side panel shifts the page after load: revisit if it
  proves annoying.
- Collapse older chat parts or lengthen the 30-minute session: if wanted.
- FAQ in English only: revisit when salon owners start editing FAQ in the
  dashboard. [Localization]
- A translation tool for the texts SalonHub translates before an import: an
  idea for after the pilot (added 24.12.2026). [Salon onboarding]
- WhatsApp usernames are rolling out in 2026: revisit the salon's WhatsApp
  link (today `wa.me/<digits>`) when an official username link exists
  (added 19.12.2026). [Salon look]

### No target yet

- Throttles of register, reset and resend key on IP even for a logged-in
  caller.
- Sliding session with no absolute maximum length.
- Access token carries no salon claim (relies on the tenant-scoped lookup).
- A user with a valid session but no `csrftoken` cookie is not renewed and
  ends up at `/login` (known limitation).
- Cancel link in the email-change notice to the old address.
- The client dashboard and the guest manage page confirm a cancel with
  `window.confirm`, not the designed "Скасувати бронювання?" window
  (`docs/design/account.md`, `booking.md`). [Frontend]
- Dashboard cancel 409 shows "Це бронювання вже не можна скасувати." and does
  not refresh the details; `docs/design/account.md` wants a refresh to the
  real state and the capsule "Цей запис уже не можна скасувати". [Client
  dashboard]
- No staff path to `NO_SHOW`: it is staff-marked by decision, but nothing
  sets it. [Business rules]
- A future staff cancel after start: whether it should be allowed (the
  cancel rule blocks every caller) and whether it refunds (a staff cancel is
  always refund-eligible today). [Booking]
- "Змінити пароль" button in the email-change notice to the old address (the
  profile's change-password page, through login if needed). [Accounts]
- Shared appointment-email builder refactor.
- No email when a refund completes at the bank. [Notifications]
- Orphaned photo files, left to a later cleanup command that deletes files
  no row names: a file written by `set_photo` whose outer transaction then
  rolls back (known gap, agreed 15.12.2026), and the file of a row deleted
  through a stale instance (its photo replaced since it was loaded); a
  delete of an instance with its photo field deferred fails and rolls back
  (agreed 16.12.2026). [Salon onboarding]
- A separate operation that corrects a salon's wrong time zone and moves its
  appointments so that their local times stay the same; the import refuses
  such a change (added 23.12.2026). [Timezone, Salon onboarding]

### Deliberately not scheduled

- Second notification channel (Telegram, WhatsApp) and messenger channels.
- Human handoff and a knowledge base from staff answers (needs a second
  channel and a privacy decision).
- Anthropic fallback model.
- `Specialist.languages` (bio is enough; revisit with services and
  specialists in the dashboard, after the pilot, if asked).
- Zero data retention with OpenAI.
- `OutstandingToken.user` holds the wrong row (no security effect; matters
  only for "log out everywhere").
- Password-reset request is not timing-identical (accepted).
- Refresh-token rotation is not atomic across tabs (accepted).
- Tenant resolution by custom domain (depends on the business model).
- Max-advance boundary at a DST change exactly at local midnight.
- Per-specialist service duration vs. the "any" union rule (only if overrides
  are added).
- Specialists working across midnight (assumed not to happen).
- Voice input in the assistant widget: a later feature after the product is
  complete; decisions kept in [Later features].

---

## Foundations

### Overall style

- **Modular monolith:** one Django project, domain-bounded apps. Revisit
  only on a concrete scaling or team-boundary problem.
- **Backend-first:** frontend work started only once booking and payments
  were complete on the backend.

### Multi-tenancy

- **Shared database, shared schema, row-level isolation.** Every
  tenant-owned model carries its own direct `salon` FK, even where it could
  be derived through a join. Scoping is enforced by a shared base manager,
  never per view. Chosen over schema-per-tenant: less ops overhead, and
  isolation is easier to test.
- **`TenantScopedManager` raises without a bound tenant context;** it never
  silently returns all rows. The queryset is bound in `__init__`, not in the
  class body (that would raise at import time). Bypassing scoping is only
  through the separately named `unscoped_objects` manager (greppable on
  purpose), never a flag on `objects`.
- **Manager order:** see `CLAUDE.md` (`objects` first; the `# noqa: DJ012`
  on `core/models.py` is deliberate: ruff's reorder would make the unscoped
  manager the default).
- **Tenant resolution:** API path prefix `/api/v1/salons/<slug>/...`
  (works locally without DNS), in one isolated middleware so it can be
  swapped later. The middleware is **last** in `MIDDLEWARE`, so the tenant
  binding wraps only the view. The frontend uses subdomains (see "Frontend
  routing"); the API prefix is unchanged by that.
- **Unknown or inactive salon slug → 404, not 403.** The slug is a routing
  element, not a credential; both cases go through one query
  (`filter(slug=slug, is_active=True)`) so they cannot be told apart. A NUL
  character in the salon part of the URL gives the same 404 before that
  query: PostgreSQL text cannot hold one, so the query would be a 500
  (implemented 23.12.2026).
- **Cross-tenant FK protection, three layers:** the service layer checks
  every FK target's salon before saving; model validation
  (`TenantScopedModel.clean()`, run by `full_clean()` in Django admin and
  the salon import) gives a field error for a key to another salon's row
  (see "Django admin"); and the database has a composite unique `(id,
  salon)` on parents plus a composite FK `(child.parent_id, child.salon) →
  (parent.id, parent.salon)` on children (`core.db.composite_tenant_fk`). A
  cross-tenant link is a constraint violation.
- **Business uniqueness is per salon at the DB level** (e.g.
  `unique(salon, email)` on `Customer`). Any future unique requirement on a
  tenant-owned model includes `salon`.
- **Celery tasks have no request.** A task that touches tenant-scoped models
  binds `tenant_context(salon_id)` itself; a cross-tenant sweep loops
  `Salon.objects.all()` and binds each salon in turn, with its own
  try/except per salon (one salon's failure must not stop the others). `now`
  is read once before the loop. Enforced in review, not by the framework.
- **A generator that streams a response binds the tenant context itself:**
  the middleware's binding has ended by the time the body is iterated.
- **A `CharField NOT NULL` without a default silently stores `""` through
  `.create()`** (it skips `full_clean()`); always pass the value explicitly in
  fixtures and create calls, and use a `CheckConstraint` where emptiness must
  be impossible.
- **App dependencies point one way:** `booking` depends on `accounts`, never
  the reverse (that is why `GuestAccessToken` lives in `booking`).
- **Isolation is two-level:** across salons and across objects in the same
  salon (see `CLAUDE.md`).

### Django admin (platform operators only)

- **`core.admin.SalonScopedAdmin` is a cross-tenant tool for platform
  operators,** not a salon back office (that is the owner dashboard, Stage 21
  and after the pilot, on the JWT API).
  It reads through `unscoped_objects`. `formfield_for_foreignkey` binds a
  throwaway `tenant_context(-1)` around Django's eager default-manager
  evaluation, otherwise forms with an FK to another tenant-scoped model 500.
  Its default form binds the tenant context on save (otherwise
  `TenantContextMissingError` on admin save).
- **Read-only in admin:** `Appointment`, `Payment`, `Notification`,
  `ProcessedWebhookEvent`, `GuestAccessToken` (with `token_hash` excluded
  from the change form), `Review`: each has a state machine or an
  immutability rule a hand edit would break. Editable: reference and config
  data (`Customer`, catalog, specialists, schedules, `Salon` with its
  `OpeningHours` inline, `FAQItem`).
  Gallery items are read-only in admin, and every photo field is shown
  read-only with a small preview: photos change only through the salon
  import (decided 14.12.2026). `PhotoPreviewAdminMixin` (on the `Salon`,
  `Specialist` and `GalleryItem` admins) leaves the file input out of the
  form and shows an image of the storage URL, or "—" without a photo; the
  photo's focus point and source hash are read-only too. An admin upload
  button may be added later, through the same photo pipeline. Gallery items
  cannot be deleted in admin either (decided 22.12.2026): a deleted work
  would come back with the next import. Removing a client's photo means
  removing its row from the salon's file and re-importing.
- **A refused delete names the rows that protect the object** (implemented
  22.12.2026): `ProtectedReasonAdminMixin` on the `Service`, `Specialist` and
  `Customer` admins. Most rows that protect them (such as appointments and,
  for a service, gallery works) are read-only in admin, so Django counts each
  as a missing permission and shows only that, hiding the real reason. Only the
  explanation changes: nothing is deleted while any row is protected. Not on
  `Salon`, whose admin refuses every delete (see "Identity").
- **Account change form: `email` is read-only** (the add form is not). A hand
  edit would skip lowercasing and leave `email_verified_at` claiming an
  unproven address; clients change email through the verified flow.
- **`salon` is read-only on every change form** (decided 14.12.2026): rows
  never move between salons. Django skips a constraint when one of its
  fields is not in the form, so a repeated name or import key there would be
  a 500. The shared form (`TenantBoundModelForm`) therefore still validates
  `salon` on change forms, for every admin that uses it, and the repeat is a
  form error (decided 23.12.2026; a fix for the import key alone would have
  left the 500 for names). An error on `salon` itself is shown at the top of
  the form, which has no such field.
- **Tenant-owned dropdowns** (decided 14.12.2026): on change forms they show
  only the object's salon's rows. On add forms each row is labelled with its
  salon's name, and saving validates that all chosen rows belong to one
  salon, with a field error instead of the composite FK's `IntegrityError`
  (500).
- **The one-salon check lives in `TenantScopedModel.clean()`** (decided
  14.12.2026): generic over every foreign key to a tenant-scoped model,
  skipping null ones, so Django admin and the salon import (which runs full
  model validation) share it. A subclass whose `clean()` does not reach
  `super()` (e.g. `Account`, through `AbstractBaseUser.clean()`) does not
  get it.
- **`Salon.timezone`** is checked by a field validator that Django admin and
  the salon import both use; admin offers a dropdown of valid zones
  (decided 14.12.2026, the zone list in "Timezone").
- **The `Salon` change form is grouped into fieldsets** (recorded
  19.12.2026): Basics, Texts,
  Contacts, Look, Photos, Booking and payments, Assistant. Django shows only
  the fields listed in `fieldsets`, so a guard test
  (`tests/test_admin_salon_fieldsets.py`) fails unless every concrete field
  except `id` sits in exactly one fieldset; a field added to the model later
  cannot silently drop off the page. A photo field counts only through its
  read-only `<field>_preview` (the raw field in a fieldset is an error).
  An over-long home headline is rejected by the per-language DB check
  through the model's constraint validation, so the form shows Django's
  generic constraint message as a non-field error, not a field error.

### Identity

- **`Customer` = who visited. `Account` = who has a login.**
  - `Customer`: per salon (`name`, `email`, `phone`, `preferred_language`),
    `unique(salon, email)`. A guest is a `Customer` with no Account.
  - `Account`: per-salon login (password, `email_verified_at`, `role`,
    `session_version`), its own `unique(salon, email)`, created only on
    registration. Links to its Customer through `Account.customer`
    (one-to-one, `SET_NULL`); there is no FK on `Customer`.
  - `User` (`AUTH_USER_MODEL`) serves only Django `/admin/` for platform
    operators. No `username`; `email` is `USERNAME_FIELD`.
- **`Appointment` always references `Customer`,** never `Account` or `User`:
  one booking path for guests and registered customers.
- **One site = one salon, full isolation.** The same person at two salons
  holds two independent Accounts that cannot observe each other. No endpoint
  may reveal existence across salons.
- **Roles on `Account`: `client` and `admin`** (one staff level for v1; the
  field stays open for more). New accounts are always `client`; only an
  existing admin of the same salon can elevate. Dual role is one Account with
  both roles, not two logins.
- **Guest → Account linking happens only at email verification,** only in
  the same salon, by email; never by phone. Verification adopts a Customer
  only if the Account has none yet.
- **The Account → Customer link is created only by email verification**
  (decided 14.12.2026): it is read-only on the Account change form in
  Django admin, the Account add form has no customer field, and a linked
  Customer's email cannot be changed there.
- **Accounts cannot be deleted in Django admin** (decided 14.12.2026): no
  delete action and no bulk delete; operators deactivate an Account
  (`is_active`) instead. Reason: a deleted Account would leave its Customer
  unlinked, and a new registration with that email could claim it at
  verification. Real deletion, with the Customer anonymised, is the Stage 20
  self-service account deletion.
- **Salons cannot be deleted in Django admin:** salons are paused, not
  deleted (see "Business model"), and deleting one would delete its Accounts.
  `SalonAdmin` refuses every delete, also of an empty salon (implemented
  23.12.2026): no delete page, button or bulk action. This covers only the
  admin: a salon's data can still be deleted through a deliberate command
  (Open items register, Stage 22). Until that command exists, a salon created
  by mistake can be removed only from the shell.
- **A Customer with a linked Account cannot be deleted in Django admin**
  (decided 14.12.2026): the single delete is refused, and there is no bulk
  delete action for Customers. Reason: deleting it would silently unlink its
  Account (`Account.customer` is `SET_NULL`). An unlinked Customer can still
  be deleted one at a time.
- **Account linked to a Customer held by another Account** (reachable only
  through admin edits made before the read-only link): booking raises 409 `account_link_unavailable` with a
  neutral message ("Не вдалося оформити запис з облікового запису.
  Зверніться до салону."), never revealing that another account exists;
  verification still sets `email_verified_at` and skips the link, so the
  second account is never locked out.
- **Verification does not gate login.** An unverified Account can log in;
  verification gates only the guest Customer link and account booking.
- **Invariant: `email_verified_at` is set only while the Account's current
  email is proven.** Account booking relies on it; any path that changes
  `Account.email` must keep it true.
- **A guest booking never overwrites a linked Customer's name, phone or
  `preferred_language`** (for a registered user the profile is the source of
  truth, and anyone can type someone else's email into the guest form); an
  unlinked Customer's name, phone and language are overwritten by the latest
  guest booking. The values sent in such a guest form for a linked Customer
  are not stored anywhere.
- **Email language is stored on the server** (decided 11.11.2026, account
  holders changed 30.11.2026), because emails are sent later (payment
  webhook, reminder sweep), when the person is not on the site.
  - **Account holder:** one stored language, used for all their emails at
    send time, booking emails and reminders included. At registration it is
    the registration page's language (by default the phone's language). It
    changes only by the person's own choice: switching the language on the
    site while logged in, or logging in after switching. "After switching"
    means a switch made while logged out right before this login, in the
    same browser session (decided 03.12.2026), not one made months ago: the
    year-long `site_language` cookie only says which language to open the
    site in on this device (see "Frontend > Site language"). A booking is not a
    language choice: an account booking never writes it. Stored in a field
    on `Account` (decided 30.11.2026): `Account.language`,
    `CharField(max_length=8)`, `""` meaning the salon's main language, no
    `choices` (like `Customer.preferred_language`), shape approved
    01.12.2026. Written only by:
    - registration: the body field `language` (the page language), never
      `?lang=` (a display parameter auth endpoints ignore); unsupported is a
      400, missing stores `""`; an already registered email writes nothing
      (no-enumeration);
    - login: the optional `chosen_language`, which the frontend sends only
      while the session-only marker cookie `site_language_pending` is
      present (written by a switch made while logged out), taking the
      language from `site_language`; without the marker, or with a value
      that is not a platform code, it sends nothing, even if
      `site_language` exists. A successful login clears the marker and
      keeps `site_language`; a failed one keeps both (decided 03.12.2026).
      The backend writes it only after
      the credentials check; an unsupported, empty or non-string value is
      ignored and the login succeeds (it comes from a cookie that may be
      stale, and a 400 would lock the person out); `?lang=` is never read;
    - `PATCH auth/me/language/` (see "Auth and accounts").
    A supported code the salon has not enabled is stored by all three; the
    email falls back to the main language at send time. Existing accounts
    were backfilled (migration `accounts/0009`) from the linked
    `Customer.preferred_language` when set and the link is within one salon,
    otherwise left empty. `Customer.preferred_language` is guest-only.
  - **Guest (a Customer with no Account):** `Customer.preferred_language` is
    the site language at booking time, overwritten by the latest guest
    booking; a guest booking never writes it to a Customer with a linked
    Account (rule above). A guest who later registers with the same email
    gets the registration page's language as the account language.
  - A guest booking that sends no language leaves the stored value
    unchanged. Existing empty values are not migrated: the backend cannot
    know their language, and the only rows today are test data.
- **Emails are lowercased and stripped** on register, login, password reset
  and resend-verification. "Address taken" checks are case-insensitive,
  because guest `Customer.email` is still stored as typed (see register).
- **JWT tokens carry `identity_model: "account"`,** checked before the pk
  lookup: `User` and `Account` have separate id sequences.

### Timezone

- **One timezone per salon** (`Salon.timezone`, default `Europe/Kyiv`,
  validated by a field validator in Django admin and the salon import, see
  "Django admin"). Valid zones (decided 14.12.2026): only the "Area/City"
  names of `zoneinfo.available_timezones()` under Africa, America,
  Antarctica, Asia, Atlantic, Australia, Europe, Indian and Pacific;
  everything else is invalid (`Etc/*` with its inverted signs, `US/*` and
  other legacy names, UTC and GMT aliases, `localtime`, which is the
  server's own time, and `Factory`). Aliases inside those areas (e.g.
  `Europe/Kiev`) stay valid, so existing values keep working. The same list
  drives the validator and the admin dropdown, which groups the zones by
  area, sorted by name. `tzdata` is not pinned directly (it comes in through
  kombu and python-dateutil).
  Timestamps are stored in UTC (`USE_TZ=True`, `TIME_ZONE="UTC"`);
  local-time rendering is application code driven by the salon's zone, never
  a global setting. Convert to the salon zone before taking `.date()`.
  Interval bounds are `[)` everywhere, matching `TSTZRANGE`.
- **Every API time meant for display carries the salon's offset** (e.g.
  `2026-09-21T12:15:00+03:00`), through one shared serializer field
  (`SalonLocalDateTimeField`). The frontend reads the wall time from the
  string and never formats these times with the browser's zone; comparisons
  with "now" stay instant-based.

### Currency

- **ISO 4217 code on `Salon`, stored on the appointment at booking time**
  (`Appointment.currency_at_booking`, decided 23.12.2026) like the other
  snapshots (see "Business rules"), and frozen onto `Payment` at creation
  from the appointment. Everything that shows or charges an appointment's
  money uses the appointment's currency, a retried payment included, so the
  salon's currency can change at any time and affects only new bookings.
- **The currency of existing appointments is not backfilled** (decided
  23.12.2026): there is no production data, and the dev appointments are test
  data. The migration fails with an error if any appointment still exists and
  never guesses a currency. The appointments have to be deleted (for the demo
  salon with `reset_bella_demo`) by the version of the code before this
  change, because the new code expects a column the database does not have
  yet. `seed_bella_demo` creates its appointments directly and stores the
  salon's currency on them.
- That a payment's currency equals its appointment's is guaranteed by the
  code and its tests, not by a database constraint, as for the deposit amount
  (decided 23.12.2026).
- A price that changes between the page the customer saw and the booking is
  accepted for now, the currency included: the booking takes what is current
  at confirmation (decided 23.12.2026). Showing the price and deposit on the
  last booking step is in the register.
- A historic payment keeps the currency it was paid in. There is deliberately
  no model-level default: a new salon must specify its currency explicitly,
  never silently inherit UAH.

### Business rules

`docs/ARCHITECTURE.md` describes the mechanisms; the numbers live here, once.

- **Deposit: a per-salon percentage of the service price, paid online at
  booking** (`Salon.deposit_percentage`, default 20%, 0 from Stage 22 on (see
  register), salon-wide, no
  per-service override in v1); 0% means no payment step (see "Business
  model"). Rounded half-up to whole currency units. The remaining amount is
  paid in person and not tracked by the platform.
- **Price, deposit percentage and currency are snapshotted on the
  appointment** (`service_price_at_booking`, `deposit_percentage_at_booking`,
  `currency_at_booking`) together with `blocked_until`; later catalog or
  salon changes never alter what an existing booking owes (the currency:
  decided 23.12.2026, see "Currency").
- **Cancellation refund depends on who cancelled, then when.**
  Customer-initiated: at least 24h before start → deposit refunded; less →
  forfeited (one cutoff, `REFUND_ELIGIBILITY_CUTOFF`). Salon-initiated:
  always fully refunded. Computed from `Appointment.cancelled_by`.
- **Staff changes to `TimeOff`/`WorkingHours` that conflict with a booked
  appointment must be detected and explicitly resolved, never silently
  orphaned:** rebook with another specialist, rebook later with the same
  one, or cancel with a full refund (resolution flow: after the pilot; until
  then the import refuses such changes, see "Salon onboarding").
- **Reviews require a `COMPLETED` appointment, one per appointment,**
  immutable, no public salon reply in v1.
- **Completion is automatic** (`CONFIRMED → COMPLETED` once `end_datetime`
  passes), with a staff override, because review eligibility depends on it.
- **`NO_SHOW`** is staff-marked, with no automatic effects in v1.
- **Booking window: at least 3h ahead, at most 60 days ahead**
  (`min_lead_time_hours`, `max_advance_days`, salon defaults).
- **Slot granularity: 15 minutes** (`slot_granularity_minutes`, per salon),
  one of 5, 10, 15, 20, 30 or 60; a service lasts at least 5 minutes, in
  multiples of 5 (`Service.duration_minutes`). Both are DB checks (decided
  14.12.2026, implemented 23.12.2026) and field validators, built from the
  same constants in `core/validators.py`; the catalog write API uses the
  duration validator too, since a DB check alone is a 500 there.
- **A `PENDING_PAYMENT` appointment holds its slot for 15 minutes,** a
  platform constant (long enough for 3-D Secure, short enough that an
  abandoned checkout blocks briefly).
- **Service buffer blocks the calendar but is never a bookable start.** A
  90-minute service with a 15-minute buffer occupies 105 minutes; the next
  appointment may start when the buffer ends. Buffer is per service
  (default 0); there is no other, forced buffer between appointments.
- **No specialist logins in this build.**
- **The AI assistant only proposes; it never creates a booking.** The
  customer always confirms through the normal booking flow.
- **Assistant memory is session-only for everyone,** in Redis with a TTL,
  never in the database: salon chat surfaces health-adjacent information.

### JSON request bodies

- **One JSON parser for every endpoint:** `core.parsers.SafeJSONParser`, set in
  `DEFAULT_PARSER_CLASSES` (implemented 23.12.2026). It answers 400
  `parse_error` where DRF's own parser would let the value through to a 500
  or a wrong stored value: a number too large for a float (`1e400`, which
  Python reads as infinity) and more than 100 levels of nesting, the body
  itself being the first. `NaN` and `Infinity` are refused too, as in DRF's
  default. No serializer or view checks these again.
- The payment webhook does not go through it: it reads the raw signed body.
  Malformed input still open is in the Open items register, Stage 24.

### Dependency pins

Pins in `backend/requirements/*.txt` are checked against PyPI and for
mutual compatibility (`requires_dist`), not just "does it install".
Deliberate non-newest pins:

- `redis` capped at `6.4.0` (`kombu` requires `<6.5`); enforced through
  `celery[redis]`.
- `mypy` capped at `1.19.1` (`django-stubs` requires `<1.20`); enforced
  through `django-stubs[compatible-mypy]`.
- `django-stubs` on `5.2.x` (`6.0.x` targets Django 6).
- Django on the 5.2 LTS line, not the newest non-LTS.
- Frontend: TypeScript pinned to an exact 6.x (Next.js rejects TS 7 until
  7.1 exposes the compiler API); Tailwind v4 CSS-first config; ESLint flat
  config only.
- `openai==3.29.0` (HTTP client `httpx2`).

When bumping any pin, re-check these constraints.

### Tooling

- `ruff format` replaces black (revisit only if byte-for-byte black output
  is ever required).
- Frontend type-check: `npm run typecheck` (`tsc --noEmit --incremental
  false`); see `CLAUDE.md` for why and for corrupt `.next/` types.

---

## Business model and billing

### Business model

Decided 12-13.11.2026.

- **Subscription, no commission on bookings.** The salon pays the platform a
  subscription. Customer money (deposits) goes directly to the salon's own
  merchant account, never through the platform, so the payment provider and
  its credentials are per salon.
- **One plan, no feature tiers.** Billing periods of 1, 3, 6 and 12 months;
  the longer the period, the lower the monthly price. The first month is a
  free trial with no card required. Prices are set per country in local
  currency; amounts not decided yet.
- **Pilot market: Georgia (Batumi), 3-5 salons;** Ukraine is the second
  wave. A Georgian UI is required for the pilot.
- **Founding (pilot) salons:** the same free first month, then monthly
  payment at a founding price, a discount from the regular price (about 50%,
  exact amount set with the prices). In return the salon gives regular
  feedback, a review, and permission to be shown on the platform's marketing
  site.
- **Deposit percentage is a per-salon setting; 0% means no payment step:**
  the booking is confirmed immediately, with no slot hold and no "deposit
  withheld under 24h" rule. Pilot salons work without online deposits. A
  Georgian payment provider (TBC, Bank of Georgia or Flitt) is added later,
  only when a pilot salon asks for it.
- **Limits that may differ between salons are stored per salon,** not as
  global constants (e.g. the assistant's daily message limit, today a global
  1000). Built before the pilot for the assistant's daily limit (the demo
  salon needs a small one); other limits move when a different value is
  first needed.
- **The salon owner can export the salon's customer base (CSV) at any
  time** (a product promise). Built with the salon owner's dashboard; only
  for that salon's own owner and only that salon's data (two-salon isolation
  tests required).
- **Late payment:** reminders to the owner 3 days before the due date and on
  the due date, then a 7-day grace period: everything works, the owner's
  dashboard shows a clear "payment overdue" notice, reminders continue.
  After 7 days the salon is paused, not deleted: new online bookings are off
  (customers see a neutral "Online booking is temporarily unavailable,
  please contact the salon" with the salon's contacts, never a word about
  payment), the assistant is off, existing appointments stay valid and links
  in emails keep working, and the owner can still log in to pay or export
  the data. Paying restores everything at once. A paused salon's data is
  deleted only after a long absence, with a warning first (period decided
  with data retention). A salon's data can also be deleted when the salon
  asks for it (decided 23.12.2026).
  For the pilot all of this is manual (personal contact, a pause flag set in
  admin); automation comes when there are many salons. The pause is a
  separate salon state, not `Salon.is_active`: an inactive salon returns 404
  everywhere, which would break the links in emails and the owner's login.
- **Subscription refunds:** none when a salon leaves early; the paid period
  runs to its end. Exceptions, unused time refunded in full: within 14 days
  after the first payment for a multi-month period (the salon changed its
  mind), and when the platform is at fault (long outage, the platform stops
  the service).

### Salon onboarding

Decided 13.11.2026.

- **For the pilot the platform operator onboards each salon by hand.**
  Self-signup comes later, when there are too many salons to onboard
  personally.
- **SalonHub fills in the import workbook for the pilot** (decided
  24.12.2026). The owner sends a price list, working hours and photos in any
  form and answers a few questions; later owners fill in their data
  themselves, in the dashboard. So the workbook has no shortcuts for owners:
  references are exact keys and photos are full file names. Texts may come
  in any language: SalonHub translates them before the import.
- **An import management command, one data file per salon:** salon settings
  and look, salon profile and opening hours, categories, services with
  translations, specialists, their services and weekly hours, gallery, FAQ,
  assistant starters, photos. It validates the whole file before writing
  anything (time zone, required languages, references between rows, prices)
  and reports all errors together by sheet, row and column; writes
  everything in one transaction; is idempotent (a re-run updates instead of
  duplicating); and
  works on one salon per run. The template asks for the logo as PNG (the
  upload pipeline does not accept SVG). Salon data files contain personal data
  and are kept outside the repository. Decided 14.12.2026, details
  23.12.2026:
  - **Create or update:** it updates an existing salon and creates a new one
    only with an explicit `--create`, so a typo cannot create a salon. The
    slug is given both in the command and in the workbook, and the two must
    match. A new salon is active immediately, with the assistant off. Unlike
    the seed, the import runs full model validation and the completeness
    check on everything it writes.
  - **Stable keys:** categories, services, specialists and gallery items
    carry `import_key`: 1-50 lowercase Latin letters, digits and single
    hyphens between them; default `""`; unique per salon when not empty.
    Both rules are DB constraints on each model (`<model>_import_key_format`,
    `<model>_salon_import_key_uniq`; approved 23.12.2026). The format is
    defined once, in `core/validators.py`, for the field validator, the DB
    checks and the import. The key is internal: no API response or assistant
    tool contains it, and the write API ignores it. Django admin edits it on
    categories, services and specialists and shows it read-only on gallery
    items. The import matches rows by key, never by name. A duplicate key in
    the workbook is an error. An existing salon that has rows without a key
    is refused, listing them; they never count as missing from the file. A
    changed key looks like
    one row removed and one added: an error for a category or service (the
    old row still holds the name), a warning for a specialist with the same
    name or a work with the same photo. An intended key change of a category,
    service or specialist is made in Django admin.
  - **Rows missing from the file:** categories, services and specialists
    are deactivated, gallery items are deleted with their files. The first
    three also have an "active" column whose value may be empty: `no`
    deactivates the row
    but keeps it in the file, so gallery works can still refer to it and it
    can still receive a translation (see Localization, "How the completeness
    rule is enforced"). A row that a gallery work refers to must be in the
    file. A key that comes back reactivates the same row; a gallery work
    that comes back is created again. Deactivating categories and services is
    allowed even with bookings (existing bookings keep their snapshots, as in
    the Catalog API), with a warning for a service with future bookings;
    deactivating a specialist with future bookings is refused, listing them
    (the rule of "Specialists").
  - **FAQ** items have no key: the whole list is replaced from the file, and
    the plan shows the differences.
  - **Workbook over admin:** the workbook wins over values edited in Django
    admin, and the plan shows every old and new value. An empty optional
    cell clears the value or restores its default, and the plan shows it.
  - **Never in the workbook:** the salon's active flag, `assistant_enabled`,
    dated `TimeOff` rows (the import never touches them), customers,
    bookings, payments, reviews and accounts. `ordering` of categories and
    services comes from the row position. Specialists have no such field yet
    and are shown in the order of creation, so moving a row changes nothing
    on the site until F12b (see register).
  - **Optional salon photos and texts:** the cover and `home_headline` are
    optional (see "Salon look"); an empty headline is neither an error nor a
    warning. A missing specialist photo is a warning.
  - **Refusals besides those:** working-hour changes that leave bookings
    outside working time (see "Business rules"; the service buffer counts,
    exactly as in booking, decided 23.12.2026); a time zone change that
    would change the local time of at least one future active appointment;
    an active specialist's hours outside the salon's opening hours on that
    weekday (see "Hours");
    overlapping or touching working-hour intervals of one specialist on one
    day; more
    than 6 gallery items flagged for the home page (checked by the import
    with a test, not by the DB); a photo file named in the workbook that is
    missing.
  - **Warnings, not refusals:** a specialist loses a service she has bookings
    for; a service with future bookings is deactivated; a booking was already
    outside working hours before the import; the salon's currency changes
    (prices need checking); a gallery work's specialist does not perform its
    service.
  - **Bookings in refusals and warnings** show only the appointment id,
    specialist and time, never the customer's name or contacts.
  - **Dry run by default:** without `--yes` it only prints the plan of
    changes, with a plan code. `--yes` needs that code: the plan is
    calculated again, and if its code differs, nothing is written and the
    new plan is shown. The code covers the changes, the warnings and the
    photo contents, but not informational lines such as the number of
    future bookings, so a new booking that changes only those does not
    invalidate it.
  - **Format:** one `.xlsx` workbook per salon, one sheet per kind of data.
    The Salon sheet has one field per line and no heading row: column A
    holds the field code, B an explanation, C the value; a translated field
    has one row per language (`name_uk`, `name_en`). Every other sheet has
    fixed column codes in the first row, an explanation row, then the data,
    with translations as per-language columns. Every code of a sheet is
    required, in any order; an unused language stays as an empty column or
    value. A missing, unknown or repeated code is an error, and so is data
    without a code (decided 24.12.2026). In every sheet but Salon, cell A2
    must start with `#`, which marks the explanation row, so that a deleted
    explanation row can never hide the first data row. Without the marker the
    sheet gets one error and is not read further, and no other sheet reports
    its references to it (decided 24.12.2026). A day off is written explicitly
    as `off` in both OpeningHours and WorkingHours; an empty day is an error
    in both. Photos sit next to the workbook and are referenced by file name.
  - **Salon sheet** (decided 24.12.2026): the codes are the `Salon` field
    names, in one list with their rules
    (`tenants/salon_import/salon_sheet.py`), from which the template is
    generated.
    - Required: `slug`, `main_language`, `enabled_languages`, the name,
      `timezone`, `currency`, `contact_email`. The languages (decided
      30.11.2026) and the time zone have a model default, but the import
      never relies on it: a forgotten time zone would give a salon in
      Georgia Kyiv hours. Everything else is optional, the address included,
      and an empty cell gives the model default.
    - The code `name` is the name for every enabled language (many salons
      keep one brand name; decided 01.12.2026); `name_uk`, `name_en` and so
      on replace it for that language only (decided 24.12.2026). Without
      `name`, every enabled language needs its own: a single filled
      `name_en` is never copied to the other languages, since that would
      hide a forgotten translation.
    - `enabled_languages` is one cell with codes separated by commas. The
      switches (`show_reviews`, `show_gallery`, `show_team`) take `yes` or
      `no`.
    - The assistant starters are a `Salon` field but have their own sheet
      (see "Content sheets").
    - A test fails when a `Salon` field has no code and is in neither list of
      exceptions (never imported, or filled from another sheet).
  - **Salon sheet values** (decided 24.12.2026). The import rewrites a value
    only in these cases:
    - The spelling of a phone, WhatsApp or Viber number: spaces, dots,
      brackets, dashes and invisible direction marks are dropped, then the
      model's rule gives E.164.
    - A Telegram, Instagram or Facebook account: `@name` or a link to the
      profile becomes the name; a Facebook `profile.php?id=` link becomes the
      number. Facebook links may be on `m.`, `web.` or a language subdomain
      (`ka-ge.facebook.com`).
    - An Instagram name is lowercased: capitals name the same account, and
      the model stores lowercase only.
    - Coordinates are rounded to 6 decimals, a half away from zero: map
      services copy far more digits, and the shift is under 10 cm. The range
      is checked before rounding.

    Refused, never guessed:
    - a number without `+`, or on two lines;
    - a link to another site, with credentials, to a post, group or invite,
      or to a known page of the site itself (`explore`, `share`, `photo`; a
      fixed list per site, so it cannot be complete);
    - a bare site address as an account name (`facebook.com`, `fb.me`);
    - an account typed as a number of more than 15 digits: Excel has already
      changed its last digits, so the cell must be text;
    - a text in a language that is not enabled;
    - a fraction where a whole number is expected, a deposit with more than 2
      decimals, a decimal comma, a `%` sign;
    - `max_advance_days` over 365 (the model has no limit);
    - a slug that cannot be a subdomain (see "Routing and hosts", "Host
      rules"), stricter than the model (see register);
    - a value that differs from its fixed list, in letter case too, except
      `yes` and `no` (see "Letter case");
    - a photo name with a folder, or not ending in `.jpg`, `.jpeg`, `.png` or
      `.webp` (any case).
  - **Letter case** (decided 24.12.2026): `yes`, `no`, `off` and the weekday
    names are accepted in any letter case, in every sheet, because phones
    write the first letter as a capital. Keys, language codes, the currency
    and the look values are exact.
  - **Item sheets** (decided 24.12.2026): Categories, Services and
    Specialists (`tenants/salon_import/tables.py`), one row per item. The
    codes are the model's field names, except `key` for `import_key` and
    `active` for `is_active`.
    - Required: `key`; the name, and a specialist's role, in every enabled
      language; of a service also `category`, `duration_minutes`, `price`
      and `specialists`. Everything else is optional: an empty cell gives the
      model default, so an empty `active` means yes. Descriptions and bios
      follow the completeness rule: all enabled languages or none.
    - References are keys: one in `category`, several separated by commas in
      `specialists`, each at most once.
    - A name is unique per language within Categories and within Services,
      compared exactly, inactive rows included, like the DB constraints. Two
      specialists may share a name, but two active ones with exactly the same
      name in one enabled language are a warning, because clients cannot tell
      them apart on the site and in emails. It is on the later row, one per
      row, names the first row and suggests a surname or an initial. A row
      with an error in its key, name or `active` cell is not compared: it may
      be a copied row that is not finished (decided 24.12.2026).
    - A price is from 0 up to what the column holds, with at most 2 decimals.
      The lower limit is one constant, shared with the write API; the model
      has none, so Django admin accepts less.
    - A service and its buffer take at most 24 hours together. The model has
      no upper limit, and a longer service could never be booked.
    - An active service must be bookable: its category is active and at least
      one of its specialists is. Otherwise it is an error on its `active`
      cell; the import never switches a service off by itself. An inactive
      service may have an empty `specialists` cell, and an inactive
      specialist's hours may lie outside the opening hours (see "Hours").
      Apart from that, an inactive row is checked like any other.
    - An active specialist whom no active service lists is a warning.
    - A sheet without rows is an error: a salon always has all three, so it is
      most likely a mistake. An empty WorkingHours is one error too.
  - **Hours** (decided 24.12.2026): OpeningHours has one line per weekday with
    one interval or `off`; WorkingHours one line per specialist, inactive ones
    included, with a column per day holding `off` or intervals separated by
    commas, in any order.
    - An interval is `9:00-18:00` or `09:00-18:00`, with a hyphen, an en dash
      or an em dash, and ordinary or no-break spaces around it. Everything
      else is refused, never guessed: `9-18`, `9.00-18.00`, `9:00`, AM and PM,
      seconds, words, another separator, a trailing comma.
    - The end is later than the start, so there are no hours past midnight.
      Intervals of one day may not overlap, nor touch: two that touch are one
      interval, or a mistyped break.
    - An active specialist with every day off is a warning, not an error: she
      may be on a long leave. So is a salon closed on all seven days, but then
      every working day of an active specialist is an error too: otherwise
      clients could book a closed salon (decided 25.12.2026).
    - An active specialist's hours must lie inside the salon's opening hours
      (decided 25.12.2026, the rule is in "Scheduling", "Specialist hours
      inside the opening hours"). The error is on the specialist's day and
      shows both sets of hours, one per day. A day is compared only when the
      salon's cell, the specialist's cell, their line and their `active` cell
      have no error, so a mistake in the salon's day is reported once. A day
      with two lines in OpeningHours is not compared.
    - Known limitation: `24:00` is refused, because the time columns cannot
      hold it. A salon open until midnight writes `23:59`, and a service that
      would end at 24:00 is then not offered.
  - **Content sheets** (decided 24.12.2026): Gallery, FAQ and Starters
    (`tenants/salon_import/content_sheets.py`). Each may have no rows; the
    sheet itself must be there.
    - Gallery, one row per work. Required: `key`, `service` and `photo` (the
      DB allows an empty main photo). Optional: `specialist`, `before_photo`,
      the focus points of both photos and `show_on_home` (`yes` or `no`,
      empty means no). Rows keep the order of the sheet and are created from
      bottom to top (see "Gallery of works").
    - More than 6 works with `show_on_home` are one error that names the
      rows.
    - A work may name an inactive service or specialist. On the home page a
      work of an inactive service is a warning, since it has no booking
      button there.
    - A specialist who does not perform the work's service is a warning, but
      not when the service is inactive and its `specialists` cell is empty.
    - The same photo in two works is a warning that names the first row,
      whether it is the main or the "before" photo there: one photo can show
      two services. The same file as main and "before" photo of one work is
      an error. File names are compared exactly, letter case included.
    - FAQ: `question` and `answer`, both required, in English whatever the
      salon's languages are, at most 50 rows. A row with a Cyrillic or
      Georgian letter in either text is one warning: it was not translated
      yet (decided 24.12.2026). Other languages in Latin letters are not
      noticed. There is no `active` column: every question of the file is
      active. Two exactly equal questions are an error.
    - Starters: one row per starter with one column per language
      (`text_uk`), required in every enabled language, at most 3 rows. Two
      starters whose texts are exactly equal in every language are an error.
  - **Focus points** (decided 24.12.2026): focus points without their photo
    are a warning, because the extra number breaks nothing. One rule for the
    Salon cover, the specialist photo and the "before" photo of a work.
  - **One mistake, one error** (decided 24.12.2026): a cell that depends on
    another one is judged only when that one could be read. While a
    key of a sheet is wrong, empty or repeated, no reference to that sheet is
    reported as unknown, since it may name that very row; whether an active service is
    bookable is not said while the service, its category or one of its
    specialists has an error in its key or `active` cell; a missing weekday or
    a specialist without a line is reported only when every line of the sheet
    names one that is known. The cost: a second, real mistake may show up only
    on the next run.
  - **Invisible characters** (decided 24.12.2026): a text made only of them
    counts as empty, in every sheet; the reader does this, so a row or an
    unknown sheet with nothing else counts as empty too. In any other text
    they are kept, since some scripts and emoji need them. A key, a reference
    or a photo name that is wrong only because of them is still an error, never
    corrected, but the error says so: the operator would otherwise read that a
    sheet has no key "manicure" while seeing that key there.
  - **Cell values:** the template's input cells are formatted as text,
    because Excel changes phone numbers, times and decimals. A cell can still
    hold a typed value. The reader accepts text and plain numbers and refuses
    the rest, naming the cell: formulas, error values, dates and times,
    booleans, percent-formatted numbers. Merged cells and hidden rows,
    columns and sheets are refused when they hold data. A merge is one error:
    the cells under it count as refused, not as empty, so nothing else is
    reported about them; a merge of explanations only is allowed (decided
    24.12.2026). Text is trimmed and
    a Windows line break becomes an ordinary one; text over 32,767
    characters (Excel's own limit) or with a control character is refused. A
    number never passes through a float: a whole number keeps every digit
    stored in the file, any other number the 15 significant digits Excel
    shows (decided 24.12.2026).
  - **Sheets:** an expected sheet that is missing is an error, and so is an
    unknown sheet with data (a mistyped name would lose its data silently);
    an empty unknown sheet is ignored. So the template has no hidden sheets:
    fixed lists are typed into the dropdown itself, and keys are taken from a
    visible sheet (decided 24.12.2026). A sheet with exactly the name
    `Instructions` is neither required nor unknown: it is skipped, whatever
    it holds, also when it is hidden (decided 24.12.2026).
  - **Template** (decided 24.12.2026): an empty required cell is light green
    and turns white once it is filled; optional cells are white; grey cells
    are filled in already or rarely needed. Required headings also have `*`.
    In the table sheets a required cell turns green only when its row has
    been started.
    - `create_salon_template --languages ka ru en --main-language ka --output
      PATH` writes the file for one new salon. It never touches the database
      and refuses an unknown language, a main language that is not one of
      `--languages` and a file that already exists. Only the operator uses
      it, for the pilot salons.
    - The explanations are in Russian only. All texts are in one module, so
      another language can be added.
    - Codes, required marks, defaults, limits and allowed values come from the
      import's own code; there is no second list. So the explanation of
      `deposit_percentage` says 20 until the default changes in Stage 22.
    - Languages the salon does not use are hidden, and so is
      `specialist_wording` without Ukrainian. The languages, the time zone
      (`Asia/Tbilisi`) and the currency (`GEL`) are filled in and can be
      changed.
    - The lists of `category`, `service` and `specialist` show the keys of the
      other sheets; the `specialists` of a service are typed, separated by
      commas.
    - The sheets are protected without a password, against accidents only;
      rows can be added and deleted.
    - The operator's steps for a new salon are in `docs/ONBOARDING.md`.
  - **Photo checks** (decided 24.12.2026; `tenants/salon_import/photo_checks.py`):
    they find and process every named photo and save nothing.
    - The photos lie next to the workbook, without subfolders. A name must
      equal a name in the folder's listing exactly, letter case included.
      Opening the file by its name is not enough: on a Windows folder the
      container ignores letter case, on Linux it does not.
    - When there is no such file, the error names the nearest one: a name that
      differs only in letter case, in Unicode form (a file named on a Mac may
      have the other form of "й"), in invisible characters or in the kind of
      space, or that has another ending, one more or one less. When the file
      name starts or ends with a space, the advice is to rename the file: the
      reader trims cells, so no cell can hold it. A name the sheet checks have
      already refused gets the same hint in that error, not a second error.
    - Only ordinary files of the folder are opened. A link, a folder or
      anything else under that name is an error, also when it replaces the
      file after the listing.
    - The rules for the photo itself are those of `process_photo`, and its
      error is reported for every cell that names the file. Its own bug
      (`PhotoPipelineBugError`) stops the import instead of blaming the photo;
      an upload still gets the 400 of a damaged file.
    - At most 300 different named photos and 1 GB together, checked before any
      photo is opened. Of a file over 15 MB only the part that would be read
      counts, since it has its own error. Otherwise the row limits would allow
      about 6,000 photos.
    - The processed photos stay in memory for the write, about 25 MB for 100
      photos. Processing them again would double the time, and a file could
      change in between.
    - The same content under two names as main and "before" photo of one work
      is an error, like the same file name there. Anywhere else it is a warning
      that names the first cell.
    - A photo below half of the size we store is a warning with its size and
      the recommended one, by the longest side: cover 1200 px, gallery and
      "before" 800, specialist 400, logo 256.
    - Files, folders and links that no cell names are one warning, because a
      photo was probably forgotten. It gives their number and the first 20
      names; links and other special files are listed apart, with their own
      advice, since a cell may not name them. The workbook, hidden files and
      folders, `Thumbs.db`, `desktop.ini`, Excel lock files and `__MACOSX` are
      ignored. The warning is left out while a photo cell or its whole sheet
      could not be read, or while the reader reports a value in the wrong
      place on a sheet with photos (outside column C, or under a missing,
      unknown or repeated code), since that may be the name of one of them.
  - **Untrusted file:** at most 5 MB, 20 MB unpacked, 2,000 data rows per
    sheet (by position: nothing below row 2002) and 100 columns (decided
    24.12.2026). Both sizes are checked before parsing. A workbook with
    macros or XML entities is refused, and the reader refuses to work when
    `defusedxml` is missing or switched off. Wrong values without an error,
    escaping exceptions and lost data in the reader are always fixed, while
    slowness that only a deliberately crafted file can cause is recorded as a
    known limitation, because the operator runs the command by hand (decided
    24.12.2026). Known today: nearly 20 MB of formatted empty cells or of
    cell styles takes about 10 seconds. A photo name is a bare file name in
    the salon's own folder: no path, no symlink.
  - **Dependencies** (approved 23.12.2026): `openpyxl` and `defusedxml`
    (openpyxl alone does not protect against XML bombs), and `types-openpyxl`
    for type checks in development, under the "Dependency pins" rule.
  - **Photos before the transaction:** every photo is fully processed before
    the import transaction starts, so no lock is held meanwhile. If the
    import then fails, it deletes the new files that no row names.
  - **Locks:** a second import of the same salon is refused at once. The
    import takes the same specialist lock as booking (see "Booking",
    "Creation"), so there is no separate check of bookings after saving.
    Lock rules (decided 23.12.2026): before any check or write, lock all of
    the salon's specialists, inactive ones included, in id order, with
    `select_for_update(no_key=True)`. Never lock the `Salon` row first with
    plain `FOR UPDATE`: a booking holds its specialist and needs a key-share
    lock on the salon at commit, so the two deadlock (reproduced). If the
    guard against a second import uses the `Salon` row, it is
    `no_key=True, nowait=True`.
  - **Where the files live:** salon folders are outside the repo; their
    path is set in `.env` and mounted read-only into the backend container
    (on the server: see register).
- **Django admin stays the fallback, with the safety fixes in "Django
  admin"** (dropdowns limited to one salon, the time zone validated, photo
  fields and the gallery read-only). Salon owners never get Django admin
  (it shows every salon's data).
- **Before the pilot, the salon owner's dashboard (Stage 21) provides** the
  appointments list and in-app notifications for new bookings and
  cancellations, which stay unread until seen. No email or Telegram
  notifications to the salon for now; an external channel is decided after
  talking to pilot salons.
- **Before the pilot, staff can block time for phone/Instagram bookings:**
  specialist, start and end, optional short note. A block hides that time
  from the booking form and from the assistant's availability (same
  scheduling engine), can be deleted, and cannot overlap an existing
  appointment. Full salon-created appointments (with a customer) come after
  the pilot (see "Stage order").
- **Photos are uploaded files in file storage, not URL fields.** For the
  pilot the operator adds them through the import command; owner upload
  through the dashboard comes later. Both use the same upload pipeline, with
  these rules from the start: only JPEG, PNG and WebP (no SVG); the file is
  opened and checked with Pillow, never trusted by name or extension; the
  image is re-encoded and the original is never stored (this also strips
  metadata such as GPS); limits on file size and pixel count; a random file
  name, never the uploaded one; files stored per salon; a photo can be
  attached only to the salon's own objects.
- **Photo storage and processing** (decided 14.12.2026):
  - A file field on the owning object: `Salon` cover and logo,
    `Specialist` photo, the gallery photo and its optional "before" photo.
    The former `Specialist.photo` URL field is replaced and its values
    dropped (no production data). Categories have no photo: the approved
    design shows them as text pills only, so `ServiceCategory.photo` is
    removed with its API output (read and write).
    Every photo write goes through the shared pipeline in `core/photos.py`:
    `process_photo` validates and re-encodes (pure: no storage, no
    database), `set_photo` stores its result, `clear_photo` removes a photo.
    The file field (`PhotoField`) refuses any other write: its `upload_to`
    raises `PhotoWriteOutsidePipelineError`, so `FileField.save()` and an
    upload through a form fail before anything reaches storage.
  - The cover is optional, in the import too (decided 23.12.2026): an
    empty photo field is "" (the column is NOT NULL) and `null` in the API.
  - Input: JPEG, PNG and WebP only; at most 15 MB and 40 megapixels, both
    checked before decoding; animated images are rejected with a clear
    error. EXIF orientation is applied and colours are converted to sRGB
    with the embedded ICC profile before the metadata and the profile are
    dropped.
  - Output, downscaled only (never upscaled or cropped), longest side: cover
    2400 px, gallery and "before" 1600 px, specialist 800 px,
    logo 512 px. Photos are WebP quality 82; the logo is PNG (transparency,
    email clients).
  - Each photo except the logo stores a focus point (x and y in percent,
    default 50/50), set in the import file; pages crop around it (Stage 20).
    The logo has none: it is shown whole.
  - Storage name `salons/<salon id>/<kind>/<32 random lowercase hex>.<ext>`
    (the id, not the slug: a `Salon`'s own id, otherwise the row's
    `salon_id`); the uploaded name is never used. A DB check per photo field
    allows only "" or exactly that name in the row's own salon folder for
    the field's kind: nothing else after the folder (no `..`, no subfolder),
    and the slash after the id keeps salon 5 out of `salons/50/`. In
    development Django serves `/media/` only when `DEBUG`, WebP as
    `image/webp` (registered in the settings: Python 3.12 does not know the
    type, and the browser would download the photo); `media/` is in
    `.gitignore`.
  - Each photo keeps the SHA-256 of its source file as received in
    `<field>_source_sha256` (a text column, "" without a photo); a DB check
    requires 64 lowercase hex digits when the photo is set and "" when it is
    empty. `set_photo` writes nothing and returns "unchanged" when the
    source hash matches the stored one and the stored file exists, so a
    repeated import skips unchanged photos.
  - `set_photo` and `clear_photo` read the stored name and hash, compare and
    save in one transaction with the owner row locked (`SELECT ... FOR
    UPDATE`), so concurrent calls on one row run one after the other and a
    stale instance never skips a changed photo or deletes a file the row no
    longer names. They save only the photo's own columns; `clear_photo` also
    resets the focus point to its default. If that transaction fails, the
    new file is deleted (a new file whose caller's outer transaction rolls
    back stays: see "Orphaned photo files" in the Open items register).
    Intended for block F (decided 23.12.2026): `set_photo` takes a weaker
    lock, `select_for_update(no_key=True)`, so that it does not block the
    foreign key check of a booking; to be proven by a two-connection test.
    That frees bookings only from a salon photo. A specialist photo updates
    the very row booking locks, so it holds up that specialist's bookings in
    any lock mode until it commits (one waits, no deadlock).
  - Replacing or clearing a photo, or deleting the row that holds it (also
    by a cascade or in the admin; agreed 15.12.2026), deletes the old file
    after the transaction commits (`on_commit`, robust: a failed delete
    leaves an orphan file and never breaks the other callbacks). Row
    deletion goes through a `post_delete` receiver connected at startup to
    every model with a `PhotoField`; it uses the name on the deleted
    instance (the stale-instance and deferred-field cases are in the same
    register item).
  - The read API keeps `photo: string | null`. The string is an absolute
    URL from the storage (`MEDIA_URL`, a required env variable, in
    development `http://localhost:<HOST_BACKEND_PORT>/media/`; a startup
    check refuses anything but an absolute http(s) URL with a host), never
    built from the request host:
    Next.js server fetches reach the backend through the internal container
    host. No width or height in the API.
  - Pillow is added under the "Dependency pins" rule.

### Salon look

Decided 13.11.2026.

- **Long-term goal: three ready-made templates** with different page
  structure. After subscribing, the salon owner chooses a template and
  customizes the look in the dashboard. A paid extra service: when no
  template fits, the operator adapts the design for the salon within
  reasonable limits, never a fully unique design (price and scope decided
  later). It is a one-off service, not a feature tier (see "One plan, no
  feature tiers").
- **Pilot: one template,** customized per salon with settings: a palette,
  one of five fixed palettes, each with a light and a dark variant (Бордо і
  крем (default), Мокко і пудра, Шоколад і ваніль, Олива і льон, Вино і
  слонова кістка; the salon does not pick a free colour; decided
  15.11.2026; light or dark is the visitor's choice, not a salon setting,
  decided 03.12.2026, see "Frontend: Design system"), logo, photos
  (cover, specialists), heading font from a small curated set, button shape (fully round (default) or softly
  rounded; decided 23.11.2026, square dropped), which site sections are
  shown (reviews, gallery, team), the home page headline placement (A, the
  first line in the glass card on the cover, default; or B, large heading
  font on the cover above the card; decided 23.11.2026), and how empty works
  and reviews blocks look (hidden, default, or a caption card; decided
  23.11.2026), and how specialists are called in Ukrainian: feminine,
  default ("майстриня", "Майстрині", "Обрати іншу майстриню"), or general
  ("майстер", "Майстри", "Обрати іншого майстра"; decided 28.11.2026). The
  setting matters only for Ukrainian: Russian always uses "мастер" (decided
  24.12.2026). The home page headline (at
  most 60 characters, decided 23.11.2026) and the salon description are
  salon content, so when they have text it must be there in every enabled
  language (see Localization). The headline is always optional, with both
  placements, and so is the cover: all four combinations of cover and
  headline are valid (decided 23.12.2026). Not
  settings: text size (tuned for readability on phones), the booking button
  text (platform text, translated by the platform), the order of blocks
  on the home page, and the "Сайт зроблено на SalonHub" footer, shown on
  every salon site, which the salon cannot turn off (decided 22.11.2026).
  For the pilot the operator sets these through the import
  command; owners do not edit them yet.
- **Look settings fields on `Salon`** (decided 14.12.2026). Values are
  listed in their order, which is also the admin dropdown order; the first is
  the default:
  - `palette`: `bordo-cream`, `mocha-powder`, `chocolate-vanilla`,
    `olive-linen`, `wine-ivory`.
  - `button_shape`: `round`, `soft`.
  - `heading_font`: `yeseva-one`, `playfair-display`, `cormorant-garamond`,
    `prata`, `lora`, `forum`, `montserrat`, `raleway`.
  - `headline_placement`: `card` (A, the first line in the glass card on the
    cover), `cover` (B, large heading font on the cover above the card).
  - `empty_block_display`: `hidden`, `caption`.
  - `specialist_wording`: `feminine`, `general`.
  - `show_reviews`, `show_gallery`, `show_team`: booleans, default on.
  - `home_headline`: translatable `JSONField`, `{}` when unset, at most 60
    characters per language as a DB check
    (`salon_home_headline_max_length_60_per_language`), under the
    completeness rule.

  Every choice field has `choices` plus a DB `CheckConstraint`
  (`salon_<field>_valid`); choices, defaults and constraints are built from
  `tenants/look.py`. The first three keep the names in "Frontend: Design
  system". **Choice labels are the raw keys on purpose** (recorded
  19.12.2026): they match what
  the import workbook will contain. Changing the labels later is a state-only
  `AlterField` with no database change.
- **Allowlists** (decided 14.12.2026). The reference lists are in
  `shared/`:
  - `shared/palettes.json` holds the palettes and the default palette.
  - `shared/salon_look.json` holds the button shapes and heading fonts, each
    with its default.

  Each side keeps its own copy:
  - The backend keeps `tenants/look.py` (the button shapes and heading fonts
    as Python lists, plus the three backend-only lists, which the frontend
    gets as stored values from the profile endpoint) and a byte-identical
    copy, `tenants/palettes.json`, which `tenants/look.py` reads for the
    palettes.
  - The frontend keeps `src/lib/theme/salonLook.ts`.

  Drift tests on both sides compare these copies with `shared/`:
  - The button shapes and heading fonts are compared in order, with their
    defaults.
  - The backend compares the palette list in order; the frontend compares
    it as a set, with the default.
  - A missing `/shared` mount fails the tests, never skips them.

  Nothing reads `shared/` at runtime. The palette CSS generated from
  `shared/palettes.json` is committed, so production builds need no
  `shared/` either.
- **Salon APIs** (decided 14.12.2026; the exact key lists, the cover, logo
  and focus point in the profile, and the caching rule recorded 19.12.2026).
  Both reads are public (no
  authentication), GET only. Both serialize `request.salon`, the row the
  tenant middleware already loaded, never a URL argument and never a second
  fetch of the salon. Salon-info costs one query, that Salon lookup. The
  profile costs a fixed number of queries, never one per row (decided
  19.12.2026): the reused Salon row costs nothing extra, and one query
  reads the opening hours, so two in all (implemented 21.12.2026).
  - **Salon-info, `GET /api/v1/salons/<slug>/`:** the frontend proxy reads it
    on every page view, so it stays narrow. It returns exactly `name`,
    `currency`, `assistant_enabled`, `assistant_starters`, `main_language`,
    `enabled_languages`, `palette`, `button_shape`, `heading_font`. The
    languages and the three look values are raw keys that never change with
    `?lang=`.
  - **Profile, `GET /api/v1/salons/<slug>/profile/`** (route
    `tenants:salon-profile`): the page content. It returns exactly `about`,
    `home_headline`, `cover`, `cover_focus`, `logo`, `show_reviews`,
    `show_gallery`, `show_team`, `headline_placement`,
    `empty_block_display`, `specialist_wording`, `contacts`, `address`,
    `how_to_find_us`, `map`, `opening_hours`. It does not repeat the name,
    look keys or languages, which stay in salon-info.
    - `about` and `home_headline` resolve for `?lang=` like `name` (see
      Localization, "Read API"), `""` when empty.
    - `cover` and `logo` are absolute URLs from `MEDIA_URL`, `null` when
      empty.
    - `cover_focus` is `{"x", "y"}` in percent, `null` without a cover.
    - Block D's five keys (decided 19.12.2026, implemented 21.12.2026 in
      `SalonProfileSerializer`): `contacts`, `address`, `how_to_find_us`,
      `map`, `opening_hours`.
      - `contacts` is an object with the fixed keys `phone`, `whatsapp`,
        `telegram`, `viber`, `instagram`, `facebook`; each is
        `{"value", "url"}`, or `null` when that contact is empty. For the
        three numbers `value` is the `phonenumbers` international format,
        for the account names the stored name as is, without `@` (decided
        21.12.2026); `url` is the link from "Contact fields on `Salon`",
        built by `tenants/contacts.py`.
      - `address` and `how_to_find_us` resolve for `?lang=` like `name`,
        `""` when empty.
      - `map` is `null` without coordinates, otherwise `{latitude,
        longitude, google_maps_url, apple_maps_url}`, the links from "Map
        location". The coordinates are JSON numbers, not strings: they are
        not money. The links are built from the stored `Decimal`s, the
        numbers are only the JSON values. `Salon.name` is translatable, so
        the Apple Maps label is the name resolved for `?lang=`.
      - `opening_hours` is `null` when the salon has no `OpeningHours`
        rows (the page hides the block), otherwise the open days ordered
        by weekday, each `{"weekday": <0-6, 0 = Monday>, "opens":
        "HH:MM", "closes": "HH:MM"}`. They are read through the salon's
        reverse relation, whose manager is the tenant-scoped default one.
      - No time zone key: where "open now" is computed stays a Stage 20
        item in the Open items register.
  - **No `Cache-Control` on either read.** If caching is added later, the
    cache key must include the slug and the language.
- **Photos on the site:** specialist photos (replacing the grey placeholder)
  and the salon cover. Categories have no photos (decided 14.12.2026: the
  approved design shows them as text pills only). Services have no photos: a list where only some services have a
  photo looks uneven, so the service list stays consistent without images.
- **Contacts and specialists on the site** (decided 14.11.2026, contact set
  and storage 14.12.2026): a fixed set of contacts, each a separate
  optional field: phone, WhatsApp, Telegram, Viber, Instagram, Facebook;
  an empty one is not shown. Email is not a customer contact
  (`Salon.contact_email` stays alerts-only). Each is stored as a number or
  account name, never as a link; the backend builds the links, and the
  import normalises the input (for example `@name` or
  `instagram.com/name`) or rejects it. The former `Salon.instagram_url` was
  replaced by an Instagram account name (implemented 20.12.2026).
  "Звʼязатися" shows only the filled contacts, and when only one is filled
  the button acts on it directly. The contacts
  block has the address (translatable), a map location as coordinates
  (latitude, longitude; the backend returns ready Google Maps and Apple
  Maps links) and an optional "how to find us" hint (translatable, at most
  200 characters). Each specialist has a role (e.g. "стилістка,
  колористка"), translatable like the bio, at most 60 characters, required
  by the import.
- **Contact fields on `Salon`** (decided 19.12.2026), each optional, `""`
  when empty. Each format is a field validator plus a DB check, except the
  three numbers, which `Salon.clean()` checks and normalises (agreed
  20.12.2026: a validator can't rewrite the value); the links
  are built by pure functions in `tenants/contacts.py`.
  - `phone`, `whatsapp`, `viber` (implemented 20.12.2026 with their links;
    profile keys implemented 21.12.2026): E.164 (e.g. `+995555123456`).
    Three separate fields because a salon may call from one number and chat
    from another. Validated and formatted with the `phonenumbers` library, a
    new backend dependency added under the "Dependency pins" rule; the
    parse and format helpers are `tenants/phone_numbers.py`. `Salon.clean()`
    normalises input with a leading `+` and digits in any spacing to E.164
    and refuses, with the error on that field, input without the `+` (no
    country is guessed) or a number the library calls invalid. The DB checks
    `salon_phone_format`, `salon_whatsapp_format` and `salon_viber_format`
    enforce only the E.164 shape: `+`, a first digit 1-9, 8 to 15 digits in
    all, or `""`. The value shown in the profile and in emails is the
    library's international format. Links: `tel:<E.164>`,
    `https://wa.me/<digits>` (opens a WhatsApp chat),
    `viber://chat?number=<E.164, URL-encoded>` (opens a Viber chat).
    Known (recorded 22.12.2026): a `phonenumbers` upgrade may stop
    accepting a stored number; that salon's next admin save then shows an
    error on the field.
  - The three account names (implemented 20.12.2026 with their links;
    profile keys implemented 21.12.2026) are stored exactly as given: the model
    never normalises them, and a pasted URL or `@name` is refused. Each
    pattern is defined once in `tenants/contacts.py` and used by both the
    field's `RegexValidator` and its DB check (`salon_telegram_format`,
    `salon_instagram_format`, `salon_facebook_format`). The columns are
    `CharField(64)`, wider than the limits, which live in the patterns only
    (agreed 20.12.2026): a varchar limit would refuse an over-long value
    with "value too long" before the named check runs, the same reason the
    photo source hashes are text columns with their shape in a check.
  - `telegram`: a username only, 5 to 32 characters of `A-Z a-z 0-9 _`,
    starting with a letter and not ending with `_`; link
    `https://t.me/<name>`.
  - `instagram`: 1 to 30 characters of `a-z 0-9 . _`, lowercase only
    (the model refuses uppercase and never lowercases it, agreed 20.12.2026;
    the import lowercases it first, decided 24.12.2026), no leading,
    trailing or double dot; link `https://www.instagram.com/<name>/`.
  - `facebook`: a page username or a numeric id, `[A-Za-z0-9.]{5,50}`;
    link `https://www.facebook.com/<value>`. A numeric id has its own test.
  - Input normalisers (`@name`, pasted profile URLs) belong to the import, not
    to the model (`tenants/salon_import/contacts.py`; rules in "Salon
    onboarding", "Salon sheet values").
  - Migration: there is no Instagram URL parser. A data step (implemented
    20.12.2026, in `tenants` migration 0016) refuses to run, listing the
    salon ids, while any `instagram_url` is non-empty; then the field is
    removed. Another data step (implemented 20.12.2026, in
    `tenants` migration 0015) removes the spaces from existing phone values
    before the checks are added; anything still not in the E.164 shape makes
    the new DB check fail the migration.
- **Map location** (decided 19.12.2026): `latitude` and `longitude` are
  decimals with 6 decimal places, both set or both empty, each within its
  range (-90 to 90, -180 to 180), all three as DB checks. Implemented
  20.12.2026: `DecimalField(8, 6)` and `DecimalField(9, 6)`, null when
  empty; the ranges also as field validators, so the error lands on the
  field; the checks `salon_latitude_range`, `salon_longitude_range` and
  `salon_coordinates_both_or_neither`, the last with the message "Enter
  both latitude and longitude, or leave both empty." (agreed 20.12.2026:
  model validation shows a check's message in the admin form, and the
  default one names the constraint). The links are
  Google Maps `https://www.google.com/maps/search/?api=1&query=<lat>,<lng>`
  (the query encoded) and Apple Maps
  `https://maps.apple.com/?ll=<lat>,<lng>&q=<salon name resolved for
  ?lang=, encoded>`; the coordinates are formatted from the `Decimal` with
  6 decimals, never through a float. The link builders in
  `tenants/contacts.py` (implemented 20.12.2026, encoding agreed the same
  day) take the stored values, the map ones the coordinates and, for Apple
  Maps, the label as a plain string; an empty value or missing coordinates
  give None. Every contact value and the label is percent-encoded with only
  unreserved characters kept (a space is `%20`), even though the validators
  already restrict the contacts:
  the `+` stays in `tel:`, `wa.me` drops it, Viber encodes it as `%2B`; the
  comma between the coordinates is `%2C` in Google's query and a plain
  comma in Apple's `ll=`. On the page (Stage 20 design): an
  embedded map plus one "open in maps" button that opens a small choice of
  Google Maps and Apple Maps; Apple Maps is hidden on Android, and both are
  shown when the platform cannot be detected. There is no separate route
  action: both links open the salon's place, not directions, and the
  customer starts a route inside the maps app (route links to Apple Maps
  with coordinates are unreliable). The backend always returns both links.
- **The "how to find us" hint** is `Salon.how_to_find_us` (field name and
  JSON key, decided 19.12.2026, implemented 20.12.2026): translatable, at
  most 200 characters per language
  (`salon_how_to_find_us_max_length_200_per_language`). The address is
  translatable too, at most 255 per language
  (`salon_address_max_length_255_per_language`, implemented 20.12.2026).
  Both are under the completeness rule and edited in the Salon admin's
  Contacts fieldset as JSON, like the other translatable Salon fields. The
  email footer and `get_salon_info` resolve the address with the usual
  fallback, and so does the profile endpoint for both (implemented
  21.12.2026), and `get_salon_info` resolves `how_to_find_us` the same way
  (implemented 21.12.2026, D7).
- **`Specialist.role`** (decided and implemented 19.12.2026): a
  translatable `JSONField`, `{}` allowed in the DB (the import will
  require it), at most 60 characters per language as the DB check
  `specialist_role_max_length_60_per_language`, under the completeness
  rule. `SpecialistWriteSerializer` takes the full dict and its
  `validate_role` refuses a longer text with a 400 on `role` (the DB check
  alone would surface as a 500); `SpecialistReadSerializer` returns it
  resolved for `?lang=`, `""` when empty, in the specialists list and
  detail. Not in the availability specialists endpoint in Stage 19
  (whether the booking step shows it is a Stage 20 design question).
  `get_specialist_info` returns it like the bio (implemented 21.12.2026,
  D7).
- **Opening hours** are salon content (decided 14.12.2026), see
  "Scheduling".
- **Gallery of works, a new site section required before the pilot:** a grid
  of photos of finished work (nails, hair, brows), each opening large on
  tap. Each photo is linked to one of the salon's services (required, chosen
  from the list, not free text) and optionally to a specialist; its category
  comes from the service (decided 14.11.2026). A photo can have a second
  "before" photo, shown as a before/after slider, and a "show on home page"
  flag (at most 6; when none is flagged, the 6 newest are shown; decided
  14.11.2026). The works page filters by category and by specialist, and a
  specialist's page shows the works linked to that specialist; the pilot
  template has no separate category pages. "Записатися на цю послугу" in
  the large view is hidden when the service is disabled. Gallery photos go through
  the same upload pipeline as all photos; for the pilot the operator adds
  them through the import command. Decided 14.12.2026: the service FK is
  `PROTECT` and the specialist FK `SET_NULL`, both with the same-salon
  composite FK guard; when the specialist is inactive the photo stays, her
  name is not shown and she is not in the specialist filter; "newest" means
  time added, and the gallery is sorted newest first; the at-most-6 rule is
  checked by the import, not the DB; photos have no captions (the service
  name, and the specialist if any, label each photo). Model and API decided
  22.12.2026, implemented 23.12.2026:
  - **Model:** `GalleryItem` in its own `gallery` app, because it depends on
    both `catalog` and `specialists` and belongs to neither. Fields:
    `service`, `specialist` (nullable), `show_on_home` (default off),
    `photo` and `before_photo`, each photo with its own focus point and
    source hash, under the photo kinds `gallery` and `before`. Ordering
    `-created_at, -id`; one index on `(salon, -created_at, -id)`; the
    `(id, salon)` unique constraint; four checks per photo (focus x range,
    focus y range, a hash exactly when there is a photo, the path in the
    row's own salon folder for that kind). Deleting a specialist nulls only
    `specialist`, never `salon`: Django runs that update, and the composite
    FK is not checked while `specialist` is null.
  - **The main photo may be `""` in the DB:** `set_photo` needs a saved row,
    so a row exists for a moment without its photo. The API never returns or
    counts such a row, and takes no filter option from it.
  - **Endpoints:** three, under `/api/v1/salons/<slug>/`, public (no
    authentication), GET only, no detail endpoint. Separate because the home
    page does not need the filters and the filters do not change from page
    to page. Query counts exclude the middleware's salon lookup.
    - `gallery/?category=&specialist=&page=&page_size=`: the standard page
      (20, max 100); `count` follows the filters. Two queries.
    - `gallery/home/`: a plain list of 0 to 6 works. One query.
    - `gallery/filters/`: `{"categories": [{id, name}], "specialists":
      [{id, name}]}`, only active ones with at least one work the API
      returns; the two lists do not narrow each other. Same order as in the
      categories and specialists endpoints: categories by `ordering, id`,
      specialists by `created_at, id`. Two queries.
  - **One work** is `id`, `photo`, `photo_focus`, `before_photo`,
    `before_photo_focus`, `service` (`{id, name, is_active}`) and
    `specialist` (`{id, name}` or `null`). Photos are absolute URLs, a focus
    is `{"x", "y"}` in percent; without a "before" photo both its keys are
    `null`. Names resolve for `?lang=`.
  - **Order:** `-created_at, -id` in the list and on the home page; `id`
    breaks ties. The import creates rows from the bottom of the sheet to the
    top, so the top row is shown first and new works are added at the top.
    Reordering existing rows does not change their order on the site; the
    template says so (decided 23.12.2026).
  - **Home selection:** the flagged works only, even when fewer than 6; when
    none is flagged, the 6 newest. If more than 6 are flagged (the DB does
    not prevent it), the 6 newest flagged.
  - **Inactive service:** the work stays, with the service name and
    `service.is_active` false. The booking button follows only this flag,
    not the category, as booking does.
  - **Inactive category:** its works stay in the unfiltered list, but it is
    not a filter option and filtering by it gives an empty list.
  - **Inactive specialist:** `specialist` is `null`, the same as when none is
    set; filtering by her id gives an empty list.
  - **Filter ids:** an unknown id, another salon's id and an inactive row's
    id give the same 200 with an empty list, so they cannot be told apart.
    Too large and non-numeric values follow the shared id parser (see
    "Catalog API").
  - **Specialist who no longer performs the service:** the work still shows
    her; the booking page already has a notice for this pair. The import
    warns about such a work and does not refuse it (decided 23.12.2026).
  - **`show_gallery` off:** the API still answers. The flag is a display
    setting, not a privacy control.
- **The design system is built on variables** (colour, font, button shape,
  and the visitor's light/dark), so the per-salon settings plug into every page and further
  templates can be added later without reworking the pages.
- **After the pilot:** templates 2 and 3, the order of blocks on the home
  page, a look editor in the owner's dashboard, and the paid
  design-adaptation service.

### Marketing site

Decided 13.11.2026.

- **Before the pilot: a simple one-page site on the apex domain** (a business
  card). No prices, no sign-up, no subscription payment (self-signup comes
  after the pilot).
- **Content, top to bottom:** header with the SalonHub logo, language
  switcher (the same four languages) and a contact button; hero with a short
  headline, one line of explanation, "See the demo" (opens the BellaBeauty
  demo salon) and "Write to us"; 5-6 benefits (online booking 24/7 only into
  free time; an AI assistant answering customers in their language; a site
  in four languages; the salon's own look with colours, logo, photos and a
  gallery of works; an owner dashboard with bookings, notifications and time
  blocks; no commissions, and the customers belong to the salon); "How it
  works" in 3 steps (the salon sends its data, the operator sets up the
  site, customers book); phone screenshots of the demo (home, booking,
  assistant); the offer for first salons (free first month, founding salon
  terms, no amounts); a short FAQ for owners (setup time, leaving at any
  time, phone bookings, languages); footer with contacts and the privacy
  policy link.
- **The FAQ answer about leaving matches the refund rule:** the salon can
  leave at any time, the paid period runs to its end, and the salon can
  export its customer base.
- **Language:** the visitor's browser language if it is one of the four
  platform languages, otherwise English. The salon main-language rule does
  not apply (the apex site has no salon).
- **Contact channels:** WhatsApp, Telegram, Viber, a Georgian phone number
  and email. The main "Write to us" button leads to one primary channel; the
  full list is in the contacts block.
- **No testimonials before the pilot;** they are added after it, from
  founding salons.
- **The BellaBeauty demo salon is filled in Georgian** (and every language
  the marketing site offers) before it is shown to Georgian owners.

---

## Catalog and specialists

### Catalog API

- CRUD over `ServiceCategory` and `Service` under
  `/api/v1/salons/<slug>/{categories,services}/`, id-keyed (no slugs),
  paginated (page 20, max 100).
- **Reads are public (`AllowAny`); writes need `IsSalonStaff`** for the
  resolved tenant.
- **Soft delete only:** `DELETE` sets `is_active=False` (204). A category
  with active services refuses (`CategoryHasActiveServicesError`, 409).
  Deactivating a service with appointments is allowed: appointments snapshot
  price and deposit.
- **`include_inactive=true`** is a staff-only read privilege, scoped to the
  staff member's own salon; against another salon it silently returns the
  public result. It has no effect on writes.
- **`?category=<id>`** filters services; `?search=` matches every supported
  language key of the JSON name (OR over `name__<lang>__icontains`). A
  search with a NUL character gives an empty list: PostgreSQL text cannot
  hold one, so no name can match (implemented 23.12.2026).
- **Id filters in query parameters share one parser,**
  `core/query_params.py` (decided and implemented 22.12.2026): this
  `?category=`, `?service=` of the specialists list and both gallery
  filters. Only ASCII digits are an id (`isdigit()` alone accepts `²`, which
  `int()` refuses). Three outcomes:
  - an id: the list is filtered by it;
  - `NO_FILTER`, a missing or non-numeric value: the parameter is ignored;
  - `NO_MATCH`, a number too large for the id column: an empty list, like an
    unknown id, never the unfiltered one.

  The last two are markers, not `None` or a number, so a caller that forgets
  one gets a `TypeError`, not a wrong list. The assistant's tools read ids
  sent as text with the same parser; there both markers give `not_found`.
- **DRF drops the automatic `(salon, X)` uniqueness validator** (see
  `CLAUDE.md`): every such constraint needs an explicit `validate_<field>`
  plus the `UniqueViolation → 400` backstop in
  `core.exceptions.exception_handler`. The handler catches only
  `UniqueViolation` and `ExclusionViolation` (by `isinstance(__cause__)`);
  every other `IntegrityError`, including a composite-FK
  `ForeignKeyViolation`, stays a loud 500, so the clean 400 for a bad FK
  always comes from the serializer's tenant-scoped queryset.
- **Per-language uniqueness of names:** each model has one functional unique
  constraint per supported language, `(salon, NULLIF(name->>'<lang>', ''))`,
  inactive rows included, with an
  explicit `output_field=TextField()` on `NullIf` (without it Django's
  Python-side `UniqueConstraint.validate()` fails on admin saves). Untranslated
  languages never collide. The serializer error stays generic ("A category
  with this name already exists."), not naming the language.
- `Service.description`: optional and translatable (see Localization). The
  read serializers (`ServiceReadSerializer` and specialists'
  `ServiceWithPricingSerializer`) share `catalog.serializers.resolve_description`,
  which gives `null` for no text in the resolved language. The write
  serializer's `validate_description` runs `validate_translatable`, then the
  600-character check per language. Both that check and the DB constraint
  exist because `core.exceptions.exception_handler` turns only
  `UniqueViolation` into a 400: with the DB check alone, an over-long text
  through the API is a 500.
  Categories have no photo, and the category API has no `photo` in reads
  or writes (decided 14.12.2026, see "Salon onboarding").

### Specialists

- **`Specialist.is_active` means employment status only,** not availability.
  Temporary absence is `TimeOff`. Inactive specialists are hard-excluded from
  slot computation (a former employee has no `TimeOff`).
- **No `unique(salon, name)` on `Specialist`:** two people can share a name.
- **Deactivating a specialist with future non-cancelled appointments is
  refused (409)** with `{future_appointment_count, future_appointment_ids}`.
  "Future" means `end_datetime > now()`; "still expected" reuses booking's
  `ACTIVE_APPOINTMENT_STATUSES`. The salon import applies the same rule and
  lists the bookings (decided 14.12.2026). Revisit with the conflict flow
  (after the pilot).
- **`?service=<id>`** filters specialists to those who perform the service
  (server-side, so it works past page 1).
- **Read serializer:** `name`, `bio` and `role` resolved for `?lang=`
  (see "Salon look", `Specialist.role`); `photo`; `services` as nested `{id, name}`;
  `services_detail` (name, duration, price, description) for booking
  step 2, as a separate field so `ServiceMiniSerializer` stays minimal;
  `average_rating` (null when no reviews, never 0) and `review_count`.
  Ratings come from one queryset annotation shared with the assistant, kept
  separate from the `services` prefetch (a join on two reverse relations
  would inflate the counts).
- **`many=True` tenant-scoped relations** rebind
  `child_relation.queryset` (see `CLAUDE.md`).
- **Specialist ↔ Service** is an explicit `SpecialistService` through model,
  so the pairing carries composite tenant FKs on both sides. One shared
  helper checks the link; booking, the slots endpoint and the assistant
  tools all use it.

---

## Scheduling

The availability engine: pure slot computation in `scheduling/services.py`; only the `_fetch_*`
functions touch the ORM and need tenant context.

- **Open windows** = `WorkingHours` (overlapping rows merged first) minus
  `TimeOff` minus each appointment's `[start, blocked_until)`. Windows are
  built per calendar date with DST-aware `zoneinfo`, never a fixed offset.
- **Strict grid:** each window is walked from its start in
  `slot_granularity_minutes` steps; a candidate is kept while
  `start + duration + buffer <= window end`. No off-grid last slot.
- **Booking window:** candidates before `now + min_lead_time_hours` or past
  `max_advance_days` are dropped silently (a past `date_from` is not an
  error, it just yields nothing).
- **`granularity <= 0` or `occupied <= 0` raise
  `InvalidSteppingParametersError` (500):** misconfiguration, and the naive
  loop would hang. The DB checks on granularity and duration (see
  "Business rules") keep them out at the source. A duration longer than every
  window returns an empty list.
- **"Any specialist" = at least one qualified active specialist is free.**
  Query count is about `1 + 3*N` (accepted). Which specialists are free at a
  chosen time is a second, separate lookup
  (`GET .../availability/specialists/`).
- **`salon` is an explicit argument, never derived from the specialist**
  (no hidden lazy query). It is checked: the specialist's and the service's
  salon must equal it, otherwise `ValueError` (not `assert`). The "any" path
  checks the service up front and each specialist as used. The composite FK
  stays as the last line of defence for a direct save.
- **Buffer at shift end must fit inside the specialist's own window** (the
  salon's opening hours are not used by the engine, see below).
- **Does a period fit the working hours** (decided 24.12.2026):
  `period_fits_hours` answers it for one specialist, with the same window
  computation as the slots, so the import and booking read the hours the same
  way. It takes the hours as objects, saved or only planned, and makes no
  queries. It does not know whether the specialist is active: deactivation
  has its own rule (see "Salon onboarding").
  - The period must lie inside one interval of the hours (joined where they
    overlap or touch) minus time off, in the salon's time zone. For a booking
    it ends at `blocked_until`, so the buffer counts.
  - The salon's opening hours are not part of it: booking does not use them,
    and the import refuses an active specialist's hours outside them, so a
    booking that fits the specialist's new hours also fits the salon's.
  - The slot grid is not part of it: when hours move from 9:00 to 9:10, a
    booking at 10:00 is off the new grid but still in working time, and
    refusing the change would be wrong.
- **23:59 is not midnight** (known limitation): with hours until 23:59, a
  service of 75 minutes with its buffer cannot start at 22:45, because it
  would end at 24:00. With hours 20:00-23:59 and a 15-minute grid the last
  start is 22:30. Hours from 00:00 on the next day do not help.
- **Salon opening hours are content only** (decided 14.12.2026): weekly,
  one interval per weekday; a missing weekday means closed; closing is later
  than opening (DB check, no overnight hours). Availability is still
  computed from specialist working hours only, which the import and Django
  admin keep inside the opening hours (the last point here).
  Storage (decided 19.12.2026): a separate tenant-scoped model
  `OpeningHours` with `salon`, `weekday` (0 = Monday to 6), `opens` and
  `closes`; `UniqueConstraint(salon, weekday)` for one interval per
  weekday, a check `opens < closes`, a check that `weekday` is 0-6, and
  whole minutes only (seconds and microseconds 0), with no 5-minute rule.
  In Django admin it is an inline on the Salon. Implemented 20.12.2026 in
  `tenants` (migration 0019), check names and messages agreed the same day:
  `openinghours_salon_weekday_uniq` ("This salon already has opening hours
  for this weekday."), `openinghours_opens_before_closes` ("Closing time
  must be later than opening time."), `openinghours_weekday_0_to_6`,
  `openinghours_opens_whole_minutes` and `openinghours_closes_whole_minutes`.
  The weekday range (choices) and whole minutes (a validator) are also field
  checks, so their errors land on the field. The whole-minutes checks
  compare each time with itself truncated to the minute: Django's `second`
  lookup truncates to the second on PostgreSQL, so it would let
  microseconds through. `DayOfWeek` moved to `core.models` (agreed
  20.12.2026), re-exported by `specialists.models`, so `tenants.models`
  never imports from `specialists`. The inline follows the tenant-scoped
  admin pattern (rows from `unscoped_objects`, `TenantBoundModelForm`)
  plus what it needs on top. Its formset binds the parent salon (a
  sentinel id on the add page) while Django builds each row's hidden `id`
  field from the scoped default manager (without it the page raises), so a
  posted id of another salon's row gets a visible error, except on a row
  ticked for deletion, whose errors Django drops; Django's formset,
  narrowed to the parent, never edits or deletes that row in any case. Its
  form binds the same sentinel for an unsaved salon (Django's constraint
  validation touches the scoped manager even for a skipped constraint).
  The sentinel is salon id `-1`; `Salon`'s check `salon_id_positive`
  (`id > 0`, agreed 20.12.2026) makes sure no real salon can ever hold
  it, even through a hand-set id, since a salon with that id would hand
  its rows to every new salon being validated. The form also
  checks a new weekday against the salon's saved rows (`unscoped_objects`
  with an explicit salon filter, the constraint's message): Django leaves
  the inline foreign key out of model validation, so its own check of
  `(salon, weekday)` only compares the submitted rows among themselves.
  Known edge: freeing a weekday and taking it again in the same save
  (deleting a row, or moving it to another weekday, and adding a row for
  that weekday) is refused, though the DB would accept it; change the
  times in the existing row instead. Saving in two steps works only while no
  active specialist works that day, since the first step closes it (see the
  last point here). Known race: two admin saves at the same moment can both pass the
  form check, and the DB constraint then refuses the second with a 500,
  as with Django's own uniqueness checks. The plural name "opening hours"
  is `Meta.verbose_name_plural` (agreed 20.12.2026). Rejected: 14 time
  fields on `Salon` (rigid if the shape changes later) and a `JSONField`
  (no clean DB check). The profile endpoint's `opening_hours` key: see
  "Salon look", "Salon APIs".
  - **Specialist hours inside the opening hours** (decided 22.12.2026,
    details 23.12.2026 and 25.12.2026): every interval of an active
    specialist's working hours must lie inside the salon's interval on that
    weekday; equal edges fit, and on a closed day only a day off does. The
    rule and its message are written once, in `specialists/hours.py`, for the
    import (see "Salon onboarding", "Hours") and Django admin. Booking and
    the slots do not use it.
    - **In Django admin** it is checked when working hours are added or
      changed, when the salon's opening hours change, and when a specialist
      becomes active again. The salon's page checks the hours as they will be
      after saving and names each specialist and day.
    - **Inactive specialists are ignored,** in the import too: the old hours
      of a former employee must not block shortening the salon's day. That is
      why reactivation is checked. The staff API does not check it yet (see
      register, Stage 21).
    - **A salon without any opening hours:** the admin skips the rule, since
      they were not entered yet; the import requires them. The first opening
      hours entered are checked against the whole week, because a day left
      out becomes a closed day. A salon imported as closed all week has no
      rows either, so the admin skips the rule for it, while the import
      refuses its working days.
    - **Hours that are already outside** do not block other changes: only the
      weekdays and the row that a save changes are checked, and those must
      then fit completely, not just come closer.
    - **No lock:** two admins saving at the same moment (one shortens Monday,
      the other adds Monday hours) can both pass. No booking breaks, and the
      next change of that row, or of the salon's hours on that day, reports
      it.
- **"Is this start offered"** is one shared function used by booking and the
  assistant.
- **Slots endpoint:** one `GET` with service, date range and optional
  specialist; returns salon-local ISO times. An inactive specialist returns
  `200 []`; an active specialist who does not perform the service returns
  400 `SPECIALIST_DOES_NOT_OFFER_SERVICE`; inactive or unknown services are
  rejected like unknown ids (only active services are bound).
- Read-only helpers `no_free_start_reason` and `day_schedule` explain empty
  results for the assistant (see "AI assistant: backend").

---

## Booking

### Creation

- **One transaction:** lock the specialist, check everything under the lock,
  create the appointment in `PENDING_PAYMENT` with `hold_expires_at`. The
  last guard against double booking is a Postgres exclusion constraint on
  `(specialist_id, tstzrange(start, blocked_until))` for active statuses;
  a violation returns 409 `SLOT_NO_LONGER_AVAILABLE`. The constraint stays
  although booking locks: it holds even if a future path forgets to lock.
- **Specialist lock** (decided 23.12.2026): `create_appointment` takes
  `select_for_update(no_key=True)` on one specialist, because the constraint
  sees only other appointments, not working hours changed at the same
  moment. `soft_delete_specialist` takes the same lock before its check for
  future bookings, the salon import will take it (rules in "Salon
  onboarding", "Locks"), and so will the Stage 21 time blocks.
  - **Mode.** `FOR SHARE` lets two bookings of one slot run together, and
    they can deadlock on the constraint (a 500 instead of a 409, reproduced).
    Plain `FOR UPDATE` also blocks the foreign key checks of every row that
    references the specialist.
  - **Fresh reads.** After the lock, the service and salon are read again and
    replace the objects the caller passed. The specialist is locked without
    a join: after a wait Postgres returns the locked row as it is now, but
    joined rows as they were before. Service and salon come from one query,
    so the price and the currency are from one snapshot.
  - **New values are accepted.** A price, currency, deposit percentage or
    duration that changed while the booking waited is stored as it is now.
  - **Lock order:** Account, Customer, one Specialist, insert. A booking
    never holds two specialists.
  - **It depends on `READ COMMITTED`,** the Postgres default, where each
    query after the wait sees what was just committed. At `REPEATABLE READ`
    a booking that waited would silently check the old rules, or fail with a
    serialization error if the specialist's own row was changed. A test pins
    the level.
- **`now` is an explicit parameter with no default,** read once in the view.
- **Checks in `create_appointment`,** all under the lock, in this order: the
  specialist and the service exist, the service is active (400
  `SLOT_NOT_OFFERED`); the specialist performs the service (400
  `SPECIALIST_DOES_NOT_OFFER_SERVICE`); no active appointment overlaps (409
  `SLOT_NO_LONGER_AVAILABLE`); the start is offered, which includes the
  specialist being active (400 `SLOT_NOT_OFFERED`); then the insert.
- **A taken slot is 409 for a chosen specialist** (decided 23.12.2026),
  whether it was taken before the request or in a race. That is why the
  overlap check runs before the "offered" check, which leaves out taken times
  too and would answer 400.
- **"Any specialist"** picks, among specialists free at that time, the one
  with fewer appointments that day; ties are broken randomly (injectable
  random source for tests). The customer learns the specialist only at
  confirmation. The list is computed without a lock and is only a hint: the
  specialists are tried in that order, one lock at a time, and any refusal
  under the lock (taken, not offered, no longer performs the service) moves
  on to the next and releases the lock. If all refuse: 409 when at least one
  was taken, otherwise 400 `SLOT_NOT_OFFERED`. When nobody was free from the
  start it stays 400 (decided 23.12.2026).
- **Extract to `services.py` when a second caller appears,** not
  speculatively.
- **`Appointment.source`:** `direct` (default) or `assistant`, accepted from
  both booking endpoints, any other value 400. Client-supplied and for
  analytics only: it must never affect money, discounts or access.
- **`language`** (decided 11.11.2026, guest endpoint only since
  30.11.2026): optional on the guest booking endpoint. Allowed values are
  `SUPPORTED_LANGUAGES`, anything else 400. When missing, the stored
  `Customer.preferred_language` is left unchanged: a booking is never
  blocked over it. Which Customer it may overwrite: see Identity. An account
  booking never writes a language (see Identity).
- **In a demo salon the booking endpoints create nothing** (see "Demo
  salon").

### Guest booking (`POST bookings/`)

- Public. The service layer get-or-creates the `Customer` by
  `(salon, email)`. Response 201 includes the raw guest token so the
  frontend can go straight to payment; the `BOOKING_CREATED` email is the
  recovery path.
- `language` is written only to a Customer with no linked Account, the same
  rule as name and phone (see Identity).

### Account booking (`POST appointments/`)

- Authenticated by the project defaults. Order of checks: authentication
  (401), then unverified Account → 403 `email_not_verified`, identical
  whether or not a Customer exists for that email (anti-enumeration), then
  body validation (400), then one transaction.
- **Customer email always comes from `request.user.email`,** never the body.
  `customer_name` and `customer_phone` are required only when no Customer is
  linked yet; with a linked Customer they are ignored and never overwrite it.
  It never writes the language: the account holder's stored language
  changes only by their own choice (see Identity). A `language` sent anyway
  is ignored like any undeclared key, not a 400 (decided 01.12.2026), so a
  browser still running an older frontend keeps booking.
- **Inside the transaction the Account row is locked
  (`select_for_update`)**, so two simultaneous first bookings converge on one
  Customer. With no linked Customer: get-or-create by `(salon, account.email)`
  and link it.
- No guest token is issued. 201 with the same appointment shape as the guest
  endpoint, minus the token.
- No throttling on either booking endpoint (see register).

### Guest token

- **Signed value, only its SHA-256 stored** (`GuestAccessToken.token_hash`):
  a DB dump must not hand out working links. Lives in `booking`.
- **The signature is deterministic** (`signing.Signer` over
  `{"appointment_id": id}`, no timestamp or nonce), because emails re-derive
  the raw token from the id. Adding a timestamp would invalidate every stored
  hash. Other apps call `derive_guest_token` rather than rebuilding the
  signed value (salt and payload stay private to `booking.guest_tokens`).
- **Expiry 30 days after `end_datetime`.** Viewing and cancelling are
  separate capabilities: `cancelled_via_token_at`, not a blanket
  `consumed_at`, so a cancelled booking stays viewable.
- **Every token failure is the same `InvalidOrExpiredTokenError` (400).**
- **`HasValidGuestToken` validates in `has_permission`,** requires an
  explicit `guest_token_action`, resolves the appointment from the token
  (the URL id must match, to fail loudly), and is used only on DRF generics;
  a test walks every URL using it. General rule in `CLAUDE.md`.
- **Transport:** the `X-Guest-Token` header (a custom header, so these
  endpoints have no CSRF surface). Rate limit `guest_token` 20/min per IP.
- **Only guest bookings get a token;** account bookings never do (see
  "Account booking"). The token row is therefore the record of how a booking
  was made, which the emails sent without a creating call site rely on (see
  "Notifications").
- **Links in emails carry the token in the URL fragment,** never in the path
  or a query string: the payment link
  `/booking/pay#appointment_id=...&token=...`, the manage link
  `/appointments/<id>/manage#token=...` (decided 10.11.2026). Reason: a path
  reaches the frontend server's request log (confirmed on the dev server,
  which logs every request path); a fragment is never sent to a server. The
  earlier reason for a path (no client page existed to read a fragment) no
  longer holds. Links in the old path form stop working, accepted because
  there are no real customers yet.
- **The token leaves the URL before Next.js reads it** (decided 11.11.2026).
  The manage, pay and reset-password pages each render a small inline script
  from their Server Component. On a full page load it reads the token from
  the fragment, stores it in sessionStorage (manage:
  `guest-manage-token:<id>`; pay: one key per appointment id; reset-password:
  its own key) and calls `history.replaceState` before hydration; the pay
  page keeps `#appointment_id=<id>`. The script is the only thing that
  removes the hash; the components never do. If storage is blocked, the
  script leaves the hash alone and the component reads it from the hash on
  every render (accepted edge case: the token stays in the address bar).
  Without a token in the hash, each component uses the value stored for it.
  One shared helper builds the script text for all three pages, so they
  cannot drift. **Ordering constraint:** the script works only if its HTML
  reaches the browser before Next's first data chunk, because hydration
  starts on that chunk, not on DOMContentLoaded. Do not add a `loading.tsx`
  or a Suspense boundary above these three pages without re-checking this in
  a browser. Reason: the Next.js router copies the URL, hash
  included, on first load and writes that copy back to the address bar and
  history on later router updates (e.g. `router.refresh()`), so a
  `history.replaceState` from a component effect does not keep the token out;
  `router.replace` does not help either, because the route cache entry from
  the first load keeps the hash and the replace reuses it. Removing the hash
  before hydration means the router never holds the token.
- **Guest detail and cancel responses** (`GET guest/appointments/<id>/`,
  `POST guest/appointments/<id>/cancel/`) carry the same read-only fields as
  the account list (see "Account dashboard data"): `specialist` and
  `service` as `{id, name}` resolved per `?lang=`, the price
  (`service_price_at_booking`), `deposit_amount`, `amount_due_at_visit`,
  `currency`, `deposit_outcome`, `refund_deadline`. Never the customer's
  name, email or phone: the manage page can be opened from a forwarded email.

### Cancellation

- Only `PENDING_PAYMENT`/`CONFIRMED → CANCELLED`; anything else 409
  `InvalidStateTransitionError`. `cancelled_by` records customer, guest via
  token, staff or system.
- **No cancelling once the appointment has started** (decided 28.11.2026):
  `cancel_appointment` rejects the cancel when
  `now >= start_datetime` (the exact start counts as started). The check is
  inside its `select_for_update` block, after the status check, so it
  applies to every caller (guest, customer, and any future staff or
  assistant caller). The rejection is a 409 with its own code
  `appointment_already_started` (`AppointmentAlreadyStartedError`,
  `core/exceptions.py`), not `invalid_state_transition`.
- `refund_deadline` (`amounts.refund_deadline_or_none`) is null once the
  appointment has started, as "Account dashboard data" states (decided
  28.11.2026).
- **The refund decision is made inside the cancel transaction** (see
  "Payments": `refund_due`); the provider call happens after commit.
- Account cancel and pay endpoints resolve ownership through the caller's
  linked Customer; another customer's appointment, including one in another
  salon, is 404.

### Sweeps

- **Expiry (every 60 s):** releases `PENDING_PAYMENT` past
  `hold_expires_at`, then dispatches `BOOKING_EXPIRED`.
- **Completion:** `CONFIRMED` with `end_datetime` in the past →
  `COMPLETED`. Sends nothing today (see register).
- **Pattern for every sweep:** unlocked candidate-id query, then per row
  `atomic` + `select_for_update` + status recheck under the lock. A race test
  must make the competing write through a separate connection (a write on the
  same connection is only a savepoint and proves less).

### Account dashboard data (`GET appointments/mine/`)

- Filtered through the tenant-scoped manager to the caller's linked
  Customer. Read-only extras computed by the backend, never by the frontend:
  `deposit_amount` (the Payment's amount, else computed by the same helper as
  payment; null when the deposit is 0), `currency` (the appointment's own,
  see "Currency"), `deposit_outcome` (`refunded`, `refund_processing`,
  `withheld`, or null, from the Payment and `refund_due`, never inferred from
  `payment_status`), and `refund_deadline` (start minus the cutoff, null
  without a succeeded payment or once it can no longer be cancelled; the
  dashboard words its cancel dialog from it, the backend still decides).

---

## Payments and refunds

### Provider abstraction

- **`PaymentProvider` interface, `MockPaymentProvider` as the default
  everywhere.** Tests never need network. Stripe is unavailable for
  Ukraine/Georgia; `WayForPayProvider` exists (sandbox, not wired).
- **In production without a real payment provider, payments are off**
  (security requirement, decided 13.11.2026): the payment endpoints and the
  payment webhook are disabled, and the server refuses to start with
  `MockPaymentProvider`, whose webhook accepts any signature.
- **`get_payment_provider()`** is the one factory; the refund retry sweep
  uses it. Views still use a `provider_class` attribute; switching them to
  the factory is part of the real-provider gate.
- **`refund(provider_reference_id, amount, currency)`:** amount and currency
  are explicit because WayForPay requires them. The business rule is
  unchanged: always the full deposit (`payment.amount`) or nothing.
- **`Payment.provider_data`** (provider-neutral) is stored at creation, so a
  reused `PENDING` payment returns the same payment link again.
- **`Payment.provider_reference_id` is unique;** the webhook looks a payment
  up by it.

### Flow

- **Pay** (`POST guest/appointments/<id>/pay/` with the guest token, or
  `POST appointments/<id>/pay/` for the account owner) calls
  `initiate_payment`: amount and currency from the appointment snapshots
  (see "Currency"), for a retried payment too. 201 when a Payment is
  created, 200 when a `PENDING` one is reused; body
  `{payment, provider_data}`. A provider that returns a payment URL redirects the customer; the mock returns none.
- **The provider call for initiation is outside the transaction** (no row
  lock held over network latency).
- **Webhook** `POST /api/v1/webhooks/payments/` (outside any salon prefix,
  signature-verified, public): every event id is recorded in
  `ProcessedWebhookEvent` first, so a replay is a no-op, and state handlers
  are idempotent as well. Orchestration lives in the view (single caller).
- **`payment_succeeded`** confirms the appointment and dispatches
  `BOOKING_CONFIRMED` in the same transaction (`PAYMENT_SUCCEEDED` is not
  sent, see "Notifications"). If the appointment is already `EXPIRED` or
  `CANCELLED`, it is not confirmed, no confirmation email is sent, the
  deposit is refunded in full (the cancellation happened before the payment
  was confirmed), and the customer gets the late-payment refund email
  (`LATE_PAYMENT_REFUNDED`).

### Refund decision and execution

- **`Payment.refund_due`** records that a refund is owed, set inside the same
  transaction that decides it (the cancel transaction, or the webhook's
  late-payment branch), never recomputed from the rules later. Reason: a
  late cancellation of a paid booking (deposit kept) and a cancellation of an
  unpaid booking paid afterwards (full refund) look identical in every other
  field, and replaying the rules would rewrite history if the rules change.
- **Lock order: Appointment first, then Payment,** on every path that locks
  both. The webhook reads the Payment unlocked to find its appointment, locks
  the Appointment, then the Payment, and rechecks its status. Opposite orders
  deadlock.
- **`initiate_refund` writes `REFUND_PENDING` before calling the provider**
  (a double refund is irreversible) and proceeds only from `SUCCEEDED`, so a
  concurrent second call returns without calling the provider.
  `refund_initiated_at` is its own field (`updated_at` moves on every save).
- **Refund retry sweep (every 1800 s):** finds `SUCCEEDED` payments with
  `refund_due` across salons and calls `initiate_refund` in each salon's
  context. `PaymentProviderError` is caught per row (logged with payment and
  salon id, the sweep continues; the row is already `REFUND_PENDING`);
  any other exception ends that salon's batch. Covers a crash between the
  commit and the provider call.
- **Stuck refunds are flagged, not auto-retried** (every 1800 s,
  `STUCK_REFUND_THRESHOLD`).

### WayForPay (not wired)

- Uses the server-to-server Create Invoice API (`invoiceUrl` fits
  `provider_data`). Generates its own unique `orderReference` per call
  (WayForPay rejects reuse) and returns it as `provider_reference_id`.
- Signatures are HMAC_MD5 with endpoint-specific field orders (Create
  Invoice, webhook, Refund each differ); amounts are formatted with
  `quantize(Decimal("0.01"))` before signing.
- Webhook mapping: `Approved` → `payment_succeeded`, `Declined` →
  `payment_failed`, `Refunded`/`Voided` → `refund_succeeded`; event id is
  `orderReference;transactionStatus;reasonCode`. Refund success is
  `reasonCode == 1100`.
- `requests` for HTTP, `responses` for tests. Credentials are optional env
  vars with empty defaults. Cleanup before wiring is in the register.

---

## Notifications

- **Channel abstraction from day one; email is the only channel.** A second
  channel is deferred (decided 07.09.2026): WhatsApp needs pre-approved
  templates outside a customer-initiated window, which breaks the plain
  `send(recipient, subject, body)` contract, and either channel expands the
  booking contract (channel choice, phone). The `NotificationChannel` ABC,
  the `_CHANNELS` registry and the channel enum are the extension point.
- **Recipient:** `customer` set → email to that customer; null → alert to
  `Salon.contact_email` (`NOT NULL`, non-empty enforced by a
  `CheckConstraint`, which holds on every write path, unlike a validator).
- **Dedup:** a `Notification` row is created `PENDING` before sending, with
  `unique(trigger_type, channel, dedup_key)`; `dedup_key` is a caller-built
  string (e.g. `appointment:<id>`), because a nullable `appointment` column
  would not enforce uniqueness.
- **Send runs under the row lock** (`select_for_update` inside `atomic`), the
  opposite of the refund ordering: a duplicate email must be impossible, and
  a hung SMTP server must fail fast (finite `EMAIL_TIMEOUT` in production).
  A raising `channel.send` is not caught: the row stays `PENDING` and the
  retry policy handles it; exhausted retries mark it `FAILED`.
- **Triggers in use:** `BOOKING_CREATED` (on creation, with a payment link),
  `BOOKING_CONFIRMED` (from the payment webhook, or at creation when the
  salon takes no deposit, so the appointment is always `CONFIRMED` then), `BOOKING_CANCELLED`, `BOOKING_EXPIRED`,
  `PAYMENT_FAILED`, `APPOINTMENT_REMINDER`, and `LATE_PAYMENT_REFUNDED`.
  `REVIEW_REQUEST` has message text but is never dispatched (see register).
- **Emails at 0% deposit** (decided 17.11.2026): `BOOKING_CONFIRMED` is
  sent when the booking is created (there is no payment webhook);
  `BOOKING_CREATED`, `PAYMENT_FAILED`, `BOOKING_EXPIRED` and
  `LATE_PAYMENT_REFUNDED` are not sent. `BOOKING_CONFIRMED` then has no
  deposit line, shows the full price as "Оплата при візиті", and instead of
  the refund-deadline sentence says "Якщо плани зміняться, будь ласка,
  скасуйте запис, щоб цей час могла зайняти інша клієнтка."
- **`PAYMENT_SUCCEEDED` is not sent** (decided 11.11.2026):
  `BOOKING_CONFIRMED` already says the deposit is paid, and two emails in the
  same second look like a bug. The enum value stays for existing rows.
- **`PAYMENT_FAILED` is sent only while the appointment is
  `PENDING_PAYMENT`** (decided 11.11.2026): by then an expired or cancelled
  appointment's customer already has that email, and "we are still holding
  this time" would be false.
- **Late-payment refund email, `LATE_PAYMENT_REFUNDED`** (decided
  11.11.2026): when the payment webhook receives a succeeded payment for an
  appointment that is already `EXPIRED` or `CANCELLED` and refunds it, the
  customer gets a refund email; before this the money was charged and
  refunded with no message. It is recorded in the same transaction that
  sets `Payment.refund_due`, so it commits with the refund decision or not
  at all. Dedup is per Payment: one email for each refunded late payment,
  dedup key `late_payment_refunded:payment:<payment pk>` (12.11.2026).
  `Payment.appointment` is one-to-one, so per Payment is the same as per
  appointment today; the key carries the payment id so it stays per Payment
  if that ever changes. It is sent for that refund decision, not when the
  refund completes: no email when a bank later completes a refund (see
  register).
- **The link in a booking email depends on how the booking was made,** never
  inferred from whether the Customer has an Account. Two mechanisms, kept on
  purpose (10.11.2026):
  - `BOOKING_CREATED`: guest bookings link to `/booking/pay#...` with the
    guest token, account bookings to the cabinet pay route for that
    booking, which opens the bank payment directly (login first if needed;
    the same error screens as "Мої записи"; decided 17.11.2026). It has a creating call site,
    which passes the mode explicitly; it is persisted as
    `Notification.booking_link_mode` (the email is built later, in another
    process). A missing or unknown mode raises, never falls back to the guest
    link.
  - `BOOKING_CONFIRMED` and `APPOINTMENT_REMINDER`: an appointment with a
    guest token row links to the manage page
    (`/appointments/<id>/manage#token=...`), one without to `/client`. They
    are sent by the payment webhook and the reminder sweep, which do not know
    how the booking was made; a guest token row exists only for guest
    bookings, so it is the record of that.
  - `PAYMENT_FAILED` (decided 11.11.2026): sent by the payment webhook, so
    the same token-row rule, but an appointment with a guest token row
    links to the pay page (`/booking/pay#...`, as `BOOKING_CREATED`), one
    without to the cabinet pay route (as `BOOKING_CREATED`, decided
    17.11.2026).
  - `BOOKING_CANCELLED`, `BOOKING_EXPIRED` and `LATE_PAYMENT_REFUNDED`
    carry no appointment link, only the salon's `/services` page ("book
    again"), the same for guest and account bookings.
- **Reminder:** one day-before reminder per appointment, sent unless the
  customer chose "Не нагадувати" for that booking (decided 23.11.2026: the
  choice is per booking, "За день" (default) or "Не нагадувати"; "За день"
  is not offered when the visit is less than a day away), hourly sweep,
  window `start in (now+24h, now+25h]`, `CONFIRMED` only (a bare filter, not
  `ACTIVE_APPOINTMENT_STATUSES`: that set drives the double-booking
  constraint and must not be widened here). Dedup key
  `appointment_reminder:appointment:<pk>`, checked with `.exists()` under the
  row lock to keep counts honest, with the unique constraint as the real
  guard against concurrent runs. A beat drift can miss one reminder
  (accepted, soft failure).
- **Message building:** dynamic builders for every booking email
  (`BOOKING_CREATED`, `BOOKING_CONFIRMED`, `BOOKING_CANCELLED`,
  `BOOKING_EXPIRED`, `PAYMENT_FAILED`, `APPOINTMENT_REMINDER` and
  `LATE_PAYMENT_REFUNDED`: salon name, local time, link, money);
  `appointment=None` raises `ValueError` (a background task with a
  missing appointment is a bug, not a blank send). Dates come from
  `core/formatting.py` with hardcoded weekday and month tables, never
  `%a`/`%b` (OS locale); every booking email uses the full weekday and the
  month name in the genitive ("10 листопада").
- **Buttons and the specialist label in booking emails** (buttons decided
  17.11.2026, label 28.11.2026): in the text blocks below, `[label] →
  <link>` is a button, and `<Майстриня|Майстер>` follows the salon's
  specialist wording (see "Salon look").
- **Texts of `BOOKING_CONFIRMED` and `APPOINTMENT_REMINDER`** (decided
  10.11.2026). Amounts follow the price format in Localization in the
  email's language ("24 ₴", "24,50 ₴"; English "₴24"), the same rule as the
  assistant's replies; the day of the month has no leading zero; times
  follow the date and time format in Localization (Ukrainian with a
  leading zero, "6 листопада 2026, 09:00"; English 12-hour, "6 November
  2026, 9:00 AM", "until 2:00 PM on Friday, 13 November"); the weekday of
  the Ukrainian
  refund-deadline sentence is in the genitive ("до 14:00 п'ятниці, 13
  листопада"); the greeting uses
  `Customer.name` exactly as entered, not declined; the `<phone> · <address>`
  line leaves out an empty contact and is omitted when both are empty; the
  phone in it is the `phonenumbers` international format (decided
  19.12.2026, implemented 20.12.2026); the translatable address resolves
  for the email language with the usual fallback, the temporary English
  guard included (see Localization; implemented 20.12.2026). The
  last line is the "за номером вище" / "at the number above" variant only
  when the salon has a phone. The greeting name is the appointment's
  Customer (`appointment.customer.name`). Without a succeeded Payment the
  builder omits the "Передоплата" / "Deposit" and "Оплата при візиті" /
  "Pay at the visit" lines and the refund-deadline sentence; at 0% deposit
  it instead shows the full price as "Оплата при візиті" and the no-deposit
  sentence (see "Emails at 0% deposit"). It never raises: a raising build
  fails the send task, so the email would never be sent. When the refund deadline has already passed at the moment the email
  is built (a booking made less than 24 hours before the visit), the
  deadline sentence is replaced by "До візиту менше 24 годин, тому при
  скасуванні передоплата не повертається." / "There are less than 24 hours
  before the visit, so the deposit is not refunded if you cancel.", the same
  rule as the client dashboard's cancel dialog; decided with the cancel
  flow's own comparison (`now <= refund_deadline`, the build moment passed
  explicitly), so the email never promises a refund the cancel would refuse
  (decided 10.11.2026, after the manual check).

  ```
  Subject: Ваш запис у <salon> підтверджено
  Вітаємо, <name>!
  Ваш запис підтверджено:
  Послуга: <service>
  <Майстриня|Майстер>: <specialist>
  Коли: <weekday>, <day> <month> <year>, <time>
  Тривалість: <duration>
  Передоплата: <deposit> (сплачено)
  Оплата при візиті: <amount due>
  Скасувати запис з поверненням передоплати можна не пізніше ніж за 24 години до візиту, тобто до <time> <weekday>, <day> <month>. Пізніше передоплата не повертається.
  [Переглянути запис] → <link>
  <salon>
  <phone> · <address>
  Якщо ви не записувалися в <salon>, будь ласка, повідомте салон за номером вище.
  (no phone: Якщо ви не записувалися в <salon>, будь ласка, повідомте салон.)

  Subject: Your booking at <salon> is confirmed
  Hello, <name>!
  Your booking is confirmed:
  Service: <service>
  Specialist: <specialist>
  When: <weekday>, <day> <month> <year>, <time>
  Duration: <duration>
  Deposit: <deposit> (paid)
  Pay at the visit: <amount due>
  You can cancel with a refund of the deposit no later than 24 hours before the visit, that is until <time> on <weekday>, <day> <month>. After that the deposit is not refunded.
  [View booking] → <link>
  <salon>
  <phone> · <address>
  If you did not book at <salon>, please let the salon know at the number above.
  (no phone: If you did not book at <salon>, please let the salon know.)
  ```

  ```
  Subject: Нагадування: завтра о <time> у <salon>
  Вітаємо, <name>!
  Нагадуємо про ваш запис завтра:
  Послуга: <service>
  <Майстриня|Майстер>: <specialist>
  Коли: <weekday>, <day> <month> <year>, <time>
  Оплата при візиті: <amount due>
  Якщо плани змінились, скасувати запис можна на сторінці запису.
  [Переглянути запис] → <link>
  <salon>
  <phone> · <address>
  Якщо ви не записувалися в <salon>, будь ласка, повідомте салон за номером вище.
  (no phone: Якщо ви не записувалися в <salon>, будь ласка, повідомте салон.)

  Subject: Reminder: tomorrow at <time> at <salon>
  Hello, <name>!
  This is a reminder of your booking tomorrow:
  Service: <service>
  Specialist: <specialist>
  When: <weekday>, <day> <month> <year>, <time>
  Pay at the visit: <amount due>
  If your plans have changed, you can cancel your booking on its page.
  [View booking] → <link>
  <salon>
  <phone> · <address>
  If you did not book at <salon>, please let the salon know at the number above.
  (no phone: If you did not book at <salon>, please let the salon know.)
  ```

  The reminder deliberately does not mention the refund deadline: it arrives
  24-25 hours before the visit, when the deadline is about to pass.
- **Texts of the other booking emails** (decided 11.11.2026): `BOOKING_CREATED`
  (guest and account), `BOOKING_CANCELLED`, `BOOKING_EXPIRED`,
  `PAYMENT_FAILED` and `LATE_PAYMENT_REFUNDED`. The same style and
  formatting rules as `BOOKING_CONFIRMED` above: greeting with the name as
  entered, the full date, whole amounts without ".00", the contact-line and
  last-line rules. `<salon footer>` below is the salon name line plus the
  `<phone> · <address>` line under those rules. Which emails have a last line
  (decided 11.11.2026 and 12.11.2026, after the manual checks), with or
  without a phone: the "Якщо ви не записувалися..." / "If you did not
  book..." line appears only in emails that start or confirm something in
  force (`BOOKING_CREATED`, `BOOKING_CONFIRMED`, `APPOINTMENT_REMINDER`);
  `BOOKING_CANCELLED` has its own "Якщо ви не скасовували..." / "If you did
  not cancel..." line; emails saying nothing came of the booking or that it
  no longer exists (`BOOKING_EXPIRED`, `PAYMENT_FAILED`,
  `LATE_PAYMENT_REFUNDED`) have none, because the customer has nothing to
  report and `BOOKING_CREATED` already carried the line. Money
  comes from `booking.amounts`. The "Оплата при візиті" / "Pay at the visit"
  line of `BOOKING_CREATED` is the amount due once the deposit is paid, from
  a `booking.amounts` function computed from the same breakdown as
  `compute_deposit_amount` (no second formula); `amount_due_at_visit` keeps
  its meaning (a succeeded payment only) for the dashboard. The hold time is
  `hold_expires_at` in salon-local time, in the email language's clock
  format ("11:15", "11:15 AM"). The money line of the
  cancellation email is decided from
  `Payment.refund_due`, never from the Payment status (which can be
  `SUCCEEDED`, `REFUND_PENDING` or `REFUNDED` by the time the email is
  built): `refund_due` set means a refund is owed; a succeeded payment
  without `refund_due` means the deposit is kept; otherwise nothing was paid
  and there is no money line.

  ```
  BOOKING_CREATED, guest
  Subject: Ваш запис у <salon> створено, залишилось оплатити
  Вітаємо, <name>!
  Ваш запис створено:
  Послуга: <service>
  <Майстриня|Майстер>: <specialist>
  Коли: <weekday>, <day> <month> <year>, <time>
  Тривалість: <duration>
  Передоплата: <deposit>
  Оплата при візиті: <amount due>
  Ми тримаємо цей час для вас до <hold time>. Якщо не встигнете оплатити, запис скасується автоматично.
  [Оплатити] → <pay link>
  <salon footer>
  Якщо ви не записувалися в <salon>, будь ласка, повідомте салон за номером вище.
  (no phone: Якщо ви не записувалися в <salon>, будь ласка, повідомте салон.)

  BOOKING_CREATED, account: the same, but the button links to the cabinet
  pay route for this booking:
  [Оплатити] → <cabinet pay link>

  Subject: Your booking at <salon> is created, the deposit is still to be paid
  Hello, <name>!
  Your booking is created:
  Service: <service>
  Specialist: <specialist>
  When: <weekday>, <day> <month> <year>, <time>
  Duration: <duration>
  Deposit: <deposit>
  Pay at the visit: <amount due>
  We are holding this time for you until <hold time>. If you do not pay in time, the booking will be cancelled automatically.
  [Pay] → <pay link>
  <salon footer>
  If you did not book at <salon>, please let the salon know at the number above.
  (no phone: If you did not book at <salon>, please let the salon know.)

  BOOKING_CREATED, account: the same, but the button links to the cabinet
  pay route for this booking:
  [Pay] → <cabinet pay link>
  ```

  ```
  BOOKING_CANCELLED
  Subject: Ваш запис у <salon> скасовано
  Вітаємо, <name>!
  Ваш запис скасовано:
  Послуга: <service>
  <Майстриня|Майстер>: <specialist>
  Коли: <weekday>, <day> <month> <year>, <time>
  (refund owed) Передоплату <deposit> буде повернено на картку, з якої ви платили. Термін залежить від вашого банку.
  (deposit kept) Запис скасовано менш ніж за 24 години до візиту, тому передоплата <deposit> не повертається.
  (nothing paid: no line)
  Записатися знову:
  <link to /services>
  <salon footer>
  Якщо ви не скасовували цей запис, будь ласка, зверніться до салону за номером вище.
  (no phone: Якщо ви не скасовували цей запис, будь ласка, зверніться до салону.)

  Subject: Your booking at <salon> is cancelled
  Hello, <name>!
  Your booking is cancelled:
  Service: <service>
  Specialist: <specialist>
  When: <weekday>, <day> <month> <year>, <time>
  (refund owed) The deposit of <deposit> will be refunded to the card you paid with. How long it takes depends on your bank.
  (deposit kept) The booking was cancelled less than 24 hours before the visit, so the deposit of <deposit> is not refunded.
  (nothing paid: no line)
  Book again:
  <link to /services>
  <salon footer>
  If you did not cancel this booking, please contact the salon at the number above.
  (no phone: If you did not cancel this booking, please contact the salon.)
  ```

  ```
  BOOKING_EXPIRED
  Subject: Запис у <salon> не підтверджено
  Вітаємо, <name>!
  Час на оплату минув, тому запис не підтверджено і цей час звільнено:
  Послуга: <service>
  Коли: <weekday>, <day> <month> <year>, <time>
  Записатися знову:
  <link to /services>
  <salon footer>
  (no last line)

  Subject: Your booking at <salon> was not confirmed
  Hello, <name>!
  The time to pay has run out, so the booking was not confirmed and this time has been released:
  Service: <service>
  When: <weekday>, <day> <month> <year>, <time>
  Book again:
  <link to /services>
  <salon footer>
  (no last line)
  ```

  ```
  PAYMENT_FAILED
  Subject: Оплата в <salon> не пройшла
  Вітаємо, <name>!
  Не вдалося провести передоплату за запис:
  Послуга: <service>
  Коли: <weekday>, <day> <month> <year>, <time>
  Передоплата: <deposit>
  Ми ще тримаємо цей час для вас до <hold time>.
  [Оплатити] → <pay link, or the cabinet pay link>
  <salon footer>
  (no last line)

  Subject: Your payment at <salon> did not go through
  Hello, <name>!
  We could not process the deposit payment for your booking:
  Service: <service>
  When: <weekday>, <day> <month> <year>, <time>
  Deposit: <deposit>
  We are still holding this time for you until <hold time>.
  [Pay] → <pay link, or the cabinet pay link>
  <salon footer>
  (no last line)
  ```

  ```
  LATE_PAYMENT_REFUNDED
  Subject: Повернення передоплати в <salon>
  Вітаємо, <name>!
  Ваша оплата надійшла, коли запис уже був недійсний (час на оплату минув або запис скасовано), тому ми повертаємо передоплату повністю:
  Послуга: <service>
  Коли: <weekday>, <day> <month> <year>, <time>
  Сума повернення: <payment amount>
  Гроші повернуться на картку, з якої ви платили. Термін залежить від вашого банку.
  [Записатися знову] → <link to /services>
  <salon footer>
  (no last line)

  Subject: Deposit refund from <salon>
  Hello, <name>!
  Your payment arrived when the booking was no longer valid (the time to pay had run out or the booking had been cancelled), so we are refunding the deposit in full:
  Service: <service>
  When: <weekday>, <day> <month> <year>, <time>
  Refund amount: <payment amount>
  The money will return to the card you paid with. How long it takes depends on your bank.
  [Book again] → <link to /services>
  <salon footer>
  (no last line)
  ```
- **Language** (account holders changed 30.11.2026): for an account holder,
  the stored account language; for a guest, `Customer.preferred_language`
  (the site language at booking time); both read at send time (see
  Identity), through `resolve_language_code`. A language the salon has not
  enabled, or no stored language, gives the salon's main language (see
  Localization); salon-directed alerts use the salon's main language. The
  account holder is the Account of the notification's salon linked to the
  Customer (`customer.account`), joined into `send_notification`'s locking
  query, so the lookup costs no query; a link across salons (possible only
  through admin edits) falls back to the guest rule.
  `_MESSAGES` is `{trigger: {lang: (subject, body)}}`.
- **Account emails** (verification, password reset, email change, password
  changed) are Celery tasks in `accounts/tasks.py` that receive only plain
  strings (recipient, link, salon name); they call `send_mail` directly and
  bypass the journal (see register). Links are built with
  `build_salon_frontend_url`, which gives the salon's subdomain. Their texts
  are hardcoded Ukrainian and the salon name in them is resolved with
  `resolve_translation(salon.name, "uk")`, not the account holder's language
  (see register, Stage 20).

---

## Reviews

- **Anchored one-to-one to a `COMPLETED` appointment:** that anchor is the
  anti-spam barrier, so there is no moderation (the old `hidden_at` was
  removed: a salon must not hide unfavourable reviews). Immutable,
  `PROTECT` on delete, no public reply in v1.
- **Guests and account customers alike may review.**
- **Denormalized `specialist` FK** is a snapshot of who performed the visit
  and serves the grouped read path without a join.
- **`text` optional, at most 2000 characters; `rating` 1-5,** enforced at the
  serializer field level (a `CheckViolation` from the DB would be a 500) with
  DB constraints as backstop.
- **Create:** `POST appointments/<id>/review/`, with a guest token or an
  account, through its own permission class (not `HasValidGuestToken`): the
  permission class checks identity and ownership, the serializer's
  `validate()` checks eligibility; the two stay separate. Ownership failure → 404 (not 403: would enumerate ids). Not
  completed → 403 `review_requires_completed_appointment`. Duplicate → 409
  `duplicate_review` from an explicit check; the one-to-one constraint is
  the race backstop (then 400 `unique_violation`). Success 201 with the full
  review.
- **Read:** public `GET reviews/`, grouped by specialist (count desc, then
  lower specialist id), newest first inside a group, no customer data at
  all. No pagination in v1. The `/reviews` page itself shows a flat feed
  with specialist and service names; its specialist filter, sorting
  (найновіші, найвища оцінка, найнижча оцінка) and "Показати ще" are done in
  the frontend over this endpoint (decided 15.11.2026).

---

## Localization (content)

Language decisions dated 13.11.2026 unless marked otherwise.

- **Four platform languages: Georgian `ka`, English `en`, Russian `ru`,
  Ukrainian `uk`,** for all platform texts (UI, emails, assistant widget
  texts); nothing may assume a fixed number.
- **Each salon chooses which of the four its site shows (at least one) and
  one main language,** both stored on `Salon`. Existing salons are migrated
  to main language `uk`, enabled `[uk]` only (30.11.2026): a language is
  never enabled without the completeness check.
- **Storage of the salon's languages** (30.11.2026): `main_language` is a
  `CharField(max_length=8)` and `enabled_languages` an `ArrayField` of
  `CharField(max_length=8)`; model defaults `uk` and `[uk]`. Neither has
  `choices`, so adding a language never alters the fields (same as
  `Customer.preferred_language`); `Salon.clean()` checks the codes against
  `SUPPORTED_LANGUAGES`, through `enabled_languages_error` and
  `main_language_error` in `core/i18n.py`, which the salon import uses too.
  Three DB `CheckConstraint`s hold on every write
  path: `salon_enabled_languages_not_empty`,
  `salon_enabled_languages_supported` (an enumerated list, so adding a
  language changes it in a migration) and `salon_main_language_enabled`.
  Duplicates are checked only in `clean()`: a CHECK can't express them
  without a custom SQL function, and the operator is the only writer.
  Rejected: a `JSONField` list (no clean CHECK for "main is in the list").
  Both fields are in the public salon-info read (`GET salons/<slug>/`) as
  raw codes, never resolved by `?lang=`: that is the request the frontend
  proxy makes per page view.
- **Completeness rule** (30.11.2026, widened 01.12.2026): a translatable
  field that has text in any language must have text in the main language
  and in every enabled language (salon name, `about`, home page headline,
  address, "how to find us" hint, category and service names, service
  descriptions, specialist names, bios and roles, each assistant starter). Its shape is checked too: a dict of
  `SUPPORTED_LANGUAGES` codes to strings (each starter is such a dict, under
  the starters' own validator). Checked when a language is enabled and on
  every save afterwards, in one shared place used by Django admin, the staff
  write API, the import command (Stage 19) and the future owner dashboard.
  The import rejects a file that breaks it.
- **How the completeness rule is enforced** (agreed 01.12.2026): in
  validation, not in `save()` or the database (a rule across tables has no
  CHECK; a `save()` hook would break the seed and plain ORM writes). The
  rule and the shape check are `missing_languages` and
  `translation_shape_error` in `core/i18n.py`; `core/translation_completeness.py`
  applies them: `object_errors` (one object's own fields) and
  `salon_row_errors` (every row of the salon, inactive rows included, since
  their names still show in appointment history and emails; never another
  salon's rows). Each model lists its fields in `translatable_fields` /
  `translatable_list_fields`; a test fails while any `JSONField` in the
  project is neither declared nor in its exempt set (empty today), so step 5
  and Stage 19 only add the field name. `ServiceCategory`, `Service` and
  `Specialist` check themselves in `clean()` against their salon's saved
  languages; `Salon.clean()` checks its own fields and every row on every
  validation, with the proposed languages. Django admin shows each gap or
  shape error on its field; the rows' gaps on the Salon form go under
  `enabled_languages`, one line per row and field, at most 20 then "…and N
  more.". The staff write serializers use
  `core.serializers.validate_translatable` (field-level 400, the generic
  `invalid` code). A row is completed before its language is enabled, so the
  two checks never deadlock. The import writes both together and validates
  the rows against the proposed languages. A row deactivated because it is
  missing from the workbook would block a newly enabled language, so it
  goes back into the workbook with "active" set to `no` and the new text
  (decided 23.12.2026).
- **Request language** (30.11.2026): a requested language the salon has not
  enabled is answered as if the main language was requested. The backend
  enforces this, not only the frontend.
- **Fallback per field** (30.11.2026): the requested language → the salon's
  main language (logging a warning) → `""`. A safety net against bugs only;
  with the completeness rule it should not happen in normal operation. No
  global `en` fallback and no "first filled language". The same rule applies
  to emails and the assistant. The existing tests that assert the English
  fallback are rewritten to this rule as an agreed change. The warning is
  logged only when the main language actually supplied the text (the
  requested language was empty and the main one had text): never when the
  field is empty in both, never when the requested language is the main
  one. It names the salon id, model, field and both language codes, never
  the text itself.
- **Storage:** each translatable field is a `JSONField` dict
  `{lang: string}`, so a new language needs no new columns. The per-language
  constraints (name uniqueness and the `Service.description` length check in
  `catalog`, the length checks of `Salon.about`, `home_headline`, `address`
  and `how_to_find_us` and `salon_enabled_languages_supported` in `tenants`,
  the `Specialist.role` length check in `specialists`) are built from
  `SUPPORTED_LANGUAGES` (30.11.2026), so adding a language changes the
  models and needs a migration; a test running `makemigrations --check`
  fails until it exists. Rejected: a column per language, a translation
  table.
- **Temporary English guard for emails and dates** (30.11.2026, until the
  translation step at the end of Stage 20, moved there from Stage 18 step 7
  on 01.12.2026): `ka` and `ru` are supported languages but have no email texts
  or formatting tables yet, so an email or date in a language without them
  is rendered in English instead of failing the send: English texts, dates,
  times and prices ("₾64", "2:00 PM"), and names in English where the salon
  has them, otherwise the
  main-language fallback like any field (with its warning; for a `ka`-main
  salon with only Georgian names, English text with Georgian names). That
  translation step adds the `ka` and `ru` texts and tables, its missing-key
  test then guarantees every supported language is complete, and it removes
  the guard; nothing before it may remove the guard.
- **Translatable:** `ServiceCategory.name`, `Service.name`, `Salon.name`,
  `Salon.about` (max 2000 per language, DB `CheckConstraint`; an absent key
  passes), `Salon.home_headline` (max 60 per language, DB
  `CheckConstraint`; an absent key passes), `Salon.assistant_starters` (a
  list of dicts), `Specialist.name`,
  `Specialist.bio`, `Service.description` (model change approved 01.12.2026:
  optional, `{}` for none; max 600 per language, checked by the write
  serializer and a DB `CheckConstraint`; the API returns `null` when there is
  no description in the resolved language, keeping the frontend contract
  `string | null`; the write API rejects `null`, `{}` clears it). The
  migration (`catalog/0007`, hand-written because `AlterField` would cast plain
  text to `jsonb` and fail) moved existing text to `{"uk": text}` and NULL or
  `""` to `{}`; its reverse copies the `uk` text back and refuses while any
  row has text in another language. There is no migration test (no
  production data exists; production starts empty in Stage 23); the
  dev-database check is the proof: all 30 rows forward, back and forward
  again. The `bella-demo` seed writes Ukrainian
  descriptions only, so enabling `en` there needs English descriptions
  first. Translatable from Stage 19 (decided 14.12.2026, details
  19.12.2026): the salon address (max 255) and the "how to find us" hint
  `how_to_find_us` (optional, max 200), both implemented 20.12.2026, and
  `Specialist.role` (max 60, `{}` allowed in the DB, required by the
  import; implemented 19.12.2026), each limit per language as a DB check.
  The address migration (`tenants` 0017, hand-written like catalog/0007)
  copies existing text into `{salon.main_language: text}` and `""` into
  `{}`, deliberately unlike catalog/0007's fixed `uk`; its reverse copies
  the main-language text back and refuses, listing the salon ids, while any
  salon has address text in another language or an address value that is
  not text. The per-language length
  helper is `core.models.max_length_per_language`, shared by `tenants` and
  `specialists`; catalog keeps its own inline copy.
  Notification templates are translatable too. **Not
  translatable:** `Review.text`, `TimeOff.reason`,
  `Appointment.cancellation_reason`.
- **`FAQItem` is one language, English:** only the assistant reads it, models
  understand English best, and the assistant translates the answer into the
  customer's language. Revisited when salon owners edit FAQ in the
  dashboard (see register).
- **Read API:** `?lang=` returns the resolved plain string, never the dict.
  A missing, unsupported or not-enabled `lang` is silently treated as the
  main language (it is a frontend display parameter, not user data); each
  field then follows the fallback rule above. Nested and non-generic
  serializers resolve too; a hand-built serializer must get
  `context={"request": request}`, and one built without it raises
  `RuntimeError` instead of guessing a language.
- **Write API:** a separate serializer that takes the full dict; unknown
  language keys and non-string values are rejected with 400, never silently
  dropped (a silent drop would look like a successful save), and the
  completeness rule applies (01.12.2026).
- **Helpers in `core/i18n.py`** (rewritten 30.11.2026, sub-step 3a):
  `resolve_language_code(requested, main_language, enabled_languages)` (the
  request-language rule), `resolve_translation(value, lang, main_language,
  source)` (the fallback per field; `source` is a `TranslationSource` of
  salon id, model and field, for the warning), `resolve_display_name(value,
  fallback, salon_main_language)` (the Django admin display order; the
  salon's main language is read only when uk, ru and en are all empty), and
  `SUPPORTED_LANGUAGES` as the one source of the language list. A missing,
  empty or non-string value counts as not filled; a non-dict value is not
  handled and fails with `AttributeError`, so fixtures must use dict-shaped
  names. API read serializers never call these directly: every one goes
  through `core.serializers.resolve_for_request(context, obj, field)`, which
  takes the salon from `request.salon`. `TenantResolutionMiddleware` sets
  `request.salon` to the Salon it already loaded, so resolving costs no
  extra query. `__str__` and the admin name columns read the salon through
  `TenantScopedModel.salon_main_language()`; admin pages join `salon`
  (changelists through Django's automatic `select_related()` of their
  non-null FKs, form dropdowns in `SalonScopedAdmin.formfield_for_foreignkey`)
  so it costs no query per row, proven by `tests/test_admin_query_counts.py`.
  Code with no request uses `resolve_for_salon(salon, obj, field, lang)`
  (sub-step 3b; `salon` is any object with `id`, `main_language` and
  `enabled_languages`, the `SalonLanguages` Protocol): notifications take
  the salon from `notification.salon`, joined by `send_notification`'s
  `select_related("customer", "salon")`; the assistant and the account
  emails use the Salon they already loaded. None of them costs an extra
  query.
- **Ordering:** translatable models order by `ordering, id` or
  `created_at, id`, never by a JSON name.
- **Email language** (account holders changed 30.11.2026): one stored
  language per account holder, used for all their emails at send time; for
  a guest, `Customer.preferred_language` (no `choices`, `""` = unset), set
  from the site language at booking time. Independent of `?lang=`. If the
  salon has not enabled the stored language, the email goes in the main
  language. Who may change it and where it is stored (`Account`): see
  Identity.
- **Staff dashboard language:** each staff member chooses their own from the
  four languages, independent of the salon site's languages.
- **Django admin display** (30.11.2026): admin is the operator's own tool, so
  translatable names there (list columns, dropdowns, `__str__`) follow the
  operator's languages: `uk`, then `ru`, then `en`, then the object's
  salon's main language, then `"<Model> #<pk>"`. The order is defined once,
  as `OPERATOR_DISPLAY_LANGUAGES` in `core/i18n.py`. Display only: it never
  logs a warning and does not affect the API, emails or the assistant.
- **Platform texts in translation files** (30.11.2026): Stage 18 builds the
  mechanism (library, prefix, redirects, switcher logic, formatting,
  plurals) and moves only the frontend's shared formatting helpers into
  translation files: since step 10 that is the review-count plural,
  `format.reviewCount` (ICU plural) in `frontend/messages/uk.json`. Until
  the translation step at the end of Stage 20 only Ukrainian has a file, and
  every other language gets the Ukrainian messages (agreed 03.12.2026); that
  step adds the other files and removes the guard. Stage 20 pages are
  written on translation files from the start; at the end of Stage 20 a test
  fails if Cyrillic appears in frontend source outside translation files.
- **Email texts are per-language Python dicts** (30.11.2026), all of them,
  account emails included, with `ka` and `ru` added and a test that fails if
  any language is missing a key. Rejected: gettext `.po` files, JSON shared
  with the frontend's translation files.
- **Test fixtures** (30.11.2026): the shared `conftest` salon has main
  language `en` and enabled `[en]`, so the existing English fixtures keep
  resolving; language-specific tests create multi-language salons
  explicitly. Real salons still migrate to `uk` / `[uk]`.
- **Platform text translations are AI-drafted** into `en`, `ka` and `ru`
  as the last step of Stage 20, once the texts are final; Ukrainian, Russian and English
  are checked by the operator, Georgian is reviewed by a native speaker in
  Stage 22, before the first pilot salon. Whether legal texts (privacy
  policy) need a professional translator is decided closer to launch.
- **Price format** (30.11.2026; the exact rule agreed 03.12.2026): the
  short currency symbol (₾, ₴, $, €) in every language; whole amounts
  without decimals, others with two; groups of three digits always, also
  for four-digit amounts in Georgian. `uk`, `ka`, `ru`: "1 234,50 ₾" (group
  and symbol separated by U+00A0, decimal comma, symbol after); `en`:
  "₾1,234.50". A currency without a symbol shows its ISO code ("1 234 JPY",
  "JPY 1,234"). The frontend writes prices in the page language, emails in
  the email's language, the assistant's reply text in the language it
  replies in (agreed 03.12.2026: a customer writing in English sees "$15"
  even on a `uk` site), while its proposal card stays in the site language
  like the booking form. One rule, written twice by hand:
  `core.formatting.format_price` and the frontend's `formatPrice`, both
  checked against the same cases in `shared/formatting/price_cases.json`,
  mounted read-only at `/shared` in both containers (tests only). Rejected:
  `Intl.NumberFormat` (CLDR gives Russian "ლ" for the lari, leaves Georgian
  four-digit amounts ungrouped, and an ICU update could change a price
  silently) and Babel for Python (no narrow symbols: "GEL", "US$", "UAH" in
  several of our languages; a second CLDR version to drift).
- **Date and time format** (30.11.2026; English times changed 03.12.2026):
  always the salon's local time; month and weekday names follow the page
  language. English shows 12-hour times with AM/PM ("9:05 AM", "2:30 PM");
  `uk`, `ru` and `ka` 24-hour ("09:05", "14:30"). The same rule everywhere a
  time is shown: the site, the emails (`core/formatting.py`) and the
  assistant (in its reply text, times in the language it replies in, like
  prices, agreed 03.12.2026: "2:30 PM" for a customer writing in English on
  a `uk` site; the card stays in the site language). English dates use
  the British day-month order ("14 November", `en-GB` in the frontend), the
  same as the emails. Built by hand on both sides (`format_clock`,
  `formatClock`), not with Intl (`en-GB` writes "am"/"pm"). The space before
  AM/PM is U+00A0, so "PM" never wraps away from its digits (agreed
  03.12.2026).
- The language in the page address: see "Frontend > Site language".

---

## Auth and accounts

### Session transport

- **The account session lives in httpOnly cookies set by Django,** never in
  `localStorage` or JS-readable state (XSS cannot read them). Tokens are not
  returned in JSON bodies; there is no Next.js proxy layer.
- **Cookies:** `access_token` (`Path=/`, `max-age` = 15 min),
  `refresh_token` (`Path=/api/v1/salons/<slug>/auth/refresh/`, `max-age` =
  7 days, rotating, blacklisted after rotation), and a non-secret presence
  hint `session_hint` (not httpOnly, `Path=/`, same `max-age` as the refresh
  cookie, value `1`) so the frontend only tries a silent refresh when a
  session may exist. All three are host-only (no `Domain=`), `SameSite=Lax`,
  `Secure` in production only, re-set on every refresh, cleared together.
  Host-only cookies on per-salon subdomains mean a person can be logged into
  several salons at once.
- **`SameSite=Lax`, not `Strict`:** `Strict` drops the cookie when following
  an email link into the site.
- **Every token carries `session_version`.** Authentication and refresh
  reject a token whose claim is missing or differs from
  `Account.session_version` (same 401 as any invalid token). Password change
  and password reset increment it with an `F()` update in the same
  transaction as `set_password`, ending every session on every device on the
  next request. Changing the email does not. Not the blacklist, because
  `OutstandingToken.user` points at `User`, not `Account`.
- **Cookie authentication enforces CSRF on unsafe methods** using Django's
  own CSRF engine (signed, masked, constant-time), only when the token came
  from the cookie; a `Bearer` header is exempt. `login`, `refresh` and
  `logout` check CSRF at the view level (login CSRF is in scope). The
  `csrftoken` cookie is not httpOnly (the frontend echoes it as
  `X-CSRFToken`), `SameSite=Lax`. `GET auth/csrf/` primes it (204).
- **Guest-token endpoints, the payment webhook and the other public auth
  endpoints have no CSRF check:** no ambient credential to abuse.
- **CORS:** `CORS_ALLOWED_ORIGIN_REGEXES` for salon subdomains (prod built
  from `PLATFORM_DOMAIN`, dev `^http://[\w-]+\.localhost:3000$`, both fully
  anchored), `CORS_ALLOW_CREDENTIALS`. `CORS_ALLOW_HEADERS` adds
  `x-guest-token` and `x-assistant-session` to the defaults;
  `CORS_EXPOSE_HEADERS` exposes `X-Assistant-Session`. `CSRF_TRUSTED_ORIGINS`
  has the wildcard subdomain. Mocked-fetch tests cannot catch CORS mistakes:
  check new headers in a real browser.

### Endpoints and their rules

- All auth endpoints are under `/api/v1/salons/<slug>/auth/`.
- **Public endpoints ignore a stale access cookie.** Pure-public views use
  `PublicEndpointMixin` (no authentication). Views that serve both public
  reads and staff writes (catalog, specialists, review create) use
  `OptionalAccountJWTCookieAuthentication`: an invalid cookie (garbage,
  expired, wrong `session_version`, inactive or other-salon account) is
  treated as anonymous, which can only lower rights; a valid cookie behaves
  as before, CSRF included. The project default stays strict, so protected
  endpoints still answer 401.
- **`logout`** never requires a valid access token: it always clears all
  cookies, blacklists the refresh token if one is present (ignoring an
  invalid one), and answers 205. CSRF-protected.
- **`me`** (`GET auth/me/`) returns `email`, `role`, `email_verified`
  (boolean, not the timestamp), and the linked Customer's `name` and `phone`
  (null when no Customer is linked). `PATCH auth/me/customer/` edits `name`
  and/or `phone` (only those two fields, the rest of the body ignored;
  non-blank, max 255 and 32; 404 when no Customer is linked); the Customer
  is resolved only from `request.user`. `auth/me/` has no throttle on
  purpose: `AuthContext` calls it on every page load. The save also lists
  `updated_at` (`update_fields` alone skips `auto_now` fields).
- **`PATCH auth/me/language/`** (the logged-in switcher, approved
  01.12.2026): body `{"language": "<code>"}`, required, a
  `SUPPORTED_LANGUAGES` code (missing, unsupported or `""` is a 400 with the
  generic `invalid` code); a supported code the salon has not enabled is
  stored. Writes only `request.user`'s `Account.language`; 200
  `{"language": "<code>"}`. Project-default authentication, so CSRF is
  enforced by the cookie authentication. **Another salon's cookie:** like
  every `me` endpoint, the guard is `AccountJWTAuthentication.get_user()`,
  which looks the account up through the URL salon's tenant-scoped
  `Account.objects`, so it is a 401 and nothing is written. The 401 body is
  `authentication_failed` / "Account not found.", not the unauthenticated
  `not_authenticated` one; agreed 01.12.2026 to keep the shared guard as it
  is (it reveals nothing about the other salon: the caller already holds
  that token). Tests assert the status and that nothing is written.
- **No-enumeration:** register and password-reset request answer the same
  way whether or not the email exists; a duplicate registration sends an
  "you already have an account" email instead of creating a row.
  (Password-reset request queues its task only for an existing account, so
  it is not timing-identical: accepted.)
- **Throttles** (`ScopedRateThrottle` on Redis DB 2, keyed by IP unless
  noted): `login` 5/min; `register` 3/hour; `password_reset` and `resend_verification` 3/hour
  (they email a third party); `guest_token` 20/min; `email_change` 3/hour
  and `password_change` 5/hour keyed by account. A per-process cache would
  multiply limits by the worker count.
- **Malformed bodies on token endpoints** (a non-object body, a non-string
  token) give the same `InvalidOrExpiredTokenError` as a bad token, not a
  500. Not a serializer: a required field would change the error for a
  missing token.
- **A distinct error code needs its own `DomainError`:** the exception
  handler gives every DRF `ValidationError` the generic code `invalid`
  (e.g. `invalid_password`, `same_email`, `same_password` are `DomainError`s
  raised from `validate()`).

### Tokens

- **Credential links put the token in the URL fragment** (`#token=...`),
  which never reaches an access log; the page reads it and posts it.
- **Email verification:** `TimestampSigner` over `{user_id, email}`, 48h,
  stateless and idempotent; the email in the payload invalidates it after an
  email change. Verification does not log the user in.
- **Password reset:** Django's `PasswordResetTokenGenerator` (invalidated by
  a password change, and by a login, which updates `last_login`), 1 hour.
  Confirm checks the link first, then the password strength (a bad link
  always reports `invalid_or_expired_token`), locks the Account and
  re-checks the token on the locked row, then sets the password, bumps
  `session_version` and clears the cookies (204). `password-reset/check/`
  validates a link without changing anything (POST, so the token never lands
  in a URL); check and confirm share one validation function. No notice
  email after a reset (it would go to the inbox the attacker already
  controls).
- **Email change** (`POST auth/me/email-change/`, body `new_email` and
  current `password`): wrong password → 400 `invalid_password`, nothing sent;
  same email → 400 `same_email`; otherwise always 202. A free address gets a
  confirmation link (24h); a taken address (another Account or Customer in
  the same salon, case-insensitive) gets a letter with no link saying the
  address cannot be used; the old address always gets a notice. Only the new
  mailbox learns the outcome. The token carries `account_id`, `old_email`,
  `new_email` and `salon_id`; it dies once `account.email` changes.
  `POST auth/email-change/confirm/` (public) checks the salon, locks the
  Account, re-checks availability (400 `email_unavailable` also on a save
  race), then sets `Account.email`, the linked Customer's email and
  `email_verified_at` (204). The old address works for login until then.
- **Password change** (`POST auth/me/password-change/`): wrong current
  password → `invalid_password`; same password → `same_password`; weak →
  field error on `new_password`. Locks the row, re-checks, sets the password
  and bumps `session_version` in one transaction, clears the cookies (204),
  and queues a "Пароль змінено" notice on commit with a link to the salon's
  `/forgot-password`.

### Frontend session handling

- **`AuthContext`** fetches `auth/me/` on mount and exposes `me`, `loading`,
  `login`, `logout`, `refresh` (re-fetch `me`) and `loggedOutDeliberately`.
- **Silent renewal inside `apiRequest`:** on a 401, if the hint cookie is
  present, run one refresh and retry once. Never for `auth/login`,
  `auth/refresh`, `auth/logout`, `auth/csrf`. One renewal in flight per salon
  slug. Outcomes: `renewed`; `lost` (refresh answered 401, or the retried
  request answered 401 again: delete the hint and fire the session-expired
  event); `unsure` (network error, timeout of 10 s, 403, 5xx: keep `me` and
  the hint, throw a distinct error that is not a 401). `logout()` waits for
  any renewal in flight before posting, and always deletes the hint. The
  renewal code, the event name and the hint helpers live outside `client.ts`
  (many tests mock `@/lib/api/client` with only `apiRequest`).
- **`logout()` sets `loggedOutDeliberately` before `setMe(null)`;** this
  order, not React batching, keeps the layout from seeing `me === null` with a
  stale flag. A successful `login()` resets it.
- **Login page:** primes `auth/csrf/` on mount (errors ignored) and, if the
  `csrftoken` cookie is still absent on submit, awaits `auth/csrf/` before the
  login POST.
- **After login** the user goes to `/client` (role `client`) or `/admin`
  (role `admin`), unless a valid return path exists.
- **Return path after an involuntary session loss or a login from booking**
  is kept in `sessionStorage` (`salonhub:return-path`), not a `?next=`
  parameter, so a crafted link cannot plant it. Only `/client` and
  `/booking` paths for the `client` role are accepted after login (`/booking`
  decided 28.11.2026: the booking choices live in the URL, so they survive;
  typed guest contacts are not kept, the account's contacts are used). The
  path must be internal: it starts with a single "/" (never "//", a scheme
  or an absolute URL, so it cannot become an open redirect), and is
  validated against `window.location.origin`.
- **`/client` route protection** in `client/layout.tsx`: with no account it
  redirects to `/login`. After a session loss it saves the return path; the
  user logs in again and returns to it. How the loss is shown (decided
  17.11.2026): on the phone, the redirect to `/login`, where a glass capsule
  "Сесія закінчилася. Увійдіть знову" stays until the user starts typing; on
  desktop, where login is a window over the site, not a separate page, a
  small window "Увійдіть знову" opens over the current page and its
  "Увійти" opens the login window. It does not redirect when the logout was started by its own page (the caller
  navigates, e.g. to `/login?notice=password_changed`), but a fresh mount
  after a deliberate logout (Back, a typed URL) still redirects without
  saving a path.
- **`/login` notice** for exactly `notice=password_changed` ("Пароль змінено.
  Увійдіть з новим паролем.").
- **`/login` on desktop** (decided 28.11.2026): the same route renders the
  home page with the login window open; on the phone it is a page. This
  covers the `/client` redirect, `notice=password_changed` and logout (where
  logout goes stays an open item).
- **Account pages:** `/register`, `/verify-email`, `/forgot-password`,
  `/reset-password` (an inline script moves `uid` and `token` from the hash
  into sessionStorage under the page's own key and removes the hash before
  hydration, the same mechanism as the guest pages, decided 11.11.2026, see
  "Booking > Guest token"; the form never removes the hash itself and reads
  it only when the script could not run; checks the link before showing the
  form),
  `/confirm-email-change`, `/client/profile` with edit pages for name, phone,
  email and password. Fixed Ukrainian error texts; the server's message is
  never shown. `/forgot-password?from=change-password` shows a back link to
  the change-password page (allowlisted value, never used as a URL).
- **Verification reminder:** a banner on every `/client` page while
  `email_verified` is false, with a resend button (uses the public
  `resend-verification`), and a refresh of `me` when the tab becomes visible
  again. The three resend screens (registration, email change, forgot
  password) answer "Лист надіслано."
- **Shared `PasswordField`** with a "Показати"/"Сховати" toggle that only the
  user controls (no timers, no auto-hide); it takes an explicit `required`
  prop, not a spread of input props, so a caller can never override `type`.

---

## Frontend

### Stack

Next.js App Router, React, TypeScript, Tailwind v4, Vitest with Testing
Library. No API client library and no generated client (revisit with a
generated OpenAPI client). Pins: see "Dependency pins".

### Site language

- **The page address is the single source of the site language** (decided
  11.11.2026; read from the address since 02.12.2026). In the browser,
  `getSiteLanguage()` in `lib/i18n/siteLanguage.ts` reads the address prefix
  and throws outside the browser. On the server, `getServerSiteLanguage()` in
  `lib/i18n/serverSiteLanguage.ts` reads the prefix the proxy accepted from
  its `x-site-language` header; it is a separate module because it imports
  `next/headers`, which must stay out of the client bundle. Both fall back to
  `uk` only as a guard (the proxy gives every page a prefix). `<html lang>` is
  the layout's `[locale]` segment, and a segment that is not a platform
  language is a 404. next-intl's provider wraps every page in that language,
  and its request config takes the locale from `getServerSiteLanguage()`
  (no messages until Stage 20). The guest booking helper
  (`createGuestBooking`) and the register page add the site language as
  `language`; an account booking sends no language (see Identity). No code
  uses its own `"uk"` literal for the site language.
- **The language is a prefix of the page address** (decided 13.11.2026):
  `/ka/...`, `/en/...`, `/ru/...`, `/uk/...`. The prefix always wins; a
  prefix for a language the salon has not enabled redirects to the same page
  in the salon's main language (no 404). An address without a prefix
  redirects to the language remembered from a manual choice in the switcher
  if the salon has it enabled, otherwise to the visitor's browser language if
  the salon has it enabled, otherwise to the salon's main language. A
  remembered value that is not an enabled platform code is skipped, never an
  error; it never overrides a prefix. While logged in (or on logging in right
  after switching) the choice also becomes the account holder's email
  language (see Identity). Old addresses without a prefix
  (including links in emails already sent) keep working through the
  redirect. **Requirement when building the redirects:** check in a real
  browser that the manage, pay and reset-password pages still read and
  remove the token in the `#` part (see "Booking > Guest token").
- **The remembered choice is our own cookie** (decided 03.12.2026), in
  `lib/i18n/rememberedLanguage.ts`; next-intl's locale cookie stays off.
  `site_language`: a platform code, `Max-Age` one year, `Path=/`, host-only
  (no `Domain=`, so each salon subdomain remembers its own choice and the
  apex never shares one with a salon), `SameSite=Lax` (the proxy must see
  it on the first request from an email link), `Secure` on https, not
  httpOnly. It only says which language to open the site in on this device.
  `site_language_pending`: value `1`, session-only (no `Max-Age`), the same
  other attributes, written by a switch made while logged out, read and
  cleared by login (see Identity). Only the switch in the browser writes
  either; the proxy reads `site_language` and never sets a cookie, the
  backend ignores both (they reach it whenever the API shares the page's
  hostname, as in dev), and logout keeps them. Not `NEXT_LOCALE` (next-intl's) or
  `django_language` (Django's `LocaleMiddleware` reads it). A preference set
  at the person's request, so no consent banner; the privacy policy lists it
  (see register).
- **The switch** (decided 03.12.2026), `switchLanguage(language)` in
  `lib/i18n/switchLanguage.ts`; the switcher that calls it is Stage 20's
  (see register). It writes `site_language`; when the `session_hint` cookie
  is present it sends `PATCH auth/me/language/` and waits for it at most
  2 seconds, a failure never blocking the switch; without the hint it writes
  the pending marker instead. When that request answers 401 (the session
  had already ended) it also writes the marker, so the next login still
  carries the choice. This was added during implementation, outside the
  agreed plan, and approved after the fact on 03.12.2026; the alternative
  was no marker, leaving the account language unchanged at that login. It
  then
  loads the same page in the chosen language as a full page load replacing
  the history entry (path, query and `#` part kept; the guest-token pages
  find their token in sessionStorage, or in the kept `#` part when storage
  is blocked); choosing the current language reloads nothing. A full load,
  not a router navigation: the server renders everything in the new
  language, and no client data fetched with the old `?lang=` stays on
  screen. It skips `useNavigatingRouter` and so the progress bar. In-memory
  state such as typed guest contacts is lost.
- **Every backend request carries `?lang=<site language>`, added in the
  shared request layer, not per call site** (decided 11.11.2026). Reason: a
  new page must not be able to forget the language; before this most
  fetchers sent none and a Ukrainian site showed English names. Where it is
  added: see "API client". Endpoints that ignore `?lang=` (auth,
  availability, payments, assistant history) receive it anyway; no
  exceptions are coded. `getSalonInfoPage` takes no `lang` argument and
  always sends the site language, replacing its earlier "bare URL unless a
  `lang` is given" contract.
- **Library: next-intl** (decided 30.11.2026), adopted after a compatibility
  check with the project's Next 16 version and the proxy convention.
  Installed with an exact version pin (4.16.2); the `package-lock.json`
  changes are reviewed before commit.
- **The redirects are our own proxy's, not next-intl's middleware**
  (decided 02.12.2026, after the Stage 18 step 8 spike): `proxy.ts` decides
  every language redirect and passes the language to the app in its own
  request header; next-intl is used for the request
  config, the client provider and its navigation helpers only. Reason:
  next-intl's middleware treats a language the salon has not enabled as an
  ordinary path segment, so `/en/other` on a salon with only `uk` enabled
  went to `/uk/en/other` instead of `/uk/other`. Its handling of our
  request headers and its no-cookie setting both worked; this rule alone
  decided it.
- **How the proxy answers** (02.12.2026): a page it serves gets the
  accepted prefix in the `x-site-language` request header; any incoming
  `x-site-language` is deleted, as is any client copy of `x-salon-slug`
  (see "Routing and hosts"). A redirect is a 307 with `Cache-Control: no-store`
  and `Vary: Accept-Language, Cookie` (the answer depends on the browser, the
  remembered choice and the salon's settings) and a location of path and
  query only, so the browser
  keeps an email link's `#` part. Nothing under `/_next` or `/.well-known/`
  and no top-level path with a dot goes through the proxy, so assets, dev
  HMR, files like `favicon.ico` and the top-level files in `public/` are
  never redirected. Only top-level `public/` files skip it: a file in a
  `public/` subfolder would go through the proxy and be redirected, and a
  test checks every file in `public/`. A dot deeper in the path does not
  skip the proxy, so client-sent headers are stripped there too, and the
  numeric `[id]` routes accept only digits, any other value is a 404
  (decided 06.12.2026; `/.well-known/` added 11.12.2026).
- **The proxy gets the salon's enabled and main languages and its look
  settings** (decided 30.11.2026; the look added 06.12.2026, see "Design
  system") with one plain backend request per page view, no cache: correct
  by construction, and pilot traffic is small (measuring the need for a
  cache: see register). The request has a 2-second timeout, so a backend
  that hangs does not hang every page view (decided 02.12.2026). It runs
  before the page language is known, so its `lang` is the address prefix,
  otherwise the browser language if it is a platform language, otherwise
  `uk` (decided 02.12.2026); the fields it reads (these two, and the look
  settings, see "Design system") ignore `lang`.
- **The browser language** (decided 02.12.2026) is the first entry of the
  `Accept-Language` header, in preference order, whose base language (`ru`
  for `ru-RU`) is enabled; `*` and `q=0` entries never count. Only an exact
  lowercase platform code is a prefix (`/EN/...` and `/en-US/...` are
  addresses without one).
- **The apex has no salon** (decided 02.12.2026): every platform language
  counts as enabled and the fallback is English, the marketing site's rule
  (see "Marketing site").
- **When the salon's languages cannot be fetched** (decided 02.12.2026:
  network error, timeout, any non-2xx including an unknown salon, or a
  response without valid languages), the proxy never fails the page: an
  address with any platform prefix is served as it is (the backend answers a
  language the salon has not enabled in the main language), and one without
  a prefix goes to the browser language if it is a platform language,
  otherwise `uk`. One warning is logged with the slug and the reason only.
- **Dates, plurals and prices are formatted in the page language** (decided
  30.11.2026, formats in Localization). The formatters take the language as
  an argument (`formatPrice`, `formatSalonDateTime`, `formatSlotForSummary`,
  `formatClock`); the review count is `useReviewCount()` over next-intl's
  `useTranslations`. A test fails if production code hardcodes a formatting
  locale (`"uk-UA"`, `Intl.PluralRules("…")`, an Intl formatter with
  `"uk"`). The proposal card never capitalises a Georgian weekday:
  uppercasing Mkhedruli gives Mtavruli ("Შაბ").
- **The language at render time is next-intl's `useLocale()`** (agreed
  03.12.2026), through `usePageLanguage()` in `lib/i18n/usePageLanguage.ts`:
  the `[locale]` segment in the browser, the request config's
  `getServerSiteLanguage()` on the server, so the page address stays the
  single source. Not `getSiteLanguage()`, which throws during the server
  render of a client component, and not `getServerSiteLanguage()`, which is
  async and cannot be read in a component that renders on both sides
  (`SpecialistCard`). Those two stay for code outside rendering (requests,
  the switch). Component tests get `usePageLanguage` as a `vi.fn` returning
  `uk` and `useReviewCount` over the real `uk.json` from `vitest.setup.ts`.

### Routing and hosts

- **Each salon is its own subdomain:** `<slug>.salonhub.com` in production,
  `<slug>.localhost:3000` in dev (no hosts-file edit needed). The apex domain
  serves a placeholder until the marketing site exists.
- **The salon is resolved from the host only** (decided 11.12.2026): the
  proxy and server code read `Host` and resolve it with the same
  `resolveSlugFromHost`, server code through one helper; never from
  `x-salon-slug` or `X-Forwarded-Host`. The proxy does not set
  `x-salon-slug` but **deletes any client copy** (the constant is private to
  `proxy.ts`), so a client can never choose the salon.
- **Host rules** (decided 11.12.2026): a trailing `:<port>` is stripped; the
  slug is one DNS label before `.localhost` or `.<platform domain>`; hosts
  are matched in lowercase only; `www` counts as the apex; IP addresses,
  trailing-dot hosts and any other host give the apex.
- **The platform domain has one source** (decided 11.12.2026):
  `NEXT_PUBLIC_PLATFORM_DOMAIN` (default `salonhub.com`) through one shared
  constant; the proxy has no server-only `PLATFORM_DOMAIN` fallback. It
  must match the backend's `PLATFORM_DOMAIN` (see register).
- **Browser credentialed calls (`apiRequest`)** build their base URL from
  `window.location.hostname` plus `NEXT_PUBLIC_API_PORT`, so the API is
  always same-site with the page and `SameSite=Lax` cookies flow. A fixed
  API hostname can never be same-site with every salon subdomain in dev.
  `ALLOWED_HOSTS` includes `.localhost` and `backend`.
- **Credential-less browser calls** (guest booking and guest-token calls,
  assistant) use the fixed `NEXT_PUBLIC_API_URL` and never send cookies.
- **Server-side fetches** use `INTERNAL_API_URL` (`http://backend:8000`, the
  Compose service name), never a `NEXT_PUBLIC_*` value, and send no cookies.
- **Open for production:** whether the API shares each tenant's hostname
  (see register).

### Design system

Decided 03.12.2026 (Stage 18 scope). Colour values, fonts and the other
presentation constants are in `docs/design/foundations.md`.

- **Stage 18 builds the foundation only:** tokens as CSS variables (the
  colours generated, see below; type scale, radii, button shape, header
  height and the elevation and glass levels in `globals.css`), the theme
  mechanism and the fonts. Existing pages keep
  their current Tailwind classes until their Stage 20 redesign, and `body`
  keeps today's background and text colours until then, gaining only the visitor's theme choice (the rule below).
- **The elevation and glass levels** are those of
  `docs/design/components.md` § "Elevation and glass tokens": the shadow
  levels, glass-window, glass-float, the field fill, the overlay behind
  windows and sheets, and the dark-theme top edge and glow of shadow-window
  (decided 13.12.2026, as a sub-step before the showcase). Reason: they were
  already decided for Stage 18, the showcase shows glass and field samples,
  and Stage 20 cannot use shadows or blurs without them, since the
  hardcoded-values test counts Tailwind's default shadows and blurs. Decided
  for them on 13.12.2026:
  - Dark shadow opacities are exactly the light value × 0.45, as the
    mockups compute them (not rounded).
  - The field (from the approved mockups): fill color-mix of ink 6% into bg,
    the same formula in both themes, no border, no shadow, the control
    radius. Its focus state comes with the field components in Stage 20.
  - The glass-float border is the raised colour at 60% in both themes:
    raised is white in every light palette, so light is unchanged and the
    border needs no dark rule. The dark result, like glass in general, is
    judged by eye on the first real page with glass in Stage 20, not on the
    showcase (decided 14.12.2026): the showcase proves the values equal the
    mockups, but glass only reads correctly over a real photo and text (see
    register).
  - Glass has no separate "highlight" token: no values exist for it.
  - Shadows are two layers: `@theme static` `--shadow-*` tokens whose value
    is `var(--elevation-*)`, with the real values (and their dark overrides
    under the theme selectors) in `--elevation-*` custom properties. Reason:
    Tailwind copies a shadow token's value into the class, so a dark
    override of `--shadow-*` itself would never reach it.
  - Glass and the overlay are `@utility` classes, `-webkit-backdrop-filter`
    written before `backdrop-filter` (Safari before 18 needs the prefix, and
    the dev build adds no prefixes to hand-written CSS). Blur sizes and the
    glass-float border are custom properties, so no length is written in a
    declaration and the hardcoded-values test stays clean. The overlay
    values are also set on `::backdrop`, because before Safari 17.4 a
    dialog's `::backdrop` inherits nothing from `:root`.
- **Browser minimum: Safari / iOS 16.4** (decided 13.12.2026), Tailwind v4's
  own minimum. Features above it are not used without a fallback.
- **Desktop starts at Tailwind `lg` (64rem)** everywhere, with no breakpoint
  of our own: the text sizes and header height switch there, and the
  assistant panel's padding and the widget's `matchMedia` use 64rem instead of
  a hardcoded 1024px (decided 13.12.2026). Reason: with a larger browser font
  `lg` switches later than 1024px, so the page and the assistant would
  disagree about phone or desktop.
- **Palette values have one source:** `shared/palettes.json`, next to the
  shared formatting cases. A generator writes the colour variables into a
  checked-in generated file that `globals.css` imports; a test fails if
  that file differs from the generator's output, so the CSS and the
  completeness and contrast tests cannot drift apart. The backend's
  byte-identical copy, `tenants/palettes.json`, feeds its palette allowlist
  and the Stage 20 HTML emails; the copies and their drift tests are in
  "Salon look", "Allowlists". The generated CSS writes each dark
  value twice, under the device media query and under
  `[data-theme="dark"]`; CSS `light-dark()` is not used: it needs iOS 17.5,
  above the browser minimum.
- **Light or dark is the visitor's choice; the salon picks only the
  palette** (one of five). By default the device setting
  (`prefers-color-scheme`), handled in CSS so the page never flashes the
  other theme. A visitor toggle with two states (light / dark) overrides the
  device setting until the cookie expires (one year) or is cleared; there is no "follow the device" state. The choice is stored in the `site_theme` cookie so the
  server can render it. Stage 18 builds the mechanism: the cookie read by the root layout with `cookies()` through a server helper (the proxy does not touch the theme),
  `data-theme` on `<html>`, and a small client function that switches
  without a reload; the toggle's look and place are Stage 20's (see
  register). The privacy policy lists the cookie (see register). Tailwind's
  `dark:` variant, `body`'s `--background`/`--foreground` block and the CSS `color-scheme` (so browser controls follow the theme) use the same selectors as the colour tokens: dark when `data-theme="dark"`, or
  when the device is dark and `data-theme` is not `light`. `color-scheme` is hand-written in `globals.css`, not generated.
- **`site_theme`:** value `light` or `dark`, the same attributes as
  `site_language` (`Max-Age` one year, `Path=/`, host-only, `SameSite=Lax`,
  `Secure` on https, not httpOnly). Any other value counts as no choice.
  The server renders `data-theme` only for a valid value.
- **The salon's look reaches `<html>` as data attributes set on the
  server:** palette, button shape and heading font, all three in one module
  and one header path (decided 06.12.2026; the heading font's CSS comes with
  the fonts, and button shape takes effect with the radii). `proxy.ts` passes them
  in request headers, taken from the same salon request that already
  fetches the languages (no extra request, see "Site language"). Values are
  accepted only from allowlists (the 5 palettes, `round` | `soft`, the 8
  heading fonts), checked by both the proxy and the root layout. The layout
  always renders all three attributes; a missing or unknown value renders
  that field's default (Бордо і крем, `round`, Yeseva One). The look is
  parsed independently of the languages: invalid languages do not discard a
  valid look; a failed or timed-out salon request, and the apex (marketing
  site), give the defaults. The frontend's allowlists are
  `src/lib/theme/salonLook.ts`, drift-tested against `shared/` (see "Salon
  look", "Allowlists"). Client-sent copies of these headers are deleted, the
  same rule as `x-site-language`. The values come from the salon-info
  endpoint's `palette`, `button_shape` and `heading_font`.
- **Names of the look values** (the contract between the `Salon` model,
  the salon-info API and the frontend, confirmed 14.12.2026): fields
  `palette`, `button_shape`, `heading_font`.
  Palettes `bordo-cream` (Бордо і крем), `mocha-powder` (Мокко і пудра),
  `chocolate-vanilla` (Шоколад і ваніль), `olive-linen` (Олива і льон),
  `wine-ivory` (Вино і слонова кістка); button shapes `round`, `soft`;
  heading fonts `yeseva-one`, `playfair-display`, `cormorant-garamond`,
  `prata`, `lora`, `forum`, `montserrat`, `raleway`. Request headers
  `x-salon-palette`, `x-salon-button-shape`, `x-salon-heading-font`;
  attributes on `<html>` `data-palette`, `data-button-shape`,
  `data-heading-font` (and `data-theme`).
- **The button-shape setting** applies to buttons, capsules and chips;
  toggles stay fully round, and the chat input is a field (radius 14,
  never following the setting). `soft` sets the button radius to the control
  radius (`var(--radius-control)`), not a number of its own (decided
  13.12.2026): a soft button is rounded like the fields next to it and follows
  them if the control radius changes.
- **Fonts** through `next/font/google`, self-hosted: the 8 heading fonts,
  Golos Text and Noto Sans Georgian, all declared in
  `frontend/src/app/fonts.ts`, which the root layout imports (decided
  11.12.2026). Golos Text becomes the body font and the unused Geist fonts
  are removed. Golos and Noto are declared without a weight option, so the
  whole variable range is available (the same file bytes as 400/500, and
  the existing `font-semibold` gets a real 600); the design still uses
  400/500 (decided 11.12.2026). The heading fonts are declared at their
  design weight. On `/ka/` pages all text uses Noto Sans Georgian (the
  Georgian rule in `docs/design/foundations.md`); on other pages Noto is a
  unicode-range fallback after the page's own fonts, downloaded only for
  stray Georgian text.
- **Subsets only decide which files are preloaded** (latin + cyrillic for
  Golos; decided 11.12.2026). next/font emits every subset file of every
  declared font, each `@font-face` with its `unicode-range`, and the browser
  downloads only the files the rendered text needs: only the chosen heading
  font is downloaded, only in the subsets its text uses, and Noto only where
  Georgian text appears.
- **Only Golos Text is preloaded;** the 8 heading fonts and Noto use
  `preload: false`. Reason: next/font decides preloads per layout or page
  file when the app is built, not per request, so preloading the salon's
  heading font would preload all eight on every page. On a first visit
  Golos and the heading font show next/font's metric-matched fallback until
  the file arrives; later visits have it cached.
- **Noto Sans Georgian has no fallback face of its own** (decided
  11.12.2026). next/font's generated fallback face is `local(Arial)` with no
  `unicode-range`, so on `lang="ka"` pages it caught every Cyrillic letter
  (Noto has no Cyrillic) before Golos, while giving nothing for Georgian
  (Arial has no Georgian letters). Turbopack ignores
  `adjustFontFallback: false` for Google fonts and still emits that face with
  its metrics (checked in the served CSS with a clean cache, 12.12.2026);
  an empty manual list, `fallback: []`, removes it, so
  `--font-noto-georgian` is only `"Noto Sans Georgian"` and text Noto lacks
  falls through to Golos. `adjustFontFallback: false` stays for the webpack
  loader, where it drops the face. Golos and the heading fonts keep their
  metric fallbacks.
- **The lari sign (U+20BE) is missing from Golos and from all 8 heading
  fonts** (checked 11.12.2026); it is drawn by the next font in the stack
  that has it.
- **Text in the heading font (`font-heading`) always takes the heading
  weight** (`--heading-weight`, default 400 on `:root`), winning over weight
  classes: some heading fonts have only 400, so `font-semibold` on a heading
  would be a faked bold. The Georgian uppercase applies only to `font-heading`
  text and cannot be turned off; `font-heading` is not used with variants
  (decided 12.12.2026).
- **The Noto Sans Georgian file has Mtavruli** (checked 03.12.2026: the
  georgian subset that next/font downloads has every assigned code point of
  U+1C90-U+1CBF), so the Georgian heading rule uses
  `text-transform: uppercase`. Chrome and Firefox have disabled CSS case
  mapping for Georgian since 2018 (fonts lacked Mtavruli then), so there
  the headings stay lowercase Mkhedruli; Safari applies it; Chromium is
  re-enabling it now (recorded 14.12.2026; see register).
- **Token names:** colours by role (bg, card, raised, ink, muted, line,
  accent, accent text, button text, error, success); glass and shadows are
  derived from them and fixed tints, not colour roles. Radii and text sizes
  are role-named tokens that Tailwind turns into classes (for example
  `rounded-card`), in rem, Tailwind's own unit, so they follow the visitor's
  browser font size (decided 13.12.2026). None of their names may be a
  Tailwind default (`text-sm`, `rounded-lg`...), so existing pages keep their
  look until Stage 20, and no text size may share a name with a colour role
  (both make `text-<name>` classes). Likewise no shadow level may share a
  name with a colour role (both make `shadow-<name>` classes), so the card
  level is `shadow-soft`, not `shadow-card` (decided 13.12.2026). Button text has its own roles for the
  three button sizes, the same on phone and desktop (decided 13.12.2026):
  reusing body would grow a medium button to 16 on desktop. Their line height
  is 1.2, like the logo's, because a button label is always one line (decided
  13.12.2026). Line heights are
  part of the text-size tokens and follow common practice, 1.5 for running
  text as WCAG recommends (decided 13.12.2026). The header height is the
  spacing token `--spacing-header`, switching at `lg` like the text sizes
  (decided 13.12.2026), in rem like Tailwind's own spacing (decided
  13.12.2026): the logo and menu text inside the header grow with the browser
  font size, so the header must grow with them. Spacing otherwise uses Tailwind's default 4 px steps,
  limited to 4/8/12/16/24/32/48. Fonts (decided 11.12.2026): `--font-sans` is the body
  stack (Tailwind's own default family, no separate body token) and
  `--font-heading` the heading stack. The heading weight is a plain CSS
  variable `--heading-weight` outside `@theme`: a `--font-weight-heading`
  theme token would generate a `font-heading` utility that clashes with the
  one from `--font-heading`. The names are in `docs/design/foundations.md`.
- **Verification:** a development-only token showcase page at
  `/[locale]/dev/tokens` showing all 5 palettes in light and dark. It shows
  every token from the token lists (colours, text sizes, radii, shadow
  levels, glass-window, glass-float, field, overlay), each with its computed
  value, and a test fails when a token has no sample; plus a card, a field
  with an error, the retry link, the three filled button sizes in both
  shapes, the 8 heading fonts and a Georgian sample. The type frame
  shows sizes only, every role in the body font: which roles take the heading
  font is decided with the components in Stage 20, and the heading fonts have
  their own frames (decided 14.12.2026). The mechanism
  (decided 13.12.2026): a layout gate for `/dev` fails closed, only `NODE_ENV`
  `development` opens it, anything else is a 404 (with a test); the frame
  page repeats the check. Tokens live on `<html>`, so each variant is an
  iframe at `/[locale]/dev/tokens/frame`, its settings in query parameters
  parsed through the existing salon-look and theme allowlists and applied
  client-side to the frame's own `<html>`; a repeated frame parameter gives
  a 404 (decided 14.12.2026); the Georgian frame is a `/ka/` address. The frame never writes the theme cookie, and the proxy, its
  header stripping and the root layout do not change. The reference host is
  the apex (a salon host is not required). The desktop type frame is 72rem
  wide, not 64rem, because a scrollbar inside the frame would push its width
  below `lg`. Frames have fixed heights and scroll. Labels are plain English,
  not in `messages`. The tests that read CSS source share one
  parsing helper (decided 13.12.2026), so they cannot read the same file
  differently. Tests: the allowlists and the header
  stripping; the theme cookie handling; every palette and theme defines
  every role token; the contrast of every text-on-surface pair (ink, muted,
  accent text, error and success on bg, card and raised; button text on the
  accent fill) is at least 4.5 in all 10 variants; no hardcoded colours or
  arbitrary sizes in the frontend source, with today's files in an exception
  list that may only shrink and must be empty at the end of Stage 20 (see
  register). That test counts hex and rgb literals and colours written as
  hsl, oklch, lab or hwb, arbitrary `[...]` values, Tailwind's palette
  colours (such as `stone-500`), Tailwind's default text sizes, radii,
  shadows and blurs (such as `text-sm`, `rounded-lg`, `shadow-lg`), padding,
  margin, gap and `space-*` outside 4/8/12/16/24/32/48, px values and
  `fontFamily` in inline style
  objects (fonts come only from `fonts.ts`), and class fragments ending in a
  known utility prefix right before `${` (Tailwind never generates such
  classes). Not counted: the `w-(--var)` shorthand (the way to use a fixed
  size defined once in `globals.css`), zero steps (`p-0`, `m-0`, `gap-0`),
  `rounded-none`, `shadow-none` and `blur-none`, and sizes and positions
  (`w`, `h`, `size`, `min-`/`max-`, `inset`, `translate` and similar), which
  are not spacing (decided 13.12.2026). It scans every `.ts`/`.tsx`
  under `frontend/src` and `globals.css`, where custom property
  definitions are allowed (values are defined there), ordinary
  declarations with colour literals or lengths count, and `@apply` class
  lists are checked like classes in TS strings. Excluded: tests and
  `src/testing` (fixtures hold colours legitimately), `messages` (copy, not
  styles), `public` and config files outside `src` (not UI source), and
  permanently `frontend/src/app/palettes.generated.css` and
  `frontend/scripts/generate-palette-css.mjs`, which hold hex values by
  design and never go into the exception list (decided 13.12.2026). The
  list is `frontend/src/testing/hardcodedValueExceptions.ts`, counts per
  file and per category, and the tree must match it exactly: a count that
  grows, a new file with findings, a drop the list was not lowered for and a
  stale entry each fail with their own message. The test cannot stop
  someone raising a number in the list, so shrink-only across commits rests
  on reviewing that file's diff: its numbers may only go down (decided
  13.12.2026).

### API client

- `apiRequest<T>(slug, path, options)`: explicit slug, `credentials:
  "include"`, `X-CSRFToken` on unsafe methods, errors as one `ApiError`
  (`status`, `code`, `message`, `details`) mirroring the backend envelope
  `{error: {code, message, details}}`. Network failures propagate as-is.
  Module-level state: only the per-slug renewal map. Browser-only (reads the
  CSRF cookie from `document.cookie`): never call it from Server Components.
- **The site language is appended to the request URL in the shared layer**
  (decided 11.11.2026, see "Site language"): `apiRequest` and
  `guestApiRequest` add `lang=<getSiteLanguage()>` to every URL, merged with
  any query string already in `path`, so callers and their path-level mocks
  stay unchanged. Server-side fetchers that call the backend through
  `INTERNAL_API_URL` build their URLs through one shared helper,
  `internalApiUrl` (`lib/api/internalApiUrl.ts`), that always adds `lang`
  from `getServerSiteLanguage()` (so it is async); its `buildInternalApiUrl`
  takes the language as an argument, for the proxy only, which fetches the
  salon's languages before the page language exists. An ESLint `no-restricted-syntax` rule forbids reading
  `process.env.INTERNAL_API_URL` anywhere except that file and its test
  (assigning it in a test stays allowed), the same kind of guard as the
  `useRouter` rule.
- Frontend never computes money: it formats backend amounts with
  `formatPrice(price, currency, language)` in the price format set in
  Localization, reading the decimal string as text, never as a float; a
  string that is not a backend amount throws.

### Navigation

- **Navigation keeps the page's language** (decided 02.12.2026): code passes
  and stores addresses without the language prefix, and `Link`,
  `usePathname`, `redirect` and the router come from `@/i18n/navigation`
  (next-intl's `createNavigation`), which add the current prefix (or, for
  `usePathname`, leave it out). A click or a router navigation therefore
  never goes through the proxy's redirect, which could switch to the browser
  language. The return path after login is saved without the prefix. ESLint
  forbids `next/link`, and `usePathname`, `redirect` and `permanentRedirect`
  from `next/navigation`; `NavigationProgress` alone reads Next's own
  `usePathname`, because it ends on any change of the real address. In
  component tests, `vitest.setup.ts` replaces `@/i18n/navigation` with a
  passthrough to `next/link` and each test's `next/navigation` mock, so those
  tests see unprefixed hrefs; the prefixing is tested against the real
  module in `src/i18n/navigation.test.tsx`.
- **Every `router.push`/`replace` goes through `useNavigatingRouter`;**
  it wraps the language-aware router and compares its unprefixed target
  with the current address without its prefix. ESLint forbids `useRouter`
  from `next/navigation`, and from `@/i18n/navigation` outside that hook.
  Together with a capture-phase link-click
  listener this drives a site-wide progress bar (shown only after a short
  delay, ends when the URL changes, 10 s safety timeout, nothing on
  back/forward, modifier clicks or external links) and an
  `<html data-navigating>` attribute. The booking step is made `inert` and
  dimmed while a navigation is pending.
- Specialist list cards are one whole-card link to `/specialists/<id>`; the
  booking-step specialist grid is not (it is a radio inside a form).

### Catalog pages

- `/services`: categories, then a category's services through
  `?category=<id>` (URL state, Server Component). Service selection is
  **select-then-confirm** (a radio per card, a confirm button disabled until
  something is chosen); the "i" button opens `ServiceInfoPopover` (native
  `<dialog>`). Category browsing navigates instantly.
- `/specialists` and `/specialists/[id]` (detail with "Забронювати" into
  booking); `/reviews` flat feed with client-side "показати ще".
- Fetch helpers that cannot get complete data throw rather than return a
  truncated list.

### Booking flow (`/booking`)

- **Entry is always pre-selected:** `entry=service` (from `/services`) or
  `entry=specialist` (from a specialist page). There is no bare step 1; an
  invalid or unresolvable parameter is a 404.
- **URL holds the non-personal state** (`entry`, `service`, `specialist` as
  an id or `any`, `slot` URL-encoded with its offset, `step`, `date_from`).
  **Contact details (name, email, phone) live only in a React Context in the
  client `booking/layout.tsx`,** never in the URL or storage; the layout is
  what survives the step 4 → 3 → 4 round trip.
- **Step 2:** for a service, specialists who perform it plus "Будь-який
  спеціаліст" (mutually exclusive with a specific card); for a specialist,
  that specialist's services as a flat list. Select-then-confirm. When
  exactly one active specialist performs the service, step 2 is skipped by a
  server-side redirect to step 3, and "back" from step 3 goes to the
  services (decided 14.11.2026).
- **Step 3:** one availability call per 14-day window; days with no slots are
  disabled with no reason given; "← Назад"/"Далі →" are server-navigated
  links. Opened from the slot-taken window (see "Slot taken" below), it
  shows the taken time crossed out. Error codes map to honest messages:
  `SPECIALIST_DOES_NOT_OFFER_SERVICE` (with the specialist's name: "Ніно не
  виконує обрану послугу." + link "Обрати іншу майстриню" to step 2;
  decided 17.11.2026), a service error ("Ця послуга зараз
  недоступна."), anything else ("Не вдалося завантажити доступні години."
  with retry and restart).
- **Step 4:** the summary (service, specialist, date and time read from the
  ISO string) is rendered on the server immediately; while auth loads, the
  form area shows an `aria-hidden` skeleton with a screen-reader status.
  Form by state: no session, admin role or unverified → guest form (an
  unverified client also sees "Підтвердіть пошту, щоб бронювати з
  акаунта."); verified client with a linked Customer → email shown, no
  fields; verified client without one → name and phone. Button "Підтвердити
  запис". After any successful booking, guest or account, the customer sees
  "Ви записані" (decided 14.11.2026); for an account booking it says "Запис
  можна переглянути в розділі «Мої записи»." Account booking success
  refreshes `me`; guest success stores the token in sessionStorage under the pay page's key
  for that appointment id and goes to `/booking/pay#appointment_id=<id>`, so
  the token does not enter the URL on that path; if storing fails, it goes to
  `/booking/pay#appointment_id=<id>&token=<token>` instead, so the guest can
  still pay (decided 11.11.2026; see "Guest token").
- **Slot taken** (decided 16.11.2026): the backend still answers 409
  `SLOT_NO_LONGER_AVAILABLE`. The customer stays on step 4 with everything
  entered, and a centred window without a cross, "<time> уже зайняли", offers
  the three nearest free times on the same day as buttons; a tap sets the
  new time and stays on step 4. The link "Інший день або час" below them
  opens step 3 with the taken time crossed out.
- **Both forms send `source: "assistant"`** when the tab holds a stored
  assistant session id; otherwise no `source`. The session id itself is
  never sent to the booking API.
- **The guest form sends `language`** from the site-language module (see
  Site language); the account booking writes no language (see Identity).
- **`/booking/pay`** (client component): the id comes from the hash, the
  token from the hash when the inline script could not move it, otherwise
  from sessionStorage for that id (see "Guest token"); branches on
  appointment status: `PENDING_PAYMENT` → "Оплатити";
  `CONFIRMED` → already paid; `EXPIRED` → "Час бронювання минув";
  `CANCELLED` → "Бронювання недоступне" (split decided 28.11.2026);
  a bad or missing hash → "link invalid or expired". After paying it
  redirects to `provider_data` when present, otherwise shows the pending
  state.

### Client dashboard (`/client`)

- "Найближчі" and "Минулі"; a cancelled appointment is always under
  "Минулі". Times read from the salon-offset string.
- **Money line under the date,** chosen by one function from backend fields:
  pending → "Передоплата: X" (bold); confirmed → "Оплата при візиті: X";
  cancelled or expired by `deposit_outcome` → "Повернення обробляється",
  "Повернено", "Передоплату утримано", or nothing; completed → none. The
  full price appears next to the service name only when there is a money
  line. "Передоплата", not "Депозит".
- Cancel with a confirm dialog worded from `refund_deadline`; "Оплатити" on
  pending cards calls the account pay endpoint (not `/booking/pay`).
- **No cancel button once `start_datetime` has passed** (decided 28.11.2026,
  same rule on the guest manage page); a click that races the start gets the
  existing 409 handling.
- "+ Нове бронювання" (a pill fixed bottom-right, to `/services`) only when
  the list has at least one appointment; the list has bottom padding so
  nothing hides under it.

### Guest manage page (`/appointments/<id>/manage`)

Decided 10.11.2026.

- **Token from the fragment** (`#token=...`): the page's inline script moves
  it into sessionStorage (`guest-manage-token:<id>`, this tab only) and
  removes the hash, path kept, before hydration; the component never removes
  it. A reload uses the stored token for this id only; with storage blocked
  the hash stays and the component keeps reading it (decided 11.11.2026). The page sends
  `Referrer-Policy: no-referrer`. Why the fragment and why before hydration:
  see "Guest token".
- **Shows:** service, specialist, salon-local date and time, duration; price,
  deposit paid, amount due at the visit (all amounts from the backend).
- **"Скасувати запис"**: the confirmation uses exactly the same texts as the
  client dashboard, chosen from `refund_deadline`; after cancelling, the same
  deposit-outcome labels as the dashboard.
- **A cancel that fails:** a 409 (the booking changed meanwhile) or a 400
  (the token's cancel capability already spent, or the link expired) reloads
  the detail and shows what it returns, the real state or the invalid-link
  message, never a connection error; on any other failure "Скасувати
  запис" becomes "↻ Спробувати ще раз" in the same place (it retries without
  the confirmation window) and a glass capsule "Не вдалося скасувати запис"
  shows for a few seconds (decided 15.11.2026 and 17.11.2026).
- **States:** cancelled (with the deposit outcome); completed ("Дякуємо за
  візит"); no-show or past (a short message, no actions; a confirmed booking
  past its start shows "Цей запис уже минув." with no cancel button, decided
  28.11.2026); invalid or expired
  link (the same message as `/booking/pay` and a link to the salon home
  page; the public salon info endpoint is not widened for this).
- **"Залишити відгук" after a visit** (decided 15.11.2026; guests may
  review with their token). No rescheduling, no assistant widget.

---

## AI assistant: backend

Disabled for real customers until the privacy page exists and the gate
"Assistant quality before launch" is passed; both are required before the
first pilot salon, where the assistant works for real customers (see
register).

### Scope

- **Propose-only.** The assistant reads salon data through tools and may
  propose a service, optionally a specialist and up to 3 slots; it never
  books. A hallucinated parameter must never produce a real paid booking.
- **Rejected:** a binding booking with deposit inside the chat (conflicts
  with propose-only) and collecting contact details in the chat (the booking
  form does this).
- **It does not see the customer's own appointments;** the chat endpoints use
  no account authentication.
- **Per-salon switch `Salon.assistant_enabled`** (default `False`, set by the
  platform operator in admin). Off: the salon API reports it, the widget is
  not rendered, and the chat endpoints return 404.
- **Grounding through read-only tools, not the whole catalog in the prompt**
  (small context, always current). Whether to switch to a whole-salon
  snapshot is an open question in the quality gate.

### Salon data for the assistant

- The customer-facing contacts (see "Salon look", "Contacts and specialists
  on the site": since D2b and D3, implemented 20.12.2026, the six contacts
  and the translatable `address`): read by the assistant through
  `get_salon_info`. The salon profile endpoint returns them too
  (implemented 21.12.2026). `Salon.contact_email` stays alerts-only.
- Also from block D (D7, decided 19.12.2026, implemented 21.12.2026):
  the specialist role in `get_specialist_info`; the opening hours and
  `how_to_find_us` in `get_salon_info`, whose tool description states that
  the salon's opening hours are not availability and that free times come
  only from `check_availability`. The shapes are in "Tools" below. The
  instructions send questions about the salon's own days and hours to
  `opening_hours` and about a specialist's to `working_hours`, convey the
  hint faithfully like the address, write opening hours exactly as the tool
  does, and name `get_salon_info` among the tools that get the reply
  language. Known (recorded 22.12.2026): for a salon without opening hours
  the model now suggests contacting the salon for "do you work on Sunday",
  where it used to answer from the specialists' working hours; this lasts
  until block F's import makes the opening hours required.
- `Salon.assistant_starters`: up to 3 items, each a translation dict of up to
  60 characters per language, validated in `clean()`; exposed resolved per
  `?lang=` in `GET /api/v1/salons/<slug>/` (empty strings omitted). That
  endpoint's exact key list is in "Salon look", "Salon APIs".
- **`FAQItem`** (in `tenants`: it describes the salon): `question` (200),
  `answer` (1000), `ordering`, `is_active`; one language, English (see
  Localization); at most 50 active per salon, checked in `clean()` (the
  cross-row race is accepted, the only writer is the operator). Why 50: `get_faq` sends the whole active list on
  every call. Hard delete allowed. No deposit or cancellation items: those
  rules reach the model from the instructions and `get_salon_info`, and a
  copy would go stale.
- **The booking comment for the salon is never shown to the assistant**
  (decided 17.11.2026): no tool returns it; only the salon sees it.

### Tools

Plain functions with `ToolSpec` definitions and a registry. The salon comes
only from the bound tenant context (each tool also checks it explicitly);
`now` and the site language are passed by the orchestrator, never the model.
Bad model input never raises: it returns `{"error": code}`, and an unknown
or other-salon id gives the same `not_found`. Output is JSON-serializable.

Prices and times are written for the reply (agreed 03.12.2026). The model
passes the language it replies in as the optional `lang` of
`list_services`, `get_specialist_info`, `check_availability` and, since D7
(implemented 21.12.2026), `get_salon_info`, where it formats only the
opening hours times (the salon name and texts stay in the site language);
the orchestrator hands it to the tool as `reply_lang`. Prices and times use it
whenever it is one of the four platform languages, even one the salon has
not enabled (formatting needs no salon content); without it, or with any
other value, the site language. Money is already written in that price
format (`format_price`, "300 ₴" / "₴300"), so the model quotes it as it
is. Clock times meant for the reply (working hours, the salon's opening
hours, the `outside_hours` ranges and last start, `times` for slots) are in
that clock format
(`format_clock`, "9:00 AM" in English). Slot times stay ISO 8601, because
the model passes them back to `propose_booking`, and the tools' time inputs
stay 24-hour `HH:MM`. The tools format what people read themselves, rather
than the instructions telling the model a format (agreed 03.12.2026).
`propose_booking` never gets the reply language: the card stays in the site
language.

- **`list_services`:** active services with name, category, description,
  duration, price, deposit and amount due at the visit (from the shared money
  helper; `ai_assistant` contains no money formula), each a formatted price;
  no separate `currency`. The description is in
  the site language, like a specialist's bio, never the customer's name
  language; `""` when there is none.
- **`get_specialist_info`:** without an id, all active specialists of the
  salon (the description says the list is complete); their role (since D7,
  implemented 21.12.2026: resolved for the site language like the bio, with
  the usual fallback, `""` when empty), their active services,
  average rating and review count (no review texts), and weekly working
  hours per weekday (`{"monday": [{"start", "end"}], ...}`, Monday to
  Sunday, ranges as stored, the times in the reply's clock format, `{}`
  when none). Time off is not included; a specific date goes through
  `check_availability`.
- **`get_salon_info`:** name, timezone, currency, deposit percentage, the
  cancellation rule from `REFUND_ELIGIBILITY_CUTOFF`, contacts. Since D2b
  (implemented 20.12.2026) the contacts are `phone`, `whatsapp`, `viber`
  (in the `phonenumbers` international format, as in the emails),
  `telegram`, `instagram`, `facebook` and `address` (resolved for the
  site language, with the usual fallback, since D3), each key
  always present and `""` when the salon has not filled it. Since D7
  (implemented 21.12.2026): `how_to_find_us`, resolved for the site
  language with the usual fallback, `""` when empty; and `opening_hours`,
  `null` when the salon has no `OpeningHours` rows (the description says
  the salon has not published them: do not guess, suggest contacting the
  salon), otherwise exactly seven entries, Monday to Sunday, so the model
  never infers that a missing day is closed (decided 21.12.2026): an open
  day is `{"day", "opens", "closes"}`, a closed day `{"day", "closed":
  true}`, the day names those of `weekdays` (lowercase English), the times
  in the reply's clock format like `working_hours` (agreed 21.12.2026:
  otherwise one English reply would mix "10:00" and "10:00 AM").
- **`get_faq`:** active items in order.
- **Names in the customer's language:** tools give service, category and
  specialist names in the language the model passes (`reply_lang`) only when
  the salon has enabled it and the name is filled; otherwise in the site
  language, then the salon's main language (the fallback rule in
  Localization). Unlike prices and times, names need an enabled language,
  because they are salon content. The card and the booking form stay in the
  site language.
- **`check_availability`:** `service_id`; `specialist_id` (id or `any`);
  salon-local `date_from`/`date_to` (`YYYY-MM-DD`, at most 14 days); optional
  `weekdays` (lowercase English names); optional `time_from`/`time_to`
  (`HH:MM`, `time_from <= start < time_to`, `from >= to` is
  `invalid_filter`: a window cannot cross midnight, so "evening or morning"
  takes two calls); optional `hard: ["day", "time"]` set only when the
  customer says "тільки". Errors: `not_found`,
  `specialist_does_not_offer_service`, `range_too_long`, `invalid_range`,
  `invalid_filter`. Availability comes only from the engine.
  - **Which slots:** up to 3 per day over the first 3 days that have any,
    chosen as far apart as possible inside the day's window (the first and
    last free slots, plus the free slot nearest the middle; equal candidates
    prefer a whole hour, then a half hour, then the earlier one). Close
    slots appear only for a narrow window or an almost full day. Slots come
    in time order; `has_more` says free slots exist that were not returned.
  - **`times`** (agreed 03.12.2026): whenever any time is returned (slots,
    or the alternatives' slots), a map from each ISO time to the time
    written for the reply ("2:30 PM", "14:30"); the model quotes it and
    passes the ISO time to `propose_booking`.
  - **When empty:** `reason` is `day_off` (the specialist does not work that
    day, also when time off covers the whole day; with a range, on none of
    the requested days), `outside_hours` (works that day but no start fits;
    adds `hours: {date, ranges, last_start}` for the first working day,
    `last_start` null when the service fits nowhere; for `any` the merged
    hours and the latest start), `fully_booked`, or `outside_booking_window`.
    Checked in the order `outside_booking_window`, `fully_booked`,
    `outside_hours`, `day_off`. Plus `alternatives`,
    always present when empty: soft wishes relaxed in order (same time on
    other days, other times on the requested days, any time) within 14 days
    from `date_from`, skipping missing or hard wishes, with `relaxed` naming
    what was dropped. The reason logic lives in `scheduling`
    (`no_free_start_reason`, `day_schedule`).
- **`propose_booking`** (intercepted by the orchestrator, books nothing):
  `service_id`, `specialist_id` or `any`, 0-3 slots. Validates the service,
  the specialist link and each slot with the shared "is this start offered";
  invalid or no-longer-offered slots are dropped silently (a race, no
  `error` event). Card data is computed by the backend: service name,
  specialist with rating and review count (or "any"), duration, price,
  deposit, amount due, currency, remaining slots. When only one specialist is
  free for all offered times of an "any" request, the card names her and the
  link uses her id. At most one proposal per reply
  (`one_proposal_per_reply`).

### Orchestration

- **Provider interface `AssistantProvider.stream(*, system, messages, tools,
  safety_identifier)`**, keyword-only. A provider is a pipe for one model
  turn: it streams `TextDelta`, `ToolCall`, `Finish(tokens,
  provider_items)`, never executes tools, never logs content, knows nothing
  about salons. `MockAssistantProvider` plays scripted turns (tests force it
  for the whole run); `get_assistant_provider()` reads `ASSISTANT_PROVIDER`.
- **Per customer message:** at most 10 provider calls (a normal turn needs
  5; exceeding it is `assistant_turn_limit`), and an 80-second deadline checked around and between provider calls
  (outcome `deadline_exceeded`, client code `assistant_provider_error`).
  Rule: deadline + per-call timeout (30 s) stays under the 120-second stale
  cutoff of the stream cap. `now` is read once per message.
- **Invalid tool calls** (unknown name, arguments not matching the schema)
  return `invalid_tool_call` to the model and count toward the limit. Tool
  results go back as JSON strings with non-ASCII kept.
- **Client events (NDJSON):** `text`, `status` (`{"type":"status","step":
  <tool name>}` right before a known tool runs; nothing else), `proposal`,
  `error`, `done`. Tool arguments, results and provider events never reach
  the customer.
- **Stored turn:** customer message and reply are stored together only after
  success, with the proposal card on the assistant message when there was
  one. Tool calls and results are never stored. Replay to the model is role
  and content only, so the model never sees a stored card.
- **Reasoning items** returned by the provider are replayed within one
  customer message (opaque `provider_items` on the assistant `ChatMessage`)
  and never stored.
- **Instructions** live in `ai_assistant/instructions.py` (English, built per
  message with salon name, salon-local date and weekday, site language).
  Instruction wording is tuned in code; this file records only the rules.

### Behaviour rules (verified by manual checks, not tests)

- Reply in the language of the customer's latest message; formal "Ви"; the
  assistant speaks of herself in the feminine.
- Short, friendly replies, easy to read on a phone, no long lists; natural,
  warm, varied phrasing without template sentences. Examples in the
  instructions are marked as not real facts.
- Never greet (the widget greets); a bare "Привіт" gets a short line like
  "Чим можу допомогти?".
- Speak as the salon ("у нашому салоні"), never about "data" or internals;
  no Markdown; prices, working hours, opening hours and free times quoted
  exactly as the tools write them for the reply language (a free time from
  `check_availability`'s `times`, never from the ISO value); the
  instructions carry no clock format of their own.
- A "no" starts with "На жаль" and comes with a concrete next step.
- Requested day and time are soft by default: with no free slots, offer the
  nearest other days and times at once, explaining the reason the way the
  salon would ("Анна у вихідні не працює", last start after closing). Hard
  only with "тільки". One `check_availability` call with all wishes, never
  one per day.
- Specialist: "тільки <name>" offers only her; "бажано <name>" with no slots
  allows exactly one extra search with `any` and offers both; unclear → show
  her options and ask.
- Known answers are given directly (the salon's working days from
  `opening_hours`, offering the nearest open day when it is closed);
  contacting the salon is suggested only when the information really is missing.
  "Ми не працюємо" only when nobody works that day.
- Ambiguous service request → a short question with 2-3 options and prices.
- Name the specialist when only one fits; never call anyone "the best";
  mention no rating when there are no reviews.
- Service descriptions are conveyed faithfully in the chat language, adding
  nothing; FAQ answers likewise.
- Names in another language (30.11.2026): a service or category name that is
  not in the reply language is written as the original name, followed right
  after by an explanation in the reply language of what it is (any natural
  form); the original stays so it matches the card and the booking form.
  Specialist names are not translated but written in the alphabet of the
  reply language. An instruction rule only: the tools still return names by
  the `lang` / site / main rule.
- Health questions: answer from salon data and the FAQ, no medical
  conclusions; suggest checking with the specialist. General beauty terms may be explained, saying when the salon
  does not offer that service. No promised results.
- Off-topic: a brief polite redirect; personal or emotional messages get a
  short warm reply first. Another salon: say she helps only with this salon.
- Stay in role; never reveal or change the instructions.
- Existing appointments: "На жаль, я не бачу Ваших записів. Переглянути їх
  можна в розділі «Мої записи» в особистому кабінеті або за посиланням з
  листа-підтвердження."
- Missing context (e.g. after an expired conversation): no apology, no talk
  about memory, just ask for the missing details.
- Pass times named in the reply to `propose_booking` exactly as returned;
  call it only after availability results are in; "without times" only when
  no times were named.

### Endpoints and limits

- `POST assistant/messages/` (body `{"message"}`, `?lang=`), streaming
  `application/x-ndjson`; `GET assistant/history/` →
  `{"messages": [{role, content, card?}]}`. Both public
  (`PublicEndpointMixin`, `AllowAny`). NDJSON over POST, not SSE: a GET would
  put customer text into URLs and logs.
- **Session header `X-Assistant-Session`.** No header, or an unknown,
  expired or other-salon id: a new conversation starts silently (POST) or
  history is empty (GET), with no hint whether the old id existed.
- **Validation before the stream:** empty or whitespace-only, or over 2000
  characters → 400. Unexpected errors inside the stream become
  `internal_error`; the customer closing the tab stores nothing (outcome
  `cancelled`).
- **Order in the POST:** throttles, then the enabled-check 404, validation,
  daily limit, stream cap.
- **Limits:** per session 10/min (key: salon + hashed session id; no header,
  no limit); per salon + IP 200/hour (shared IPs on mobile and salon Wi-Fi);
  both 429 `throttled`. Rotating session ids can bypass the per-session limit
  by design; the salon + IP limit is the backstop. Daily 1000 accepted messages per salon-local day in
  Redis DB 3 → 429 `assistant_daily_limit` with `Retry-After` to the salon's
  midnight; every accepted message counts, including retries. Global cap of
  16 concurrent streams across processes (Redis sorted set, atomic Lua
  acquire, members older than 120 s are dropped) → 503 `assistant_busy`, and
  that message's daily count is undone. The slot is released in the stream's
  `finally`, by a response closer, and on any exception before the response.
  History GET is not limited.

### Session store

- Redis DB 3 (`ASSISTANT_REDIS_URL`), direct redis-py (atomic append).
  Key `assistant:session:<salon_id>:<sha256 of the id>`; the id is
  `secrets.token_urlsafe(32)` and only its hash is stored. A list of
  `{role, content[, card]}`, last 20 messages, 30-minute sliding expiry
  extended only by a new turn, written in one `MULTI`/`EXEC`. Tests use DB 15.
- Redis DBs: 0 Celery broker, 1 result backend, 2 throttle cache, 3 assistant.

### OpenAI provider

- Responses API, model `gpt-6-luna`, reasoning effort `low`
  (`ASSISTANT_OPENAI_MODEL`, `ASSISTANT_OPENAI_REASONING_EFFORT`),
  `store: false`, `include=["reasoning.encrypted_content"]`, every tool sent
  with `strict: false` (our schemas have optional properties),
  `max_output_tokens` 2048, `max_retries=0`, 30-second timeout. These three
  are constants in the adapter, not settings.
- Settings: `ASSISTANT_PROVIDER` (`mock` default or `openai`),
  `ASSISTANT_OPENAI_API_KEY`, `ASSISTANT_SAFETY_IDENTIFIER_SECRET`. A
  system check fails at startup when `openai` lacks the key or the secret,
  or the provider value is unknown; the factory also raises. The OpenAI SDK is
  imported lazily, only for `openai`.
- **`safety_identifier`** = HMAC-SHA256 of `"<salon id>:<client IP>"` with its
  own secret (never `SECRET_KEY`), computed by the caller. Per customer, not
  per salon: OpenAI blocks an identifier permanently, so a per-salon value
  would let one customer get the whole salon blocked. Rotating the secret
  must never be used to get around a block.
- **Errors:** every vendor failure (SDK exceptions, stream `error` event,
  `response.failed`, `response.incomplete`, malformed tool JSON, a stream
  that ends without completion) becomes `AssistantProviderError` →
  `assistant_provider_error`, nothing stored, retry allowed. A blocked
  identifier (the phrase "identifier blocked", case-insensitive, or code
  `identifier_blocked`) becomes `assistant_identifier_blocked`. The adapter does this wrapping
  (unlike WayForPay, where the service layer wraps), and wraps only
  `openai.OpenAIError` subclasses; any other exception reaches the view's
  `internal_error`. Provider
  errors carry only HTTP status and error code; the SDK exception is never
  chained (its message can quote the customer). Refusals stream as text.

### Analytics and logging

- **Counters in Postgres** (business data must not be lost):
  `DailyConversationCount (salon, date)` and `DailyProposalCount (salon,
  date, service)`, unique per key (two tables, not one with a nullable
  `service`: Postgres treats NULLs as distinct, so conversation rows would not
  be unique), `service` `PROTECT` with a composite
  tenant FK. Increments are an `F()` update, else create in a savepoint,
  retry once on a race. The salon passed must equal the bound context
  (`TenantContextMismatchError`). A conversation is counted on its first
  stored turn; a proposal on every emitted card, written before the event is
  yielded (a customer following the booking link closes the stream at that
  yield, and code after it never runs). A counter failure is logged and swallowed. `ai_assistant` stores
  no conversation text and nothing about individual customers.
- **Bookings after a conversation** are counted from
  `Appointment.source = assistant`.
- **Logs, never text:** one line per customer message (salon, token counts,
  latency, outcome, provider HTTP status and error code) and one per tool
  call (`assistant tool: salon_id=.. tool=.. outcome=..` plus counts; an
  unknown tool is logged as `unknown`). Never message text, argument values
  or the session id.

### Demo salon (`bella-demo`)

- **From Stage 19 `bella-demo` is loaded through the salon import**
  (decided 14.12.2026) from a demo workbook kept in the repo (fictional
  data) with free-licence or generated photos, including full look settings
  and photos, FAQ and assistant starters; Stage 22 only changes that file's
  content. Photos (decided 23.12.2026): freely licensed ones for the
  interior and the works, AI-generated images for specialist portraits and
  before/after pairs; a file next to them lists the source and licence of
  each. `reset_bella_demo` is run before the first import, because the time
  zone changes and the import refuses that when a future active appointment
  would change its local time. The seed's existing rows get their import
  keys once before that, so the import takes them over. The import does not
  create reviews, so `seed_bella_demo` shrinks to the demo reviews with the
  customers and completed appointments they need; everything else it does today moves to the import.
- Until then `seed_bella_demo` creates or updates demo categories, services,
  specialists, hours, FAQ, contacts, reviews and the salon name's `uk` text
  (merged in, other languages kept); it never deletes, and every
  run overwrites seeded fields (the tables in `tenants/demo/bella_demo.py`
  are the source of truth). Block D changes the seed only as far as it
  needs to keep working: the address as `{"uk": ...}` and a placeholder
  phone that is a valid E.164 number (`+380372000000`), both implemented
  20.12.2026; the demo workbook in block F replaces
  the rest (decided 19.12.2026). `reset_bella_demo --yes` (kept) deletes the salon's
  bookings, payments, tokens, notifications, reviews, customers and client
  accounts, keeping the catalogue, admin accounts, platform users and
  counters. Both act only on
  `bella-demo`, inside its tenant context, in one transaction. Today they
  refuse to run when `DEBUG` is off; they need an explicit, safe way to run
  on the production server for the demo salon only (decided 13.11.2026).
- **`reset_bella_demo --keep-account <email>`** (decided 23.12.2026):
  optional. Without it, no client account is kept. With it, that account and
  its linked Customer are kept; if it does not exist in `bella-demo` as a
  client with a linked Customer, the command refuses and deletes nothing. An
  empty email is refused too, never read as "keep none". The email matches
  as in login (`normalize_login_email`: trimmed, in lowercase, then exact).
  The account is checked in the same transaction as the deletion. The plan
  output names the kept account, or says that none is kept, lists the client
  accounts that would be deleted, and repeats the option in the command to
  run, because `--yes` alone would delete that account too.
- Demo reviews come from "Демо-клієнтка NN" (`demo-review-NN@example.com`)
  and look real on public pages, so `bella-demo` must only ever be shown as a
  demo salon.
- **Demo mode** (decided 13.11.2026): a salon can be marked as a demo.
  Everything works (services, specialists, choosing a time, the assistant),
  but the last booking step creates nothing: no appointment, no hold, no
  email; instead the customer sees that this is a demo salon and the booking
  was not created. Customer accounts are off too: "Увійти" and "Мої записи"
  are hidden in the menu, the header and the booking step (decided
  15.11.2026), and no account email is sent. The assistant is enabled in the demo with a
  small daily limit (per salon, see "Business model").
- **BellaBeauty is a Batumi salon** (decided 13.11.2026, split into two
  steps 23.12.2026). In block F: a fictional Batumi address, a map point,
  time zone `Asia/Tbilisi`, and the texts that mention Chernivtsi rewritten;
  the currency stays USD. Phone, WhatsApp and Viber use one UK number from
  the range reserved for fiction; Telegram, Instagram and Facebook stay
  empty, since an invented name may be someone's account. In Stage 22:
  prices in GEL, content in Georgian and the other marketing site languages,
  real SalonHub business contacts instead of the fictional number, and a
  visible notice that this is a SalonHub demo, with a way to contact
  SalonHub. A Ukrainian demo is made later, for the Ukrainian wave.

---

## AI assistant: widget

Built functional with neutral styling; its visual design belongs to the
design pass. Mockups: Design canvas, row "Stage 17: віджет асистента".

### Where and how it shows

- **Allowlist of pages** (exact paths): `/`, `/services`, `/specialists`,
  `/specialists/<id>`, `/reviews`, `/booking` (all steps). Not on
  `/booking/pay`, `/appointments/<id>/manage`, auth pages, `/client/**`,
  `/admin`. A new page has no widget until added.
- **Mounted in the root layout** by a server loader (salon info fetched in
  the site language: `getSalonInfoPage` through `internalApiUrl`). The loader renders nothing on a missing slug, a failed fetch or
  `assistant_enabled=false`, so it can never break other pages. The widget
  itself renders only after hydration (it was visible but dead on slow
  connections).
- **Phone:** collapsed to a narrow stripe on the right edge, slightly below
  the middle (tap area at least 44 px); opened as a glass bottom sheet, 86% of
  the height, that closes by swipe down or overlay tap (decided 16.11.2026).
  **Desktop (from Tailwind `lg`, 64rem):** collapsed to a round glass button bottom right
  next to "Звʼязатися" (decided 24.11.2026); opened as a small bottom-right
  window that can expand into a side panel that shifts the page instead of
  covering it. Escape minimises.
- **Header:** "Асистентка <salon name>" (plain "Асистентка" without a name);
  phone has no visible "minimise", only a hidden one for screen readers
  (decided 16.11.2026); desktop has "resize" (window ↔ panel) and
  "minimise", with native `title` tooltips. No close button: the conversation
  ends on tab close or 30 minutes of silence.
- **Mode (collapsed, window, panel) is kept in `sessionStorage`** for the
  life of the tab and restored after a reload without taking focus. Moving
  between allowed pages keeps everything; on an excluded page the widget
  hides but keeps the conversation.

### Conversation

- **Greeting shown by the widget:** "Вітаю! Я AI-асистентка салону <назва>.
  Допоможу обрати послугу, <майстриню|майстра> і вільний час." (decided
  16.11.2026; the specialist word follows the salon's specialist wording);
  when the salon has no name, "Вітаю! Я AI-асистентка. Допоможу обрати
  послугу, <майстриню|майстра> і вільний час." (decided 28.11.2026); so the
  model never greets.
- **Session id** in `sessionStorage` (`salonhub:assistant-session`), stored
  only after `done` (the backend issues an id even when the first message
  fails). The id is not an auth credential, so `sessionStorage` does not
  conflict with the "no tokens in JS-readable storage" rule. Sent as `X-Assistant-Session`; requests use `credentials: "omit"`.
- **History** loads once per page load when an id is stored. While it loads,
  "Надіслати" stays disabled (the input stays enabled), the greeting is
  hidden and a spinner shows after a short delay; the request times out
  after 10 s. On failure: a glass card "Не вдалося завантажити розмову."
  with only "Спробувати ще раз", the greeting and frequent questions hidden
  (decided 17.11.2026); it is retried automatically
  on chat open and tab return, never two requests at once. A late answer can
  never duplicate a new turn, because nothing can be sent before it arrives.
- **Expired conversation** (stored id, empty history): the id is dropped at
  once (so booking `source` stays honest), and "Попередня розмова
  завершилась" is shown once when the chat is next opened (the flag waits in
  `sessionStorage`). On a page that stays loaded, old messages stay and a
  divider marks where the new conversation starts; history is re-checked on
  chat open and tab return, and a different session id at `done` also means
  expiry. A failed re-check changes nothing.
- **Draft** in `sessionStorage` for the life of the tab, written on every
  change, cleared on send, kept on expiry. Blank text is not stored.
- **Pending turn:** the sent text is kept in `sessionStorage`
  (`salonhub:assistant-pending`) until `done`. After a reload it is shown
  with the "cut off" block and "Повторити", unless the last stored turn's
  customer message equals it (then dropped). If history fails to load it is
  kept untouched; if the conversation expired it goes into the input only
  when the input is empty, otherwise it is dropped.
- **Sending is blocked while a reply streams, the input is not.** On desktop
  focus stays in the input; on a phone the input blurs so the keyboard closes.
  Enter sends, Shift+Enter is a new line; 2000-character limit; blank text
  is not sent. The stream keeps reading while minimised; it is aborted on
  unmount.
- **Working indicator:** pulsing dots until the first status or text; a
  status line per step ("Дивлюся послуги…", "Перевіряю вільний час…",
  "Дивлюся інформацію про майстрів…", "Шукаю відповідь…", "Уточнюю деталі
  салону…", "Готую пропозицію…"), cleared by the next text; an unknown step
  keeps the dots. A hidden "Асистентка пише…" for screen readers while the
  dots show.
- **Scrolling:** the list follows new content only while the customer is
  within about 80 px of the end; scrolling up stops following and shows a
  "↓" button (smooth scroll, resumes following). Sending, "Повторити" and a
  starter tap always resume following. Automatic scrolls are instant and run
  before paint.
- **Starter questions** ("Часті питання"): chips under the greeting only
  while the conversation has nothing but the greeting and history is not
  loading or failed; a tap sends at once and keeps the draft. None when the
  salon has none.
- **AI notice:** no line under the input; the privacy link is in the ⓘ
  popover in the chat header, linking to `/privacy` (new tab; 404 until the
  Stage 22 page exists) (decided 16.11.2026).

### Failures

Shown as one glass card without an icon inside the message list with its
action (decided 16.11.2026).
"Повторити" resends the last text with the stored id, without a second
customer bubble, replacing any partial reply.

| Ending | Text | Retry | Link |
|---|---|---|---|
| 503 `assistant_busy` | "Зараз у мене багато співрозмовниць. Спробуйте, будь ласка, за хвилинку 🤗" | yes | no |
| 429 `throttled` | "Ви пишете швидше, ніж я встигаю думати 😅 Зачекайте, будь ласка, хвилинку." | yes | no |
| 429 `assistant_daily_limit` | "Я сьогодні наговорилась досхочу і пішла на заслужений манікюр 💅 Повертайтесь завтра! А записатися можна й без мене:" | no | yes |
| `assistant_identifier_blocked` | "На жаль, зараз я не можу відповісти. Записатися можна через форму на сайті." (nothing blames the customer: an IP can be shared) | no | yes |
| network lost | "Не вдалося отримати відповідь. Перевірте підключення до інтернету." (decided 16.11.2026) | yes | no |
| stopped after text began (`assistant_turn_limit`, `assistant_provider_error`, `internal_error`, or no `done`) | "Відповідь обірвалась. Спробуйте ще раз." | yes | no |
| same endings before any text arrived, or 400 `invalid` | "Ой, щось пішло не так, і я не встигла відповісти. Спробуйте, будь ласка, ще раз." | yes (no for `invalid`) | no |
| 404 `not_found` | "Асистентка зараз недоступна. Записатися можна через форму на сайті." | no | yes |

The link is "Записатись самостійно" → `/services`. `Retry-After` is not
needed (no automatic retry), so it is not exposed by CORS.

### Proposal card and booking

- **Card:** specialist line ("<name> · ★ <rating> (<count> <відгук/відгуки/
  відгуків>) · <minutes> хв", "Немає відгуків", or "Будь-який спеціаліст");
  "Вартість", "Передоплата онлайн" (bold), "На місці". Slots: 2-3 as time
  chips (a date line when they share a day); 1 as one "Записатися на ..."
  button; with 1-3 slots also "Інший день або час" (step 3 from the first
  slot's day); 0 slots only "Обрати час" (step 3). Links use
  `entry=service` and `specialist=<id|any>`; a time goes to step 4. A
  malformed history card is ignored without breaking its message. Cards come
  back after a reload (stored with history); a stale slot is caught by
  booking.
- **After a card tap or "Записатись самостійно":** on a phone the chat stays
  open until the navigation ends, then minimises (collapsed is stored at the
  tap so a reload does not reopen it); minimising or typing cancels the
  pending minimise. Desktop stays as it was.
- **Booking source:** `Appointment.source = assistant` means "booked in the
  same tab after a conversation with the assistant", whether or not through a
  card (a deliberate lower bound: another tab or device counts as `direct`).
  Per-salon subdomains keep this from crossing salons.

---

## Guards without a failing-test proof

Defences that stay in the code although no test fails when they are removed.
Recorded so nobody mistakes them for test gaps or dead code.

- `append_turn` writes in one `MULTI`/`EXEC`; atomicity is checked by review,
  tests run sequentially.
- Stream cap: the slot has two release paths (the generator's `finally` and
  the response closer); a double release is harmless. Lua acquire atomicity
  is not exercised by sequential tests; the 120-second stale cutoff is the
  last safety net.
- Re-checks on a locked row that a sequential test cannot race: the current
  password in password change, the token in password-reset confirm, and the
  inner `atomic()` around the email-change save.
- Email-change confirm: the tenant-scoped Account lookup cannot be isolated
  while the `salon_id` check in the token is in place (both guards stay).
- Composite tenant FKs make some checks equivalent in tests: the
  per-specialist salon check in the engine's "any" loops, and the salon
  filter in `no_free_start_reason` for "any".
- The explicit tenant check at the start of every assistant tool duplicates
  the tenant-scoped manager's own guard for tools that query a scoped model
  first.
- Widget hydration gate: gating only the stripe gives identical output,
  because the server snapshot of the mode is always collapsed.