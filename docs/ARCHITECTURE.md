# Backend Architecture

This document describes *how* the backend is built: apps, entities, mechanisms and
invariants. `docs/DECISIONS.md` is the source of truth for *why* (and for endpoint lists,
error codes and rejected alternatives); this document references it rather than
restating it. The concrete numbers (deposit percentage, cancellation cutoff, booking
window, hold duration) live in `docs/DECISIONS.md` § "Business rules", not here.

---

## 1. Django project structure and app boundaries

One Django project (`config`), domain-bounded apps:

| App | Responsibility |
|---|---|
| `core` | Cross-cutting infrastructure with no domain meaning of its own: the tenant-scoped abstract base model and manager/queryset, the domain exception hierarchy, shared permission base classes, common mixins (e.g. a `TimeStamped` abstract base with `created_at`/`updated_at`), shared pagination/error-envelope config, the JSON body parser (`core/parsers.py`), the id filter parser for query parameters (`core/query_params.py`), the photo pipeline (§ Photos). |
| `tenants` | `Salon` — the tenant root entity — plus salon-level settings (timezone, deposit percentage — single salon-wide value, no per-service override — booking lead-time/advance-window limits, slot granularity), the salon's look and customer-facing contacts, its weekly opening hours (`OpeningHours`, content only), the salon FAQ (`FAQItem`, salon-authored questions and answers read by the assistant), the tenant-resolution middleware, and the salon import package (`tenants/salon_import/`; so far the reader that turns an untrusted `.xlsx` workbook into checked rows, with no knowledge of salon fields, and on top of it the sheets (Salon, opening hours, categories, services, specialists, working hours, gallery, FAQ, assistant starters), which turn those cells into typed values, errors and warnings, with references between rows kept as keys; the photo checks, which find every photo the sheets name in the workbook's folder, run it through the photo pipeline and keep the result in memory, saving nothing; and the template, the empty workbook for a new salon, generated from the same field definitions and written by a management command; none of it touches the database). |
| `accounts` | `User` (platform/admin auth only), `Account` (per-salon login credential every JWT authenticates as), `Customer` (per-salon identity, guest or registered, see `docs/DECISIONS.md` § "Identity"), salon-scoped registration/login/verification. |
| `catalog` | `ServiceCategory`, `Service`. |
| `specialists` | `Specialist`, which services a specialist performs, `WorkingHours` (recurring weekly schedule), `TimeOff` (dated exceptions). |
| `scheduling` | The availability engine: pure, stateless computation of open slots from `specialists` schedule data and `booking` appointments. Owns no models of its own (see § 6). |
| `booking` | `Appointment`, booking creation/cancellation service layer, concurrency guarantees. |
| `payments` | `Payment` (deposit lifecycle), the `PaymentProvider` interface, the mock adapter, webhook ingestion, refunds. |
| `notifications` | `Notification` (send log / idempotency record), the `NotificationChannel` interface, the email adapter (a second channel is deferred; it would use the same interface). |
| `reviews` | `Review`, completed-appointment eligibility gating. |
| `gallery` | `GalleryItem`, the salon's gallery of works, and its public reads. Depends on both `catalog` and `specialists`. |
| `ai_assistant` | Grounding tool functions, propose-only booking handoff, aggregate daily usage counters. Stores no conversation text and nothing about individual customers — conversation state lives in Redis (see § 10). |

Rationale for boundaries: each app maps to one bounded context from the product
requirements, matching the stage order in `docs/DECISIONS.md` (each app's first
version lands in its own stage). `scheduling` is split out from `specialists` even
though it *reads* specialist data, because it has a fundamentally different nature
(pure computation, heavily unit-tested, no persistence) and its own stage (6) — mixing
it into `specialists` would blur "data" from "algorithm."

**Assumption:** `WorkingHours`/`TimeOff` belong to `specialists` (they describe a
specialist's own schedule), not to `scheduling`. This is a reversible internal
boundary, not called out as an open question.

## 2. Domain entities and relationships

Domain entities, all modeled in code (field-level detail lives in the models):

- **Salon** — tenant root. Everything else scopes to it via a `salon` FK. `is_active`
  (default `True`) gates tenant resolution — an inactive or unknown slug resolves the
  same way, `404` (`docs/DECISIONS.md` § "Multi-tenancy"). `name`, `about`
  (salon-profile free text, blank/optional) and `home_headline` (the home page
  headline, blank/optional) are translatable `JSONField`s — `{lang_code: string}`
  dicts, falling back to the salon's main language — per § Content localization.
  The customer-facing contacts are optional fields on the row, each with a DB
  check: `phone`, `whatsapp` and `viber` as E.164 numbers, `telegram`,
  `instagram` and `facebook` as account names, never links (the links are built
  by pure functions in `tenants/contacts.py`); the translatable `address` and
  `how_to_find_us` hint; and `latitude` / `longitude`, both set or both empty.
  `contact_email` is separate: alerts to the salon only.
  The salon's look is stored on the row: `palette`, `button_shape`,
  `heading_font`, `headline_placement`, `empty_block_display` and
  `specialist_wording` (each limited to an allowlist by `choices` and a DB check),
  and the `show_reviews` / `show_gallery` / `show_team` section flags. Two public
  reads serve the salon, both from the row the tenant middleware already loaded.
  Salon-info is the narrow one the frontend reads on every page view: the name,
  currency, assistant settings, languages, and the palette, button shape and
  heading font. Profile carries the page content: the texts, cover and logo, the
  contacts with their links, the address and hint, the map location, the opening
  hours (one extra query) and the other look settings. Their exact contracts are in `docs/DECISIONS.md`
  § "Salon look".
- **User** — Django auth identity, platform-wide (not salon-scoped). It
  authenticates only via the session-based Django `/admin/` (platform operators) — it
  is not the customer or salon-staff login. `email_verified_at` (nullable) has no
  write path anymore: the registration/verification flow (§ 3) runs against
  `Account.email_verified_at` instead.
- **Account** — per-salon login credential (`AbstractBaseUser` + `TenantScopedModel`);
  every JWT authenticates as this, not `User` (§ 3). Fields: `email`, `role`
  (`AccountRole`: `client`/`admin`), `is_active`, `email_verified_at`, `language` (the
  account holder's email language, `""` = the salon's main language), `customer`
  (nullable `OneToOneField`→`Customer`, `SET_NULL`) — the link from a login to its
  per-salon `Customer` row runs this direction, not a FK on `Customer`.
- **Customer** — per-salon identity, guest or registered, per `docs/DECISIONS.md` § "Identity". All customer-facing domain rows (appointments, reviews) hang off this, not
  off `User` or `Account`. A registered customer is linked from an `Account` via
  `Account.customer` (above), not via any FK on this model.
- **ServiceCategory** — salon FK, name, ordering. `name` is a translatable
  `JSONField` (§ Content localization).
- **Service** — salon FK, category FK, name, description (optional), duration, price,
  buffer minutes (time blocked on the calendar after the appointment for cleanup/room
  turnaround, never itself offered as a bookable start — see § 6–7; kept per-service,
  not salon-wide, because turnaround differs by service). `name` and `description` are
  translatable `JSONField`s (§ Content localization).
- **Specialist** — salon FK, name, bio, role, is_active. No login in this build
  (`docs/DECISIONS.md` § "Business rules"). `name`, `bio` and `role` are translatable
  `JSONField`s (§ Content localization).
- **`import_key`** on `ServiceCategory`, `Service`, `Specialist` and `GalleryItem` — internal key for the salon import, empty by default, unique per salon when set; never in the API.
- **`Service` and `Specialist` rows can never be hard-deleted once an `Appointment`
  references them** — the FK would either cascade-delete real booking history or
  require `SET NULL`/`PROTECT` gymnastics that make "delete" mean something
  different depending on whether the row has ever been booked. `Service` and
  `ServiceCategory` and `Specialist` each have an `is_active` soft-deactivation
  field. Its meaning on `Specialist` is employment status only —
  True currently employed, False no longer employed — not a general
  availability/visibility flag: temporary absence (vacation, sick leave,
  parental leave) is modelled as `TimeOff` rows, never as a status on
  `Specialist`. For these three models, soft deactivation means flipping
  `is_active`, never a `DELETE` of a row an `Appointment` might reference.
  Deactivating a `Specialist` is additionally refused outright (409) while
  they still have a future non-cancelled `Appointment`, until the conflict
  resolution flow exists (after the pilot; `docs/DECISIONS.md` § "Specialists").
- **Specialist ↔ Service** — many-to-many via an explicit `SpecialistService`
  through model, not a bare `ManyToManyField` (not every specialist performs
  every service) — the explicit through model is needed so the pairing
  itself can carry the composite cross-tenant FK protection on both sides
  (§ 5).
- **WorkingHours** — specialist FK, day-of-week, start/end time (recurring weekly
  template). An active specialist's hours must lie inside the salon's `OpeningHours`;
  the salon import and Django admin check it with one shared rule, not the database.
- **TimeOff** — specialist FK, date range, reason (exception to `WorkingHours`).
- **Appointment** — salon FK, customer FK, specialist FK, service FK, start/end
  timestamp (UTC) for the service itself, `blocked_until` (UTC — `end` plus the
  service's buffer minutes at the time of booking, stored rather than recomputed via
  a join; see § 7), `service_price_at_booking`, `deposit_percentage_at_booking` and
  `currency_at_booking` (the `Service.price`, `Salon.deposit_percentage` and
  `Salon.currency` values at the moment of booking, snapshotted onto the row for the
  same reason as `blocked_until` — if the salon later changes a price, the deposit
  percentage or its currency, what an already-made booking owes must not silently
  change with it; § 8 reads these snapshots, never the live `Service`/`Salon`
  values), `hold_expires_at` (set at
  creation for `PENDING_PAYMENT` appointments — see § lifecycle), status (see §
  lifecycle), audit fields (`created_at`, `cancelled_at`, `cancelled_by`,
  `cancellation_reason`), `source` (`direct` or `assistant`: supplied by the client
  for analytics only, so it never affects money or access).
- **GuestAccessToken** — salon FK, appointment FK, `token_hash` (SHA-256 of the
  signed token, never the raw value), `expires_at`, `cancelled_via_token_at`
  (nullable — separate from `expires_at` so cancelling doesn't revoke view access;
  see § 3). Lives in `booking`, not `accounts` (`booking` depends on `accounts`,
  never the reverse).
- **Payment** — salon FK, appointment FK (one deposit payment per appointment),
  amount, currency (copied from the appointment at creation), status (see §
  lifecycle), provider reference id (unique), `provider_data`, `refund_due` (a refund
  is owed, recorded when decided), `refund_initiated_at`.
- **ProcessedWebhookEvent** — provider event id (unique), processed timestamp. Not a
  domain entity as such — an idempotency ledger for § 8/9.
- **Notification** — salon FK, recipient customer (null means an alert to the salon's
  contact email), channel, trigger type,
  natural key for dedup (see § 9), status, sent timestamp.
- **Review** — salon FK, appointment FK (**one-to-one** — see § 11), customer FK,
  denormalized specialist FK (grouped-by-specialist read path; snapshot of who
  performed the visit — see § 11), rating, text, created_at.
- **GalleryItem** — salon FK, service FK (`PROTECT`; the category comes from the
  service), optional specialist FK (`SET_NULL`), both also composite FKs (§ 5),
  `show_on_home`, and two photos, `photo` and the optional `before_photo` (§ Photos).
  Ordered newest first. A row may briefly exist without its main photo; no public
  read returns it. Three public reads serve the gallery: the paginated list, filtered by
  category and specialist; the few works for the home page (the flagged ones,
  otherwise the newest); and the filter options, only those that find at least one
  work. Works are written only by the salon import (not built yet) and are read-only
  in Django admin. Their exact contracts are in `docs/DECISIONS.md` § "Salon look".
- **OpeningHours** — salon FK, weekday, opens/closes (salon-local time, whole
  minutes): the salon's weekly opening hours, at most one interval per weekday; a
  missing weekday means closed, and closing is always later than opening. Content
  only, returned by the salon profile read and read by the assistant; the
  availability engine never reads it (§ 6). Lives in `tenants`.
- **FAQItem** — salon FK, question, answer, ordering, is_active. Salon-authored
  questions and answers (one language, not translatable) that the AI assistant reads
  as grounding (§ 10).
- **DailyConversationCount**, **DailyProposalCount** — salon FK, salon-local date,
  count; the proposal counter also carries a service FK. Aggregate daily usage
  counters for the AI assistant (§ 10), owned by `ai_assistant`. No conversation text
  and nothing about individual customers.
- **AI assistant conversation state is not a persisted entity at all** — held in
  Redis with a TTL, not a database table. See § 10.

**Every tenant-owned model gets its own direct `salon` FK**, even where it is
technically derivable through a join (e.g. `Payment` could derive `salon` via
`Appointment`, `Review` via `Appointment`). This is deliberate, not denormalization
for its own sake — see § 5 for why.

## 3. Authentication architecture, including guest identity

Two separate identity tracks, per `docs/DECISIONS.md` § "Identity":

**Accounts (`Account`).** Standard email + password, issued JWTs via DRF SimpleJWT and
carried in httpOnly cookies set by Django (details: `docs/DECISIONS.md` § "Auth and
accounts"). Login, refresh and logout are salon-scoped (`/api/v1/salons/<slug>/auth/...`).
Every token also carries `session_version`, so a password change or reset ends every
session. Every issued token carries an `identity_model: "account"` claim, checked
*before* any pk lookup: `User` and `Account` are separate tables with independent
auto-increment sequences that can legitimately share a pk, so this guards against a
still-valid legacy token resolving against the wrong table. Once the claim passes,
`Account.objects.get(pk=...)` resolves the token tenant-scoped, and `request.user` is
always an `Account` — never a `User`. `User` authenticates only via the session-based
Django `/admin/`; there is no `User` JWT path anywhere in the API.

**Guests (a `Customer` with no linked `Account`).** No login at all. At booking time, the
customer supplies name/email/phone; the `accounts` service layer does a `salon`-scoped
get-or-create on `Customer` by email (per `docs/DECISIONS.md`, email is unique per
salon, so a returning guest's unlinked row is updated; a row linked to an Account keeps
its name and phone). The guest token is a deterministic signed value over the
appointment id (`booking/guest_tokens.py`), so emails can re-derive it; only guest
bookings get one. Email links on the salon's subdomain carry it in the URL **fragment**,
never the path or a query string, so it never reaches a server log: the payment link
`/booking/pay#appointment_id=...&token=...`, and the manage link in the confirmation and
reminder emails `/appointments/<id>/manage#token=...`, whose page removes the token from
the address bar once read. Confirmation and reminder emails for an appointment with no
guest token (an account booking) link to `/client` instead; the token row, not whether
the Customer has an Account, decides. The API receives the token in the
`X-Guest-Token` header. A `GuestAccessToken` row stores the SHA-256
hash of the signed token (`token_hash`), an `expires_at` (30 days after
`Appointment.end_datetime`), and a nullable `cancelled_via_token_at`. The API
re-hashes the presented token, looks it up by `token_hash`, and checks
`expires_at`. Viewing only requires a valid, unexpired token;
cancelling additionally sets `cancelled_via_token_at`, which is checked independently
of expiry — a cancelled appointment stays viewable through the same link.

**Guest → registered linking.** Registration creates an `Account` (`role = client`,
the default) directly — never a `User`. Linking happens at verification, not
registration: `VerifyEmailView` stamps `Account.email_verified_at` and, only if the
account has no `Customer` yet, looks for a `Customer` row in *that same salon*
matching the verified email and adopts it (`Account.customer` set) — same-salon and
email-matched, never a cross-salon sweep. Verification does not gate login.

**Salon staff.** A per-salon `Account` (§ 4) carrying `role = admin`; back-office
authorization is that role, not a separate auth mechanism.

## 4. Authorization: roles, permission classes, reach

Roles:

- **Anonymous / Guest** — no `User`. Reach limited to public catalog browsing, guest
  booking creation, and the signed-token view/cancel flow for their own appointment.
- **Customer** (an `Account` with `role = client` whose `Account.customer` points at
  a `Customer` row in the target salon) — everything Guest can do, plus: view booking
  history, leave reviews.
- **Salon admin** (a per-salon `Account` with `role = admin`) — back-office reach for
  that one salon only: catalog, specialists, schedules, appointments, clients,
  reviews, notifications. **One staff role for v1**; `Account.role` is kept open-ended
  so a second, more restricted role can be added later without a shape migration.
- **Platform superuser** (Django `is_superuser`, not tenant-scoped) — Django admin
  only, for operational access across all salons. Not part of the product UX.

Permission classes:

- `IsSalonStaff(*roles)` — checks `request.user` is an `Account` carrying a staff role
  for the resolved tenant (§ 5); empty `*roles` means the staff-role set (`{admin}` for
  v1), or pass explicit roles to narrow it. The `isinstance` check against `Account` is
  also the token-type guard for the `User`/`Account` id collision.
- `HasValidGuestToken` — validates the signed token from § 3 in `has_permission` (not
  `has_object_permission`, so the check runs regardless of view shape — see
  `CLAUDE.md`'s "DRF object-level permissions" rule); the target object is then
  resolved *from* the validated token, never validated against a separately-sourced
  (e.g. URL-supplied) id.

These are a second line of defense on writes; the tenant-scoped manager (§ 5) is the
first line, so a missing permission check fails toward "wrong data invisible," not
"wrong data mutable."

Account-owned endpoints (my appointments, cancel, pay) resolve ownership through the
caller's linked `Customer` and answer 404 for anyone else's object. (`IsAuthenticatedCustomer`
and `IsOwnCustomer` exist in `core/permissions.py` but no view uses them yet.)

## 5. Multi-tenancy: making the unscoped query the hard path

Building on `docs/DECISIONS.md` § "Multi-tenancy" (shared schema, row-level isolation,
path-prefix resolution):

- `core.TenantScopedModel` — abstract base with `salon = ForeignKey(Salon, ...)`,
  used by every tenant-owned model.
- `core.TenantScopedManager` / `QuerySet` — the model's **default** manager
  (`objects`). It reads the current tenant from a context variable set by the
  resolution middleware for the duration of the request and auto-filters every query
  against it. The resolution middleware is last in `MIDDLEWARE`, so the tenant
  context is bound only around the view, not around any other middleware's
  request/response processing. If no tenant context is bound, `objects` **raises** rather than
  returning an unfiltered queryset — there is no silent "all tenants" default.
  Deliberately bypassing scoping (Django admin, platform-level tooling, Celery tasks
  that operate across salons) requires calling `Model.unscoped_objects` — a
  differently-named, greppable manager — never a flag or kwarg on `objects` itself.
  A one-word manager name that shows up in a repo-wide search is the point: nobody
  reaches for it by accident. `core.admin.SalonScopedAdmin` is the concrete Django
  admin implementation of this: it overrides `get_queryset` (list views) and
  `formfield_for_foreignkey` (add/change form FK dropdowns onto another tenant-scoped
  model) to route through `unscoped_objects`, since admin requests never bind tenant
  context the way `/api/v1/salons/<slug>/...` requests do.
- **Celery tasks have no request, so no middleware.** Any task that touches
  tenant-scoped models must explicitly bind the tenant context at the top of the
  task (e.g. a `@tenant_context(salon_id)` decorator wrapping the context-var
  set/reset), or must operate salon-by-salon in an explicit loop over
  `Salon.objects.all()` for cross-tenant sweeps (e.g. the appointment-expiry sweep in
  § 12). This is a rule to enforce in code review, not something the framework can
  fully guarantee — flagged explicitly so it isn't improvised per-task.
- **Business uniqueness constraints are scoped per salon at the DB level**, not just
  in application code — e.g. `Customer` email unique-together with `salon` (already
  decided). This generalizes: any future "unique" requirement gets `salon` added to
  the constraint, never a bare global-unique field on a tenant-owned model.
- **Cross-tenant FK assignment** (e.g. an `Appointment` pointing at a `Specialist`
  from a different salon than the `Appointment.salon` itself) is the sharpest edge
  case here. Three layers: the service layer validates every FK target's `salon`
  matches before saving; model validation (`TenantScopedModel.clean()`, run by
  `full_clean()`, so by Django admin and the salon import) reports a key to another
  salon's row as an error on that field; at the DB level, the implemented pattern is a composite
  unique index `(id, salon)` on parent tables plus a composite FK `(child.parent_id,
  child.salon) → (parent.id, parent.salon)` on children (`core/db.py`'s
  `composite_tenant_fk`) — this makes
  cross-tenant linkage a constraint violation, not just an application bug waiting to
  happen.

## 6. Availability computation

**Inputs:** the target specialist's `WorkingHours` (recurring) and `TimeOff`
(exceptions); existing non-cancelled `Appointment`s for that specialist in the
requested date range, read as `(start, blocked_until)` busy intervals — i.e.
duration **plus buffer**, not just duration (see below); the requested `Service`'s
duration and `buffer_minutes`; the salon's slot granularity, minimum booking lead
time, and maximum advance-booking window (all salon-level settings — defaults
recorded in `docs/DECISIONS.md` § "Business rules"); the salon's timezone (for
local-time display); the current time. The salon's `OpeningHours` are not an input:
they are content only.

**Algorithm shape** (pure, no side effects): for a given specialist + service + date
range —

1. Build the specialist's open windows for the range from `WorkingHours` —
   overlapping rows for the same specialist/day are merged into disjoint windows
   first — minus every overlapping interval from a generalised blocking-interval
   list, subtracted in full whether it clips an edge, splits the window, or
   covers it entirely (currently just `TimeOff`; a future closure source is one
   additional entry in that list, not a rewrite of this step).
2. Subtract busy intervals from existing appointments in that range, using each
   appointment's `(start, blocked_until)` — the buffer is calendar-blocking time, so
   it occupies the busy interval exactly like the service itself does.
3. Walk the remaining windows in slot-granularity steps, keeping any candidate start
   time that has the full **service duration plus that service's `buffer_minutes`**
   free before the next busy interval or window end. The buffer following a
   candidate slot is never itself offered as a start time for another appointment —
   a following appointment may start exactly when the buffer ends.
4. Drop candidates violating minimum lead time or the max-advance-booking window.
5. Convert to salon-local time (`zoneinfo`) for the response.

The window computation of steps 1 and 2 is one pure function. A second rule uses it
too: whether a given period lies inside a specialist's working hours minus `TimeOff`,
for hours that are saved or only planned. It ignores appointments, the slot grid and
the booking window.

Concretely: a 90-minute service with a 15-minute buffer blocks 105 minutes of the
specialist's calendar. The client is only ever offered the 90-minute window itself
as a bookable start — never a start time that would fall inside someone else's
buffer.

**Multi-specialist composition:** the algorithm above always takes a specific
specialist. A separate, thin composition function in the same `scheduling` app
handles the case where no specialist is specified — it enumerates the service's
`SpecialistService`-qualified, active specialists and unions each one's
per-specialist availability.

There are two booking entry paths into this engine, differing only in the
wrapper above it: an **"any specialist"** path, which reads through the
composition function above (a time is available if at least one qualifying
specialist is free then), and a **"specific specialist"** path, which calls
the per-specialist algorithm directly with no composition. In the
"any specialist" path, which specialists are actually free at each time is
computed as part of the union but served separately, from a second lookup
once a client has chosen a time, not inline with the first response.

**Exposed via one `GET` endpoint** taking the service, a date range, and an
optional specialist: present, it serves the specific-specialist path above
directly; absent, it serves the any-specialist composition's result. Both
return the same shape — a list of candidate start times converted to the
salon's local time — never a list of specialists; which specialists are
actually free at a chosen time is the second, separate lookup already
described above. Endpoint path, status codes and permissions: `docs/DECISIONS.md`
§ "Scheduling".

**Where it lives:** `scheduling`, as a stateless service function, not a persisted
"slots" table. This is a deliberate correctness-over-performance call: a materialized
slot table needs invalidation on every write to `WorkingHours`, `TimeOff`, and
`Appointment`, and a missed invalidation path is a silent stale-availability bug. If
computing on demand ever becomes a real bottleneck, the fix is a cache invalidated by
those writes, not a change in what the source of truth is.

**Edge cases:**

- Two concurrent requests computing the "same" slot as available — this function
  is read-only and can't fully guard against that; the actual guard is at booking
  time (§ 7), not here.
- A specialist's `WorkingHours` changes after appointments already exist outside the
  new hours — existing appointments are not retroactively invalidated.
- `TimeOff`/`WorkingHours` changes that conflict with a slot that's already booked —
  this function only stops offering that slot going forward; it does not resolve
  the existing conflict. Detection and resolution (rebook with another specialist,
  rebook the same specialist later, or a fully-refunded salon-initiated
  cancellation) is a recorded requirement (`docs/DECISIONS.md` § "Business rules"),
  with the resolution UI landing in the admin calendar (after the pilot).
- A service duration longer than any single open window never produces a slot —
  correct behavior, not a bug.
- Specialists working across midnight — assumed not to happen (salons close
  nightly); flagged as an assumption, not built for.
- DST transitions — `WorkingHours.start_time`/`end_time` are salon-local
  wall-clock time with no date attached, so building step 1's UTC windows
  requires a DST-aware `zoneinfo` localization against the specific calendar
  date being computed, not a fixed offset — the same DST-aware conversion
  also applies when converting final candidate slots back to local time for
  the response (step 5). Handling this only at display time and building
  step 1's windows in naive UTC would be wrong on a transition day.

## 7. Booking: transaction boundaries and double-booking prevention

Booking creation is wrapped in a single `transaction.atomic()` block: lock the
specialist's row, re-read the service and the salon, check the slot, create the
`Appointment` in `PENDING_PAYMENT` (see § lifecycle), all inside one transaction.

**The specialist's row is the lock.** Bookings of one specialist run one after the
other, and one that waited checks the rules as they are after the wait: working
hours, time off, the service, the salon settings. Only code that takes this lock is
kept apart from bookings: today that is booking itself and deactivating a specialist
through the API; Django admin edits do not take it. "Any specialist" tries the free
specialists one at a time and never holds two locks. The mechanism relies on
PostgreSQL's `READ COMMITTED` isolation level.

**Double-booking prevention has two layers:**

1. **Application-level re-check** — under the lock, a narrow check for an
   overlapping appointment of just that specialist and time window. Cheap, and
   gives a fast, friendly error for the common case.
2. **Database-level guarantee** — a Postgres exclusion constraint (`EXCLUDE USING
   gist`, requiring the `btree_gist` extension) on
   `(specialist_id, tstzrange(start, blocked_until))` filtered to active
   statuses. **The constraint operates on the buffered interval, not the bare
   service interval** — `blocked_until` already includes the service's buffer
   minutes (§ 2), stored on the `Appointment` row itself at creation time rather
   than recomputed via a join to `Service`, so the constraint only ever reads a
   column on the row it's checking. This is the final guard: it holds for any
   code path that writes an appointment, whether or not it took the lock.

Why not rely solely on the lock: it protects only the paths that take it. The
constraint is declarative and holds even if some future code path forgets — defense
that doesn't depend on every caller remembering it.

On constraint violation, the transaction rolls back and the API returns a
`SLOT_NO_LONGER_AVAILABLE` domain error (§ 14) — the client's "you lost the race" case.

**Cancellation** transitions `Appointment` to `CANCELLED`, recording who cancelled
(`cancelled_by`: customer, guest via token, staff, or system) and why. Refund
eligibility branches on `cancelled_by` first, then, only for a customer-initiated
cancellation, on a cutoff against `now()` vs. appointment start — a salon-initiated
cancellation is always fully refunded regardless of timing. The concrete cutoff and
the full policy are recorded in `docs/DECISIONS.md` § "Business rules", not restated
here.

## 8. Payments: state machine, deposit calculation, webhook idempotency

**Deposit calculation:**
`deposit_amount = round(appointment.service_price_at_booking ×
appointment.deposit_percentage_at_booking)` — read from the snapshot stored on the
`Appointment` at booking time (§ 2), never from the live `Service.price` or
`Salon.deposit_percentage`, so a later price or deposit-percentage change never
rewrites what an existing booking owes. The percentage itself is a single
salon-wide setting, no per-service override in v1. One money helper serves payment
initiation, the dashboard and the assistant, so the amounts can never differ.

**Currency:** every amount of an existing appointment is shown and charged in
`appointment.currency_at_booking`, never in the live `Salon.currency`. The `Payment`
copies it at creation, a retried payment is charged in it, and a refund uses the
`Payment`'s own currency. Catalogue prices, and the assistant's price answers and
booking cards, use the live `Salon.currency`.

**Payment/deposit lifecycle** (separate from the appointment lifecycle — see the
combined state-machine section below).

**Webhook idempotency:** the payment provider (mock everywhere today; a WayForPay
adapter exists but is not wired) may
redeliver the same event. Every inbound webhook event id is recorded in
`ProcessedWebhookEvent` (unique constraint on `provider_event_id`) before any state
change is applied; a replayed event id is a no-op. Additionally, the state-transition
handlers themselves are idempotent (e.g. `PENDING → SUCCEEDED` applied twice is a
no-op, not an error) — belt and suspenders, since at-least-once delivery is the
standard guarantee providers like Stripe actually offer, not a hypothetical.

**Refunds:** the decision that a refund is owed is stored on the `Payment`
(`refund_due`) in the same transaction that makes it; `REFUND_PENDING` is written
before the provider is called; a periodic sweep retries owed refunds that never
reached the provider, and another flags refunds stuck in `REFUND_PENDING`. Any path
that locks both rows locks the `Appointment` first, then the `Payment`.

The remaining balance is paid in person at the salon and is not tracked by the
platform.

## 9. Notifications: channel abstraction, duplicate-send prevention

Building on `docs/DECISIONS.md` § "Notifications" (channel abstraction from day one,
email adapter first): a `NotificationChannel` interface with a `send(notification)`
method, one adapter per channel.

**Trigger points:** booking created, confirmed (payment received), cancelled and
expired; appointment reminder (scheduled, § 12); payment failed, while the
booking still waits for payment; late payment refunded, when a payment
succeeds for a booking that has already expired or been cancelled and is
refunded in full. A payment-succeeded trigger type exists for
old rows but is no longer sent: the confirmation says the deposit is paid. A
review-request message exists but is not dispatched yet. **Account emails**
(verification, password reset, email change, password changed) do not go through this
abstraction: they are standalone Celery tasks in `accounts/tasks.py` (plain
`send_mail`) without the dedup machinery below; routing them through `Notification` is
planned (after the pilot).

**Duplicate-send prevention** uses the same idempotency shape as § 8: a `Notification`
row is created in `PENDING` status *before* any send is attempted. `Notification.
appointment` is **nullable** — a trigger that is not about an appointment has none
to hang off — so the dedup natural key
can't be `(trigger type, appointment id, channel)` as originally stated: a nullable
column doesn't enforce uniqueness in Postgres (multiple `NULL`s never collide).
Instead the unique constraint is on `(trigger type, channel, dedup_key)`, where
`dedup_key` is a plain string the caller populates — `f"appointment:{id}"` for the
appointment-scoped triggers this app currently handles — so every trigger type has
an explicit, always-populated
collision key regardless of what it's actually about. The sending task only
transitions `PENDING → SENT` under that row's lock, so a retried Celery task or a
duplicate trigger (e.g. a webhook firing twice) cannot produce two emails for the same
event. Reusing the same pattern in two independent apps (`payments`, `notifications`)
is intentional consistency, not coincidence.

**Message language:** `_build_message` renders each notification — texts, dates and
names — in one language: the recipient's stored language (`Account.language` for an
account holder, `Customer.preferred_language` for a guest) if the salon has enabled it,
otherwise the salon's main language; names fall back to the main language.
The templates in `_MESSAGES` and the dynamic builders are per-language-keyed. Dates in
those emails come from `core/formatting.py`, which carries hardcoded English **and**
Ukrainian weekday/month tables (never the OS locale) and selects one by language; the
component order is identical across languages. See § Content localization.

## 10. AI assistant: grounding, session memory, booking handoff

**Grounding:** the assistant is grounded in the salon's real catalog via read-only
tool functions the LLM can call (`list_services`, `check_availability`,
`get_specialist_info`, ...) rather than the full catalog being stuffed into the
prompt. This keeps context small and always current — catalog edits take effect
immediately, with no re-embedding or prompt-template step.

**Session memory is Redis, not a database table — no `AIConversationSession` or
`AIMessage` models exist.** The client is issued an opaque session id (kept in
`sessionStorage` and sent in a request header); conversation turns for that id are
stored as a Redis value with a sliding TTL, refreshed on each new message: the
conversation ends when the tab closes or 30 minutes after the last message. When
the TTL lapses, Redis drops the key itself — no cleanup task, no retained history,
nothing left to query later. This applies uniformly to every customer, including
logged-in ones; there is no "logged-in customers keep their history" exception.
Salon chat routinely surfaces
health-adjacent personal information (skin conditions, allergies, treatment
contraindications), and the deliberate choice is to not retain that for anyone by
default, not to make retention opt-in per user type. Redis is already in the stack for Celery, so this adds no new
infrastructure.

**Booking handoff is propose-only.** The assistant can call the same read-only
grounding tools to identify a candidate service, optionally a specialist and a slot,
and present it to the user,
but it has no tool that calls the appointment-creation service function directly —
turning a proposal into a real appointment always goes through the normal booking
flow and its service layer (§ 7). This is a firm decision: a hallucinated or
malformed parameter must never be able to produce a real, paid appointment.

**Provider abstraction.** The model is reached through an `AssistantProvider`
interface, following the payments pattern (§ 8): a mock adapter for tests and local
development, and an OpenAI adapter behind the same interface, chosen by a setting
(`ASSISTANT_PROVIDER`). A provider is a pipe for one model turn: it streams text and tool-call
events, never executes tools, never logs content, and knows nothing about salons or
tenant context. Vendor formats and vendor errors are translated inside the adapter, so
nothing else in the assistant depends on the vendor's SDK. Tests never need the
network.

**Orchestration.** One customer message runs a bounded loop: the model is called,
the tools it asks for run against tenant-scoped data under the bound tenant context
(§ 5), and their results go back to the model until it answers in text. The loop is
capped by a number of model calls and an overall deadline (values in
`docs/DECISIONS.md` § "AI assistant: backend"). Text is streamed to the client as typed events as it
arrives. The customer sees only the name of a known tool, in a status event right
before it runs; tool arguments, tool results and provider events are never shown to
the customer, and tool calls and raw tool results are never stored in the session.
The only exception is the proposal card, stored with its assistant message for
display and never replayed to the model. The
proposal tool is intercepted by the orchestrator: it
validates the ids and slots and computes the card data, with money from the same
functions as booking, and books nothing. Usage limits are checked before a reply
starts streaming: per session, per salon and client IP, a daily quota per salon, and
a cap on concurrent streams shared across processes.

**Usage counters and logging: counts only, never conversation text.** Conversations
started and proposals per service are stored as aggregate daily rows per salon in
PostgreSQL (§ 2); bookings made from a proposal are counted from
`Appointment.source`, not from a counter. The log has one line per customer message
(salon, token counts, latency, outcome) and one line per tool call (salon, tool name,
outcome, result counts). Neither ever contains message text, tool argument values or
the session id.

## 11. Reviews: eligibility gating

A `Review` may be created for any `Customer` — guest or Account-linked — that has
an `Appointment` in `COMPLETED` status. `Review.appointment` is a **one-to-one** FK,
not a general "has this customer ever visited" flag — this ties a review to a specific
service experience and caps it at one review per completed visit, rather than one
review per customer-salon relationship ever. The one-to-one appointment anchor is also
the anti-spam barrier, which is why no moderation layer exists.

`COMPLETED` is reached automatically (§ 12), specifically so review eligibility
never depends on a staff member remembering to mark a visit done; staff retain a
manual override for correcting mistakes. Reviews are **immutable after posting**, the
salon cannot post a public reply in v1, and deletion is exposed to no one (`PROTECT`).
Reviews are displayed grouped by specialist; `Review` carries a denormalized
`specialist` FK (a snapshot of who performed the visit) so that read path does not
join through the appointment.

## 12. Background tasks: scheduled vs. event-driven

**Event-driven** (a notification dispatched by a service-layer call, not polling):
booking created, confirmed, cancelled and expired emails, and payment emails from the
webhook. (A review-request email on completion is planned but not built.)

**Scheduled** (Celery beat): appointment reminders (a single day-before reminder, hourly sweep),
expiring `PENDING_PAYMENT` appointments once `hold_expires_at` passes (hold
duration recorded in `docs/DECISIONS.md` § "Business rules"), transitioning
`CONFIRMED` appointments to `COMPLETED` once `end_datetime` passes (with a staff
override available in the admin, per § 11), flagging stuck refunds and retrying owed
refunds (every 30 minutes each).

The split follows directly from whether there's an event to hook into: anything that
must react immediately to a state change is event-driven; anything driven purely by
the passage of time, with nothing that "happens," has to be polled on a schedule
because there is no trigger to attach to.

## 13. API surface: versioning, URL shape, pagination, filtering, error format

- **Versioning:** URL path versioning, `/api/v1/...`. Chosen over header-based
  negotiation for explicitness and cacheability — the version is visible in every
  request without inspecting headers.
- **URL shape:** essentially everything lives under `/api/v1/salons/<slug>/...`,
  consistent with the path-prefix tenant resolution in `docs/DECISIONS.md` — this
  includes auth (`/auth/...`) and the assistant (`/assistant/...`) alongside the domain
  resources. The only paths outside a salon prefix are `/admin/`
  (Django's session-based admin) and `/api/v1/webhooks/...` (payment provider
  callbacks, inherently cross-tenant). There is no flat `/api/v1/auth/...` prefix.
- **Pagination:** `PageNumberPagination`, a fixed default page size, overridable up to
  a capped maximum (so `?page_size=100000` can't be used to force an unbounded
  response). Chosen over offset/limit for predictability in admin list UIs (page N of
  appointments/clients).
- **Filtering:** `django-filter` for structured list-endpoint filters (status, date
  range, specialist, service). **Not yet in `backend/requirements/*.txt`** — flagged
  here so it's added deliberately when the stage that needs it starts, not silently.
  Id filters on the public lists go through one parser, `core/query_params.py`: a value
  that is not a number is ignored, and a number no id column can hold matches nothing.
- **JSON bodies:** one parser for every endpoint, `core/parsers.py`'s `SafeJSONParser`,
  refuses infinite numbers, `NaN` and too deep nesting with a 400 before any serializer
  runs. The payment webhook reads its raw signed body instead.
- **Error format:** a consistent JSON envelope —
  `{"error": {"code": "...", "message": "...", "details": {...}}}` — with a
  machine-readable `code` per domain error type (e.g. `SLOT_NO_LONGER_AVAILABLE`), so
  the frontend branches on semantics, not on parsing the human-readable message.

## 14. Error handling strategy and exception hierarchy

A small hierarchy of domain exceptions lives in `core.exceptions`
(`DomainError` base; e.g. `TenantMismatchError`, `SlotUnavailableError`,
`InvalidStateTransitionError`, `PaymentProviderError`), raised by the service layer.
The service layer raises these — never DRF's `ValidationError` directly — so that
layer stays framework-agnostic and is callable identically from API views, Celery
tasks, and the AI assistant's tool functions (this is what makes the "service layer,
not views" rule in `docs/DECISIONS.md`/`CLAUDE.md` actually hold in practice, not just
on paper).

A DRF `EXCEPTION_HANDLER` is the single place that translates `DomainError`
subclasses into the § 13 JSON envelope and the right HTTP status — that translation
happens once, at the API boundary, not scattered per-view. Unhandled/unexpected
exceptions become a generic 500 body in production (no stack trace leaked to the
client); the full traceback is still logged server-side.

---

## Content localization

Salon-authored, client-facing text is translatable. Supported languages are `ka`, `en`,
`ru` and `uk`; each salon stores its enabled languages (at least one) and a main language
among them. A read in a language the salon has not enabled is answered in the main
language, and an empty field falls back to the main language, then `""`. Django admin
shows names in the operator's languages (`uk`, `ru`, `en`), then the main one. Each translatable
field is a `JSONField` storing a
`{lang_code: string}` dict rather than per-language columns or a translation table, so
adding a language needs no new columns (only a migration for its per-language
constraints). Translatable fields: `ServiceCategory.name`,
`Service.name`, `Service.description` (600 characters per language, DB check; read as
`null` when there is none in the resolved language), `Salon.name`, `Salon.about` (2000 characters per language, DB check),
`Salon.home_headline` (60 characters per language, DB check), `Salon.address` (255) and
`Salon.how_to_find_us` (200, both per language, DB checks), `Salon.assistant_starters`,
`Specialist.name`, `Specialist.bio`, `Specialist.role` (60 characters per language, DB
check), and the notification message templates (§ 9).
Not translatable — customer-authored or internal-only: `Review.text`, `TimeOff.reason`,
`Appointment.cancellation_reason`.

Completeness invariant: a translatable field with text in any language has text in the
salon's main language and in every enabled language, and is a dict of supported language
codes to strings. It is validated on every write path (Django admin, the staff write API,
later the salon import and owner dashboard) by one shared check, which also runs over the
whole salon whenever the salon's languages are validated.

`(salon, name)` uniqueness on `ServiceCategory` / `Service` is checked per populated
language key, not against one canonical language — a value shared under the same key
within a salon is a conflict. The email language a customer receives is their stored
language if the salon has enabled it, otherwise the salon's main language: for an account
holder `Account.language` (set at registration, changed only by their own choice), for a
guest `Customer.preferred_language` (set at booking); names in emails and in the assistant fall back to the main
language like every field. Date, time and price rendering for emails and the
assistant lives in `core/formatting.py`, with English and Ukrainian weekday/month tables
(never OS-locale dependent). The price format is one rule implemented twice, in
`core/formatting.py` and the frontend's `formatPrice`, held together by one shared set
of test cases (`shared/formatting/price_cases.json`) that both test suites read.

Out of scope: frontend UI-string translation (a separate frontend i18n concern) and
any staff/admin interface language. Full contract: `docs/DECISIONS.md`
§ "Localization (content)".

---

## Photos

Photos (the salon cover and logo, the specialist photo, a gallery work's main and
"before" photos) are files in file storage, held by a `PhotoField` on the owning row with
the SHA-256 of the source file beside it and, except for the logo, a focus point.
Every write goes through one pipeline in `core/photos.py`: `process_photo` validates
the upload and re-encodes it (no storage, no database; the original and its metadata are
never kept; a failure of the pipeline itself is told apart from a damaged file), `set_photo` stores the result
and `clear_photo` removes a photo, each in one transaction with the owner row locked. The
field itself refuses any other write. A stored name is always
`salons/<salon id>/<kind>/<32 hex>.<ext>`, and DB checks hold every row to it: only that
exact name in the row's own salon folder, and a source hash exactly when there is a
photo. A replaced, cleared or deleted row's file is deleted only after the transaction
commits. The API returns an absolute URL from the storage (`MEDIA_URL`), never one built
from the request host. Full contract: `docs/DECISIONS.md` § "Salon onboarding".

---

## State machines

Modeled separately, as required — an appointment can be `CONFIRMED` while its payment
is independently mid-refund, and conflating the two into one status field would make
either dimension unrepresentable in some states.

### Appointment lifecycle

```
PENDING_PAYMENT --(payment succeeded)--------> CONFIRMED
PENDING_PAYMENT --(cancelled before paying)--> CANCELLED
PENDING_PAYMENT --(hold_expires_at passed)---> EXPIRED
CONFIRMED       --(cancelled before start)---> CANCELLED
CONFIRMED       --(end_datetime passed)------> COMPLETED
CONFIRMED       --(staff marks no-show)------> NO_SHOW
```

`CANCELLED`, `EXPIRED`, `COMPLETED`, `NO_SHOW` are terminal — no transitions out.
`NO_SHOW` has no automatic effects in v1 — the deposit is already forfeited by
appointment start regardless (per the cancellation policy), and there is no further
customer penalty. It exists for admin record-keeping and statistics only
(`docs/DECISIONS.md` § "Business rules").

A slot is reserved (visible to the double-booking exclusion constraint, § 7) as soon
as `PENDING_PAYMENT` is created, not only once payment succeeds — otherwise two
customers could be mid-checkout for the same slot simultaneously with no guard at all.
`hold_expires_at` is set at creation (`created_at` plus the hold duration recorded in
`docs/DECISIONS.md` § "Business rules"); the `EXPIRED` transition (§ 12) is what
releases a held slot once that passes without a completed payment.

### Payment / deposit lifecycle

```
PENDING        --(webhook: payment succeeded)-----> SUCCEEDED
PENDING        --(webhook: payment failed)--------> FAILED
FAILED         --(customer pays again)------------> PENDING
PENDING        --(appointment cancelled first)----> CANCELLED
SUCCEEDED      --(refund initiated)---------------> REFUND_PENDING
REFUND_PENDING --(provider confirms refund)-------> REFUNDED
```

`CANCELLED` and `REFUNDED` are terminal. `PROCESSING` and `EXPIRED` exist in the
status enum but nothing sets them today.

The two machines are coupled only at specific, explicit points: the webhook handler
that receives "payment succeeded" transitions **both** `Payment → SUCCEEDED` and
`Appointment → CONFIRMED` inside one transaction (§ 8/9's idempotency guard applies to
this handler); a cancellation initiated from the `Appointment` side while a `Payment`
is `SUCCEEDED` triggers a refund (`Payment → REFUND_PENDING`) rather than mutating
`Appointment` and `Payment` independently.

---

## Business rules

The concrete numbers this document's mechanisms depend on — deposit percentage,
cancellation cutoff, booking window limits, payment hold duration, and the rest —
are recorded once, in `docs/DECISIONS.md` § "Business rules", not restated here, to
avoid a second source of truth.