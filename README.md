# SalonHub

SalonHub is a multi-tenant booking platform for beauty salons. Each salon gets its own site where clients browse services, book a specialist, pay a deposit and manage their bookings. An AI assistant on the site answers questions from the salon's own data and can propose a booking.

This repository is a showcase: a description of the project and a few real pieces of its code with their tests.

## Status

- In active development, not deployed.
- Payments use a mock provider. No real money moves.
- The interface is in Ukrainian for now.
- The current site has a basic look. The new design is being built now and is not in the site yet.

## What works today

- Pages with services, specialists and reviews.
- Booking as a guest or with an account. Availability takes into account working hours, time off, existing bookings and a buffer after each service.
- A deposit step with the mock provider. An unpaid booking is released after 15 minutes.
- Cancellation, with a refund of the deposit if the client cancels at least 24 hours before the visit.
- A client account: registration, email verification, password reset, own bookings, profile changes. Guests manage a booking through a link in the email.
- Booking emails and appointment reminders, sent in the background.
- The AI assistant. It never books by itself: it shows a proposal, and the client confirms it. It runs on a mock model by default, with an OpenAI adapter as an option.
- Backend only so far: the gallery of works, creating reviews, a staff API for services and specialists, and salon content in four languages (Ukrainian, English, Georgian, Russian).

## Planned

- The redesigned salon site, with a home page, a gallery page, a review form and a language switcher.
- A dashboard for salon owners.
- Booking without a deposit.
- Production deployment and CI.
- A real payment provider, after a pilot with the first salons.

## Design

These are design mockups; the current site has the working features with a basic look, and the new design is being built now.

![Mockup of the home page on desktop](design/home.png)
*Mockup: home page, desktop*

![Mockup of choosing a date and time on desktop](design/booking-time.png)
*Mockup: choosing a date and time, desktop*

![Mockup of the assistant proposing a booking on desktop](design/assistant.png)
*Mockup: the assistant proposing a booking, desktop*

<img src="design/home-mobile.png" alt="Mockup of the home page on a phone" width="300">

*Mockup: home page, phone*

Photo in the mockups: Unsplash.

## Architecture

The backend is a modular monolith: one Django project with twelve apps, each for one area.

```mermaid
flowchart LR
    Browser --> Next["Next.js site"]
    Browser --> API["Django REST API"]
    Next --> API
    API --> Tenant["Tenant middleware"]
    Tenant --> Services["Service layer"]
    Services --> DB[("PostgreSQL")]
    Services --> Redis[("Redis")]
    Redis --> Worker["Celery worker"]
    Worker --> DB
    Worker --> Email["Email"]
    Services --> Pay["Payment provider (mock)"]
    Services --> LLM["AI provider (mock or OpenAI)"]
```

How a request is tied to one salon:

1. Each salon has its own subdomain. The site takes the salon's slug from it and puts it into every API address: `/api/v1/salons/<slug>/...`.
2. A middleware finds the active salon with this slug and binds its id for the duration of the request. An unknown slug is a 404.
3. The default manager of every model that belongs to a salon filters by the bound salon. If no salon is bound, it raises an error instead of returning everything.
4. Background tasks have no request, so they bind the salon themselves.
5. PostgreSQL is the last guard: composite foreign keys refuse a row that points to a row of another salon.

## Code excerpts

| Topic | What it shows |
|---|---|
| [Tenant isolation](excerpts/01-tenant-isolation/) | A forgotten salon filter becomes an error, not a data leak |
| [Double booking](excerpts/02-double-booking/) | Two clients cannot get the same time, even at the same moment |
| [Refund on cancellation](excerpts/03-refund-on-cancellation/) | The refund decision is saved together with the cancellation |
| [Assistant tools](excerpts/04-assistant-tools/) | The AI model has no way to ask for another salon's data |
| [Idempotent webhooks](excerpts/05-idempotent-webhooks/) | Two copies of one payment event are applied once, even at the same moment |

These are excerpts and do not run on their own. The code is copied from the project as it is; only comments and docstrings were shortened, and `# ...` marks the places where code is left out.

## Tech stack

- Backend: Python 3.12, Django 5.2, Django REST Framework 3.18, PostgreSQL 16, Celery 5.6, Redis 7
- Frontend: Next.js 16.3, React 19.3, TypeScript 6.0, Tailwind CSS 4.3
- Tests and checks: pytest, Vitest, mypy, ruff, ESLint
- Everything runs locally in Docker. The backend tests run on PostgreSQL, never on SQLite.

Number of tests on 29 December 2026: 4670 in the backend and 1896 in the frontend.

## How I work

The code is written with Claude Code. I make the product and architecture decisions, have tests written before the code, review the diffs, check features by hand in the browser, and make the commits.

## Full source

The full source is private. I am happy to walk through it on a call.
