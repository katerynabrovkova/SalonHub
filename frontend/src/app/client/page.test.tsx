// @vitest-environment jsdom
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, RenewalUnsureError } from "@/lib/api/errors";
import type { MyAppointment } from "@/lib/booking/getMyAppointments";

// Mock the api/client.ts function boundary, not raw fetch -- getMyAppointments
// is a thin wrapper over apiRequest, so mocking here covers both the list
// fetch and the direct cancel POST this page also makes (same convention as
// login/page.test.tsx).
vi.mock("@/lib/api/client", () => ({
  apiRequest: vi.fn(),
}));

// ClientAvatarMenu (item 7) calls useRouter() for its logout redirect --
// same mock shape as login/page.test.tsx, just replace instead of push.
const replaceMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock }),
}));

// The pay action (docs/DECISIONS.md § Stage 15 planning, item 14 design
// details) goes through its own helper, mocked at that boundary so these
// tests pin what the card does with the helper's result, independent of how
// the helper talks to apiRequest (covered by payForAppointment.test.ts).
vi.mock("@/lib/booking/payForAppointment", () => ({
  payForAppointment: vi.fn(),
}));

// Imported after the mocks above so the mocked modules are what the page sees.
import { apiRequest } from "@/lib/api/client";
import { payForAppointment } from "@/lib/booking/payForAppointment";
import { AuthProvider } from "@/app/AuthContext";
import ClientDashboardPage from "./page";

const mockedApiRequest = vi.mocked(apiRequest);
const mockedPay = vi.mocked(payForAppointment);

// ClientAvatarMenu (item 7) reads useAuth(), so this page now needs a real
// AuthProvider wrapping it, not just the bare component -- same reasoning
// login/page.test.tsx/register's tests already wrap their pages.
const ME = {
  email: "alice@example.com",
  role: "client" as const,
  name: "Alice",
  phone: "+10000000000",
  email_verified: true,
};

function renderDashboard() {
  return render(
    <AuthProvider>
      <ClientDashboardPage />
    </AuthProvider>,
  );
}

const DAY_MS = 24 * 60 * 60 * 1000;

/**
 * `ms` as the API now sends appointment times: ISO 8601 with the salon's
 * offset, whole seconds, e.g. "2026-09-21T12:15:00+03:00" (docs/DECISIONS.md
 * § "Appointment times in the salon's time zone", point 1). Kyiv's summer
 * offset is enough here: these fixtures only need the API's shape and the
 * right instant (to the second), not a particular wall time.
 */
function salonIso(ms: number, offsetHours = 3): string {
  const wallClock = new Date(ms + offsetHours * 60 * 60 * 1000).toISOString().slice(0, 19);
  const sign = offsetHours < 0 ? "-" : "+";
  return `${wallClock}${sign}${String(Math.abs(offsetHours)).padStart(2, "0")}:00`;
}

const FUTURE = salonIso(Date.now() + 3 * DAY_MS);
const PAST = salonIso(Date.now() - 3 * DAY_MS);

let nextId = 1;

/**
 * `MyAppointment` plus the three money fields appointments/mine/ now returns
 * (docs/DECISIONS.md § "Price and prepayment on dashboard cards", point 1).
 * Declared here until the frontend type gains them.
 */
type DashboardAppointment = MyAppointment & {
  deposit_amount: string | null;
  currency: string;
  deposit_outcome: "refunded" | "refund_processing" | "withheld" | null;
};

function buildAppointment(overrides: Partial<DashboardAppointment> = {}): DashboardAppointment {
  const id = nextId++;
  return {
    id,
    status: "confirmed",
    start_datetime: FUTURE,
    end_datetime: FUTURE,
    specialist: { id: 100, name: "Jane" },
    service: { id: 200, name: "Manicure" },
    cancelled_at: null,
    cancelled_by: null,
    cancellation_reason: "",
    service_price_at_booking: "500.00",
    deposit_percentage_at_booking: "20.00",
    payment_status: null,
    payment_amount: null,
    amount_due_at_visit: null,
    refund_deadline: null,
    deposit_amount: "100.00",
    currency: "UAH",
    deposit_outcome: null,
    ...overrides,
  };
}

function emptyPage() {
  return { count: 0, next: null, previous: null, results: [] };
}

function pageOf(appointments: MyAppointment[]) {
  return { count: appointments.length, next: null, previous: null, results: appointments };
}

/**
 * Routes every mocked apiRequest call by its `path` (and method for the
 * cancel POST), same discipline as login/page.test.tsx's mockApiRoutes --
 * keeps tests correct regardless of exact call ordering.
 */
function mockApiRoutes({
  list,
  cancel,
}: {
  list?: () => unknown;
  cancel?: (id: number) => unknown;
} = {}) {
  mockedApiRequest.mockImplementation((...args) => {
    const [, path, options] = args as [string, string, RequestInit | undefined];
    if (path === "/auth/me/") {
      return Promise.resolve(ME);
    }
    if (path === "/appointments/mine/") {
      return Promise.resolve(list ? list() : emptyPage());
    }
    const cancelMatch = /^\/appointments\/(\d+)\/cancel\/$/.exec(path);
    if (cancelMatch && (options?.method ?? "GET").toUpperCase() === "POST") {
      const id = Number(cancelMatch[1]);
      return cancel
        ? Promise.resolve(cancel(id))
        : Promise.reject(new Error(`unexpected cancel call for ${id}`));
    }
    throw new Error(`unexpected apiRequest call: ${path}`);
  });
}

beforeEach(() => {
  nextId = 1;
  mockedApiRequest.mockReset();
  mockedPay.mockReset();
  replaceMock.mockReset();
  // Cancelling now asks for confirmation first; accept by default so the
  // existing cancel tests exercise the request exactly as before (same
  // convention as ClientAvatarMenu.test.tsx's logout confirm). Tests that
  // decline, or assert the text, override this.
  vi.spyOn(window, "confirm").mockReturnValue(true);
});

const CONFIRM_UNPAID = "Скасувати бронювання?";
const CONFIRM_REFUND = "Скасувати бронювання? Передоплату буде повернено.";
const CONFIRM_NO_REFUND =
  "Скасувати бронювання? До візиту менше 24 годин, тому передоплата не повертається.";

/** How many cancel POSTs the page has sent for `id`. */
function cancelRequestCount(id: number): number {
  return mockedApiRequest.mock.calls.filter(([, path]) => path === `/appointments/${id}/cancel/`)
    .length;
}

/** How many times the page has fetched `appointments/mine/` so far. */
function listFetchCount(): number {
  return mockedApiRequest.mock.calls.filter(([, path]) => path === "/appointments/mine/").length;
}

/** The card (`<li>`) whose service name is `serviceName`. */
async function findCard(serviceName: string): Promise<HTMLElement> {
  const nameEl = await screen.findByText(serviceName);
  const card = nameEl.closest("li");
  expect(card).not.toBeNull();
  return card as HTMLElement;
}

function payResponse(providerData: string | null) {
  return {
    payment: { id: 900, status: "pending", amount: "100.00", currency: "UAH" },
    provider_data: providerData,
  };
}

const AWAITING_CONFIRMATION = /Очікуємо підтвердження оплати/;
const CONNECTION_FAILED = "Не вдалося з'єднатися. Перевірте інтернет і спробуйте ще раз.";
const PAYMENT_SERVICE_DOWN = "Сервіс оплати тимчасово не відповідає. Спробуйте за кілька хвилин.";

describe("ClientDashboardPage", () => {
  // --- 1. Section split ------------------------------------------------

  it("test_splits_appointments_into_upcoming_and_past_sections", async () => {
    const upcomingConfirmed = buildAppointment({ status: "confirmed", start_datetime: FUTURE });
    const upcomingPending = buildAppointment({ status: "pending_payment", start_datetime: FUTURE });
    const completedPast = buildAppointment({ status: "completed", start_datetime: PAST });
    // Cancelled but with a FUTURE start_datetime -- must still land in
    // "Минулі", never "Найближчі" (docs/DECISIONS.md § Stage 15 planning,
    // item 4: "a cancelled appointment always shows under Минулі
    // regardless of its start_datetime").
    const cancelledFutureDated = buildAppointment({
      status: "cancelled",
      start_datetime: FUTURE,
    });
    mockApiRoutes({
      list: () =>
        pageOf([upcomingConfirmed, upcomingPending, completedPast, cancelledFutureDated]),
    });

    renderDashboard();

    await waitFor(() => expect(screen.getByText("Найближчі")).toBeInTheDocument());

    const upcomingHeading = screen.getByRole("heading", { name: "Найближчі" });
    const pastHeading = screen.getByRole("heading", { name: "Минулі" });
    const upcomingSection = upcomingHeading.closest("section");
    const pastSection = pastHeading.closest("section");
    expect(upcomingSection).not.toBeNull();
    expect(pastSection).not.toBeNull();

    // Two confirmed/pending_payment + future-dated cards under Найближчі.
    expect(upcomingSection?.querySelectorAll("li").length).toBe(2);
    // completed (past) + cancelled-but-future-dated under Минулі.
    expect(pastSection?.querySelectorAll("li").length).toBe(2);
    expect(pastSection?.textContent).toContain("Скасовано");
  });

  // --- 2. Status badges --------------------------------------------------

  it.each([
    ["confirmed", "Підтверджено"],
    ["pending_payment", "Очікує оплати"],
    ["completed", "Завершено"],
    ["cancelled", "Скасовано"],
    ["expired", "Термін минув"],
  ] as const)("test_status_badge_%s_renders_as_%s", async (status, badgeText) => {
    mockApiRoutes({
      list: () => pageOf([buildAppointment({ status, start_datetime: PAST })]),
    });

    renderDashboard();

    await waitFor(() => expect(screen.getByText(badgeText)).toBeInTheDocument());
  });

  // --- 3. Payment-line variants -------------------------------------------
  // The confirmed, cancelled-withheld, refund-pending and refunded line tests
  // that used to live here asserted the old wording ("Депозит"), a
  // hardcoded "₴" and lines derived from payment_status; the spec replaced
  // all three (docs/DECISIONS.md § "Price and prepayment on dashboard
  // cards", points 2, 4, 5). Their cases are covered under the current spec
  // in "price and prepayment" below.

  it("test_payment_line_completed_shows_no_line_even_with_a_succeeded_payment", async () => {
    mockApiRoutes({
      list: () =>
        pageOf([
          buildAppointment({
            status: "completed",
            start_datetime: PAST,
            payment_status: "succeeded",
            payment_amount: "100.00",
            amount_due_at_visit: "400.00",
          }),
        ]),
    });

    renderDashboard();

    await waitFor(() => expect(screen.getByText("Завершено")).toBeInTheDocument());
    expect(screen.queryByText(/Оплата при візиті/)).not.toBeInTheDocument();
    expect(screen.queryByText(/₴/)).not.toBeInTheDocument();
  });

  // --- 3a. Price and prepayment (docs/DECISIONS.md § "Price and prepayment on
  // dashboard cards", points 2-5) ----------------------------------------
  // Expected amounts are the literal strings formatPrice produces (uk-UA:
  // "120,00 USD", "24,00 EUR"), matched through looseText because the
  // separator before the currency is U+00A0 (CLAUDE.md). The "no price"
  // cards use amounts (777.00 / 155.00 / 622.00) that cannot occur in a
  // rendered date, so their absence is checked on the card's whole text.

  describe("price and prepayment", () => {
    function escapeRegExp(text: string): string {
      return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    }

    /** `text` as a pattern body in which each whitespace run also matches U+00A0. */
    function loose(text: string): string {
      return escapeRegExp(text).replace(/\s+/g, "\\s+");
    }

    /** The card (`<li>`) whose service name starts `serviceName`'s own text node. */
    async function findMoneyCard(serviceName: string): Promise<HTMLElement> {
      const nameEl = await screen.findByText(new RegExp(`^${escapeRegExp(serviceName)}`));
      const card = nameEl.closest("li");
      expect(card).not.toBeNull();
      return card as HTMLElement;
    }

    /** The card's title row (its first child): name, then price, then badge. */
    function expectPriceInTitleRow(
      card: HTMLElement,
      { name, price, badge }: { name: string; price: string; badge: string },
    ) {
      const titleRow = card.firstElementChild as HTMLElement;
      expect(titleRow.textContent).toMatch(
        new RegExp(`^${escapeRegExp(name)}\\s*${loose(price)}\\s*${escapeRegExp(badge)}$`),
      );
    }

    /**
     * The money line: the innermost element on the card whose whole text is
     * `text`, outside the title row (it sits under the date).
     */
    function expectMoneyLine(card: HTMLElement, text: string) {
      const line = moneyLineElement(card, text);
      expect(line, `no element with text "${text}" on the card`).toBeDefined();
      expect(card.firstElementChild?.contains(line as Element)).toBe(false);
    }

    /** The innermost element on the card whose whole text is `text`, if any. */
    function moneyLineElement(card: HTMLElement, text: string): Element | undefined {
      const pattern = new RegExp(`^${loose(text)}$`);
      const matches = (el: Element) => pattern.test((el.textContent ?? "").trim());
      return Array.from(card.querySelectorAll("*")).find(
        (el) => matches(el) && !Array.from(el.children).some(matches),
      );
    }

    const MONEY_TEXT = /Передоплат|Оплата при візиті|Повернено|Повернення обробляється|утримано/;

    /** Nothing about money anywhere on the card: no amount, currency or line. */
    function expectNoMoney(card: HTMLElement) {
      const text = card.textContent ?? "";
      expect(text).not.toMatch(/777|155|622/);
      expect(text).not.toMatch(/USD|₴/);
      expect(text).not.toMatch(MONEY_TEXT);
    }

    /** A card whose every money field is set, so a rendered price or line shows. */
    const FULL_MONEY = {
      service_price_at_booking: "777.00",
      deposit_amount: "155.00",
      payment_amount: "155.00",
      amount_due_at_visit: "622.00",
      currency: "USD",
    };

    const PRICED = {
      service_price_at_booking: "120.00",
      deposit_amount: "24.00",
      currency: "USD",
    };

    /**
     * Positive control for every "no money" test: a pending card, rendered
     * next to the card under test, that must show its price and prepayment
     * line. Without it a page that renders no money anywhere would pass.
     */
    function controlCard(): DashboardAppointment {
      return buildAppointment({
        ...PRICED,
        status: "pending_payment",
        service: { id: 299, name: "Контроль" },
      });
    }

    async function expectControlCardPriced() {
      const card = await findMoneyCard("Контроль");
      expectPriceInTitleRow(card, { name: "Контроль", price: "120,00 USD", badge: "Очікує оплати" });
      expectMoneyLine(card, "Передоплата: 24,00 USD");
    }

    it("test_pending_payment_card_shows_price_and_prepayment_line", async () => {
      mockApiRoutes({
        list: () =>
          pageOf([
            buildAppointment({
              ...PRICED,
              status: "pending_payment",
              service: { id: 201, name: "Манікюр" },
            }),
          ]),
      });

      renderDashboard();

      const card = await findMoneyCard("Манікюр");
      expectPriceInTitleRow(card, { name: "Манікюр", price: "120,00 USD", badge: "Очікує оплати" });
      expectMoneyLine(card, "Передоплата: 24,00 USD");
    });

    it("test_confirmed_card_shows_price_and_amount_due_at_visit", async () => {
      mockApiRoutes({
        list: () =>
          pageOf([
            buildAppointment({
              ...PRICED,
              status: "confirmed",
              service: { id: 201, name: "Манікюр" },
              payment_status: "succeeded",
              payment_amount: "24.00",
              amount_due_at_visit: "96.00",
            }),
          ]),
      });

      renderDashboard();

      const card = await findMoneyCard("Манікюр");
      expectPriceInTitleRow(card, { name: "Манікюр", price: "120,00 USD", badge: "Підтверджено" });
      expectMoneyLine(card, "Оплата при візиті: 96,00 USD");
    });

    it("test_prepayment_line_is_strong_and_amount_due_line_is_not", async () => {
      // Point 4: the pending-payment line is bold, the confirmed one is not.
      mockApiRoutes({
        list: () =>
          pageOf([
            buildAppointment({
              ...PRICED,
              status: "pending_payment",
              service: { id: 201, name: "Манікюр" },
            }),
            buildAppointment({
              ...PRICED,
              status: "confirmed",
              service: { id: 202, name: "Педикюр" },
              payment_status: "succeeded",
              payment_amount: "24.00",
              amount_due_at_visit: "96.00",
            }),
          ]),
      });

      renderDashboard();

      const pendingLine = moneyLineElement(
        await findMoneyCard("Манікюр"),
        "Передоплата: 24,00 USD",
      );
      const confirmedLine = moneyLineElement(
        await findMoneyCard("Педикюр"),
        "Оплата при візиті: 96,00 USD",
      );
      expect(pendingLine).toBeDefined();
      expect(confirmedLine).toBeDefined();
      expect(pendingLine?.closest("strong")).not.toBeNull();
      expect(confirmedLine?.closest("strong")).toBeNull();
    });

    // Cancelled and expired cards take their money line only from
    // deposit_outcome (point 4), never from payment_status, with
    // deposit_amount as the amount. payment_amount is "31.00" here, so a line
    // built from it instead of deposit_amount ("24.00") cannot pass.
    it.each([
      ["cancelled", "refund_processing", "refund_pending", "Скасовано", "Повернення обробляється: 24,00 USD"],
      ["expired", "refund_processing", "succeeded", "Термін минув", "Повернення обробляється: 24,00 USD"],
      ["cancelled", "refunded", "refunded", "Скасовано", "Повернено: 24,00 USD"],
      ["expired", "refunded", "refunded", "Термін минув", "Повернено: 24,00 USD"],
      ["cancelled", "withheld", "succeeded", "Скасовано", "Передоплату утримано: 24,00 USD"],
    ] as const)(
      "test_%s_card_shows_price_and_line_from_deposit_outcome_(%s_payment_%s)",
      async (status, outcome, paymentStatus, badge, line) => {
        mockApiRoutes({
          list: () =>
            pageOf([
              buildAppointment({
                ...PRICED,
                status,
                start_datetime: PAST,
                service: { id: 201, name: "Манікюр" },
                payment_status: paymentStatus,
                payment_amount: "31.00",
                deposit_outcome: outcome,
              }),
            ]),
        });

        renderDashboard();

        const card = await findMoneyCard("Манікюр");
        expectPriceInTitleRow(card, { name: "Манікюр", price: "120,00 USD", badge });
        expectMoneyLine(card, line);
      },
    );

    it("test_cancelled_succeeded_card_with_refund_processing_is_not_shown_as_withheld", async () => {
      // payment_status "succeeded" on a cancelled card is exactly what the
      // old rule turned into "withheld". deposit_outcome says the refund is
      // owed, and only deposit_outcome decides.
      mockApiRoutes({
        list: () =>
          pageOf([
            buildAppointment({
              ...PRICED,
              status: "cancelled",
              start_datetime: PAST,
              service: { id: 201, name: "Манікюр" },
              payment_status: "succeeded",
              payment_amount: "24.00",
              deposit_outcome: "refund_processing",
            }),
          ]),
      });

      renderDashboard();

      const card = await findMoneyCard("Манікюр");
      expectPriceInTitleRow(card, { name: "Манікюр", price: "120,00 USD", badge: "Скасовано" });
      expectMoneyLine(card, "Повернення обробляється: 24,00 USD");
      expect(card.textContent).not.toMatch(/утримано/);
    });

    it("test_expired_succeeded_card_with_null_outcome_shows_no_price_and_no_line", async () => {
      // Replaces test_card_shows_no_price_and_no_money_line_(expired): an
      // expired card does show a line when deposit_outcome has one (above);
      // with deposit_outcome null it shows nothing, whatever payment_status
      // says.
      mockApiRoutes({
        list: () =>
          pageOf([
            buildAppointment({
              ...FULL_MONEY,
              status: "expired",
              start_datetime: PAST,
              service: { id: 201, name: "Манікюр" },
              payment_status: "succeeded",
              deposit_outcome: null,
            }),
            controlCard(),
          ]),
      });

      renderDashboard();

      const card = await findMoneyCard("Манікюр");
      expect(card.textContent).toContain("Термін минув");
      expectNoMoney(card);
      await expectControlCardPriced();
    });

    it.each([null, "pending", "failed"] as const)(
      "test_cancelled_card_without_a_kept_or_returned_payment_shows_no_money_(payment_%s)",
      async (paymentStatus) => {
        mockApiRoutes({
          list: () =>
            pageOf([
              buildAppointment({
                ...FULL_MONEY,
                status: "cancelled",
                start_datetime: PAST,
                service: { id: 201, name: "Манікюр" },
                payment_status: paymentStatus,
                payment_amount: paymentStatus === null ? null : "155.00",
                amount_due_at_visit: null,
                deposit_outcome: null,
              }),
              controlCard(),
            ]),
        });

        renderDashboard();

        const card = await findMoneyCard("Манікюр");
        expect(card.textContent).toContain("Скасовано");
        expectNoMoney(card);
        await expectControlCardPriced();
      },
    );

    it.each(["completed", "no_show"] as const)(
      "test_card_shows_no_price_and_no_money_line_(%s)",
      async (status) => {
        mockApiRoutes({
          list: () =>
            pageOf([
              buildAppointment({
                ...FULL_MONEY,
                status,
                start_datetime: PAST,
                service: { id: 201, name: "Манікюр" },
                payment_status: "succeeded",
              }),
              controlCard(),
            ]),
        });

        renderDashboard();

        const card = await findMoneyCard("Манікюр");
        expectNoMoney(card);
        await expectControlCardPriced();
      },
    );

    it("test_pending_payment_card_with_null_deposit_shows_no_price_and_no_prepayment", async () => {
      mockApiRoutes({
        list: () =>
          pageOf([
            buildAppointment({
              ...FULL_MONEY,
              status: "pending_payment",
              service: { id: 201, name: "Манікюр" },
              deposit_amount: null,
              payment_amount: null,
              amount_due_at_visit: null,
            }),
            controlCard(),
          ]),
      });

      renderDashboard();

      const card = await findMoneyCard("Манікюр");
      expect(card.textContent).toContain("Очікує оплати");
      expectNoMoney(card);
      await expectControlCardPriced();
    });

    it("test_currency_comes_from_the_api_and_no_hardcoded_hryvnia_remains", async () => {
      mockApiRoutes({
        list: () =>
          pageOf([
            buildAppointment({
              status: "pending_payment",
              service: { id: 201, name: "Манікюр" },
              service_price_at_booking: "120.00",
              deposit_amount: "24.00",
              currency: "EUR",
            }),
          ]),
      });

      renderDashboard();

      const card = await findMoneyCard("Манікюр");
      expectPriceInTitleRow(card, { name: "Манікюр", price: "120,00 EUR", badge: "Очікує оплати" });
      expectMoneyLine(card, "Передоплата: 24,00 EUR");
      expect(document.body.textContent).not.toContain("₴");
    });

    it("test_the_word_depozyt_appears_on_no_card", async () => {
      const cards = [
        buildAppointment({ ...PRICED, status: "pending_payment", service: { id: 1, name: "A1" } }),
        buildAppointment({
          ...PRICED,
          status: "confirmed",
          service: { id: 2, name: "A2" },
          payment_status: "succeeded",
          payment_amount: "24.00",
          amount_due_at_visit: "96.00",
        }),
        ...(
          [
            ["succeeded", "withheld"],
            ["refunded", "refunded"],
            ["refund_pending", "refund_processing"],
          ] as const
        ).map(([paymentStatus, outcome], i) =>
          buildAppointment({
            ...PRICED,
            status: "cancelled",
            start_datetime: PAST,
            service: { id: 3 + i, name: `A${3 + i}` },
            payment_status: paymentStatus,
            payment_amount: "24.00",
            deposit_outcome: outcome,
          }),
        ),
      ];
      mockApiRoutes({ list: () => pageOf(cards) });

      renderDashboard();

      // Every card rendered, and the withheld line is there in its new wording,
      // so the absence below is not just an empty page.
      await waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(cards.length));
      expect(document.body.textContent).toMatch(/Передоплату утримано/);
      expect(document.body.textContent).not.toMatch(/Депозит/i);
    });
  });

  // --- 4. Cancel action ----------------------------------------------------

  it("test_cancel_success_refetches_and_the_item_moves_to_minuli_as_cancelled", async () => {
    const user = userEvent.setup();
    const appointment = buildAppointment({ status: "confirmed", start_datetime: FUTURE });
    let cancelled = false;
    mockApiRoutes({
      list: () =>
        pageOf([cancelled ? { ...appointment, status: "cancelled" as const } : appointment]),
      cancel: (id) => {
        cancelled = true;
        return { ...appointment, id, status: "cancelled" };
      },
    });

    renderDashboard();

    await waitFor(() => expect(screen.getByText("Підтверджено")).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: "Скасувати" }));

    await waitFor(() => expect(screen.getByText("Скасовано")).toBeInTheDocument());
    // Section reflects the refetched (now cancelled) state -- no longer
    // treated as upcoming, no lingering "Підтверджено" badge.
    expect(screen.queryByText("Підтверджено")).not.toBeInTheDocument();
    const pastSection = screen.getByRole("heading", { name: "Минулі" }).closest("section");
    expect(pastSection?.textContent).toContain("Скасовано");
  });

  it("test_cancel_409_shows_error_message_without_crashing", async () => {
    const user = userEvent.setup();
    const appointment = buildAppointment({ status: "confirmed", start_datetime: FUTURE });
    mockApiRoutes({
      list: () => pageOf([appointment]),
      cancel: () => {
        throw new ApiError(409, "invalid_state_transition", "Conflict.");
      },
    });

    renderDashboard();
    await waitFor(() => expect(screen.getByText("Підтверджено")).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: "Скасувати" }));

    await waitFor(() =>
      expect(screen.getByText("Це бронювання вже не можна скасувати.")).toBeInTheDocument(),
    );
    // Still rendered, still confirmed -- no crash, no silent data loss.
    expect(screen.getByText("Підтверджено")).toBeInTheDocument();
  });

  it("test_cancel_404_shows_error_message_without_crashing", async () => {
    const user = userEvent.setup();
    const appointment = buildAppointment({ status: "confirmed", start_datetime: FUTURE });
    mockApiRoutes({
      list: () => pageOf([appointment]),
      cancel: () => {
        throw new ApiError(404, "not_found", "Not found.");
      },
    });

    renderDashboard();
    await waitFor(() => expect(screen.getByText("Підтверджено")).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: "Скасувати" }));

    await waitFor(() =>
      expect(screen.getByText("Бронювання не знайдено.")).toBeInTheDocument(),
    );
    expect(screen.getByText("Підтверджено")).toBeInTheDocument();
  });

  // --- 4b. Cancel confirmation (item 14 design details, refund_deadline) --

  it.each([
    [
      "unpaid_pending_payment",
      () => buildAppointment({ status: "pending_payment", payment_status: null }),
      CONFIRM_UNPAID,
    ],
    [
      "paid_before_the_refund_deadline",
      () =>
        buildAppointment({
          status: "confirmed",
          payment_status: "succeeded",
          refund_deadline: new Date(Date.now() + 2 * DAY_MS).toISOString(),
        }),
      CONFIRM_REFUND,
    ],
    [
      "paid_after_the_refund_deadline",
      () =>
        buildAppointment({
          status: "confirmed",
          payment_status: "succeeded",
          refund_deadline: new Date(Date.now() - 60 * 60 * 1000).toISOString(),
        }),
      CONFIRM_NO_REFUND,
    ],
  ] as const)(
    "test_cancel_%s_asks_with_its_text_and_accepting_sends_the_request",
    async (_label, makeAppointment, expectedText) => {
      const user = userEvent.setup();
      const appointment = makeAppointment();
      mockApiRoutes({
        list: () => pageOf([appointment]),
        cancel: (id) => ({ ...appointment, id, status: "cancelled" }),
      });

      renderDashboard();
      const card = await findCard("Manicure");

      await user.click(within(card).getByRole("button", { name: "Скасувати" }));

      expect(window.confirm).toHaveBeenCalledTimes(1);
      expect(window.confirm).toHaveBeenCalledWith(expectedText);
      await waitFor(() => expect(cancelRequestCount(appointment.id)).toBe(1));
    },
  );

  it("test_confirmed_appointment_past_its_start_has_no_cancel_button", async () => {
    // docs/DECISIONS.md § Client dashboard (28.11.2026): no cancel button
    // once start_datetime has passed. Started an hour ago, ends in an hour,
    // still confirmed (the completion sweep has not run).
    const appointment = buildAppointment({
      status: "confirmed",
      start_datetime: salonIso(Date.now() - 60 * 60 * 1000),
      end_datetime: salonIso(Date.now() + 60 * 60 * 1000),
    });
    mockApiRoutes({ list: () => pageOf([appointment]) });

    renderDashboard();
    const card = await findCard("Manicure");

    expect(within(card).getByText("Підтверджено")).toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: "Скасувати" })).not.toBeInTheDocument();
  });

  it("test_cancel_declined_sends_no_request_and_leaves_the_card_unchanged", async () => {
    const user = userEvent.setup();
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const appointment = buildAppointment({ status: "confirmed" });
    mockApiRoutes({
      list: () => pageOf([appointment]),
      cancel: (id) => ({ ...appointment, id, status: "cancelled" }),
    });

    renderDashboard();
    const card = await findCard("Manicure");
    const fetchesBefore = listFetchCount();
    const cardBefore = card.innerHTML;

    await user.click(within(card).getByRole("button", { name: "Скасувати" }));

    expect(window.confirm).toHaveBeenCalledTimes(1);
    expect(cancelRequestCount(appointment.id)).toBe(0);
    expect(listFetchCount()).toBe(fetchesBefore);
    expect(within(card).getByRole("button", { name: "Скасувати" })).toBeEnabled();
    expect(card.innerHTML).toBe(cardBefore);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  describe("with a frozen clock", () => {
    // Only Date is faked: Testing Library's waitFor and userEvent keep
    // their real timers.
    const LOADED_AT = new Date("2026-10-10T09:00:00Z").getTime();
    const DEADLINE = new Date("2026-10-10T10:00:00Z").getTime();

    beforeEach(() => {
      vi.useFakeTimers({ toFake: ["Date"] });
      vi.setSystemTime(LOADED_AT);
    });

    afterEach(() => {
      vi.useRealTimers();
    });

    function paidBeforeDeadline() {
      return buildAppointment({
        status: "confirmed",
        payment_status: "succeeded",
        start_datetime: salonIso(DEADLINE + DAY_MS),
        refund_deadline: new Date(DEADLINE).toISOString(),
      });
    }

    it("test_cancel_text_is_chosen_at_click_time_not_at_list_load_time", async () => {
      const user = userEvent.setup();
      const appointment = paidBeforeDeadline();
      mockApiRoutes({
        list: () => pageOf([appointment]),
        cancel: (id) => ({ ...appointment, id, status: "cancelled" }),
      });

      renderDashboard();
      const card = await findCard("Manicure");

      // The list was loaded while a refund was still possible; the page
      // stays open past the deadline before the click.
      vi.setSystemTime(DEADLINE + 60 * 1000);
      await user.click(within(card).getByRole("button", { name: "Скасувати" }));

      expect(window.confirm).toHaveBeenCalledWith(CONFIRM_NO_REFUND);
    });

    it("test_cancel_exactly_at_the_deadline_still_offers_the_refund_like_the_backend", async () => {
      const user = userEvent.setup();
      const appointment = paidBeforeDeadline();
      mockApiRoutes({
        list: () => pageOf([appointment]),
        cancel: (id) => ({ ...appointment, id, status: "cancelled" }),
      });

      renderDashboard();
      const card = await findCard("Manicure");

      // booking.services._is_refund_eligible: now <= refund_deadline.
      vi.setSystemTime(DEADLINE);
      await user.click(within(card).getByRole("button", { name: "Скасувати" }));

      expect(window.confirm).toHaveBeenCalledWith(CONFIRM_REFUND);
    });
  });

  // --- 5. Pay action (item 14 design details, P3) ------------------------

  it("test_pay_button_shows_only_on_the_pending_payment_card", async () => {
    mockApiRoutes({
      list: () =>
        pageOf([
          buildAppointment({ status: "pending_payment", service: { id: 1, name: "Pending" } }),
          buildAppointment({ status: "confirmed", service: { id: 2, name: "Confirmed" } }),
          buildAppointment({
            status: "cancelled",
            start_datetime: PAST,
            service: { id: 3, name: "Cancelled" },
          }),
          buildAppointment({
            status: "expired",
            start_datetime: PAST,
            service: { id: 4, name: "Expired" },
          }),
        ]),
    });

    renderDashboard();

    const pending = await findCard("Pending");
    expect(within(pending).getByRole("button", { name: "Оплатити" })).toBeInTheDocument();
    for (const name of ["Confirmed", "Cancelled", "Expired"]) {
      const card = await findCard(name);
      expect(within(card).queryByRole("button", { name: "Оплатити" })).not.toBeInTheDocument();
    }
  });

  it("test_pay_click_calls_the_helper_once_with_the_id_and_disables_the_button_in_flight", async () => {
    const user = userEvent.setup();
    const appointment = buildAppointment({ status: "pending_payment" });
    mockApiRoutes({ list: () => pageOf([appointment]) });
    let resolvePay: (value: ReturnType<typeof payResponse>) => void = () => {};
    mockedPay.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolvePay = resolve;
        }),
    );

    renderDashboard();
    const card = await findCard("Manicure");
    const button = within(card).getByRole("button", { name: "Оплатити" });

    await user.click(button);

    await waitFor(() => expect(button).toBeDisabled());
    expect(mockedPay).toHaveBeenCalledTimes(1);
    expect(mockedPay).toHaveBeenCalledWith(expect.any(String), appointment.id);

    resolvePay(payResponse(null));
    await waitFor(() => expect(within(card).getByText(AWAITING_CONFIRMATION)).toBeInTheDocument());
  });

  it("test_pay_success_refetches_the_list", async () => {
    const user = userEvent.setup();
    mockApiRoutes({ list: () => pageOf([buildAppointment({ status: "pending_payment" })]) });
    mockedPay.mockResolvedValue(payResponse(null));

    renderDashboard();
    const card = await findCard("Manicure");
    const fetchesBefore = listFetchCount();

    await user.click(within(card).getByRole("button", { name: "Оплатити" }));

    await waitFor(() => expect(listFetchCount()).toBe(fetchesBefore + 1));
  });

  it("test_pay_success_with_provider_data_shows_a_link_to_it_on_the_card", async () => {
    const user = userEvent.setup();
    const invoiceUrl = "https://secure.example-psp.test/invoice/abc123";
    const appointment = buildAppointment({ status: "pending_payment" });
    let paid = false;
    mockApiRoutes({
      // After paying, the list reflects the PENDING Payment -- the link must
      // survive that refetch, since only the pay response carries it.
      list: () => pageOf([paid ? { ...appointment, payment_status: "pending" as const } : appointment]),
    });
    mockedPay.mockImplementation(async () => {
      paid = true;
      return payResponse(invoiceUrl);
    });

    renderDashboard();
    const card = await findCard("Manicure");

    await user.click(within(card).getByRole("button", { name: "Оплатити" }));

    await waitFor(() => {
      const links = within(card).queryAllByRole("link");
      expect(links.some((link) => link.getAttribute("href") === invoiceUrl)).toBe(true);
    });
  });

  it.each([
    ["javascript_url", "javascript:alert(1)"],
    ["http_url", "http://insecure.example-psp.test/invoice/abc123"],
    ["not_a_url", "not a url at all"],
    ["empty_string", ""],
  ])(
    "test_pay_success_with_non_https_provider_data_%s_renders_no_link",
    async (_label, providerData) => {
      const user = userEvent.setup();
      // Built once, outside `list`: the refetch must return the SAME id.
      const appointment = buildAppointment({ status: "pending_payment" });
      mockApiRoutes({ list: () => pageOf([appointment]) });
      mockedPay.mockResolvedValue(payResponse(providerData));

      renderDashboard();
      const card = await findCard("Manicure");

      await user.click(within(card).getByRole("button", { name: "Оплатити" }));

      await waitFor(() =>
        expect(within(card).getByText(AWAITING_CONFIRMATION)).toBeInTheDocument(),
      );
      expect(within(card).queryAllByRole("link")).toHaveLength(0);
      expect(document.querySelector('a[href^="javascript:"]')).toBeNull();
    },
  );

  it.each([
    ["without_provider_data", null],
    ["with_https_provider_data", "https://secure.example-psp.test/invoice/abc123"],
  ])(
    "test_pay_state_is_not_rendered_once_the_refetched_card_is_confirmed_%s",
    async (_label, providerData) => {
    const user = userEvent.setup();
    const appointment = buildAppointment({ status: "pending_payment" });
    let paid = false;
    // The webhook confirmed the booking between the pay call and the
    // refetch: stale per-card pay state must not linger on a confirmed card.
    mockApiRoutes({
      list: () =>
        pageOf([
          paid
            ? { ...appointment, status: "confirmed" as const, payment_status: "succeeded" as const }
            : appointment,
        ]),
    });
    mockedPay.mockImplementation(async () => {
      paid = true;
      return payResponse(providerData);
    });

    renderDashboard();
    const card = await findCard("Manicure");

    await user.click(within(card).getByRole("button", { name: "Оплатити" }));

    await waitFor(() => expect(screen.getByText("Підтверджено")).toBeInTheDocument());
    const refetchedCard = await findCard("Manicure");
    expect(within(refetchedCard).queryByText(AWAITING_CONFIRMATION)).not.toBeInTheDocument();
    expect(within(refetchedCard).queryAllByRole("link")).toHaveLength(0);
    },
  );

  it("test_pay_success_without_provider_data_shows_awaiting_confirmation_on_the_card", async () => {
    const user = userEvent.setup();
    // The list keeps reporting no Payment, so the message can only come from
    // the pay response itself, not from test 7's payment_status rule. Built
    // once, outside `list`: the refetch must return the SAME id.
    const appointment = buildAppointment({ status: "pending_payment" });
    mockApiRoutes({ list: () => pageOf([appointment]) });
    mockedPay.mockResolvedValue(payResponse(null));

    renderDashboard();
    const card = await findCard("Manicure");
    expect(within(card).queryByText(AWAITING_CONFIRMATION)).not.toBeInTheDocument();

    await user.click(within(card).getByRole("button", { name: "Оплатити" }));

    await waitFor(() => expect(within(card).getByText(AWAITING_CONFIRMATION)).toBeInTheDocument());
  });

  it("test_pending_payment_card_with_a_pending_payment_shows_awaiting_confirmation_and_the_button", async () => {
    mockApiRoutes({
      list: () =>
        pageOf([
          buildAppointment({
            status: "pending_payment",
            payment_status: "pending",
            payment_amount: "100.00",
          }),
        ]),
    });

    renderDashboard();
    const card = await findCard("Manicure");

    expect(within(card).getByText(AWAITING_CONFIRMATION)).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Оплатити" })).toBeInTheDocument();
    expect(mockedPay).not.toHaveBeenCalled();
  });

  it("test_pay_409_shows_unavailable_message_and_refetches_the_list", async () => {
    const user = userEvent.setup();
    const appointment = buildAppointment({ status: "pending_payment" });
    let conflicted = false;
    mockApiRoutes({
      list: () => pageOf([conflicted ? { ...appointment, status: "expired" as const } : appointment]),
    });
    mockedPay.mockImplementation(async () => {
      conflicted = true;
      throw new ApiError(409, "invalid_state_transition", "Conflict.");
    });

    renderDashboard();
    const card = await findCard("Manicure");
    const fetchesBefore = listFetchCount();

    await user.click(within(card).getByRole("button", { name: "Оплатити" }));

    await waitFor(() => expect(listFetchCount()).toBe(fetchesBefore + 1));
    // The refetch moves the (now expired) card to "Минулі", so look it up
    // again rather than reusing the pre-click element.
    await waitFor(() => {
      const refetchedCard = screen.getByText("Manicure").closest("li") as HTMLElement;
      expect(
        within(refetchedCard).getByText("Це бронювання більше недоступне для оплати."),
      ).toBeInTheDocument();
    });
  });

  it("test_pay_404_shows_not_found_on_the_card", async () => {
    const user = userEvent.setup();
    mockApiRoutes({ list: () => pageOf([buildAppointment({ status: "pending_payment" })]) });
    mockedPay.mockRejectedValue(new ApiError(404, "not_found", "Not found."));

    renderDashboard();
    const card = await findCard("Manicure");

    await user.click(within(card).getByRole("button", { name: "Оплатити" }));

    await waitFor(() =>
      expect(within(card).getByText("Бронювання не знайдено.")).toBeInTheDocument(),
    );
  });

  it.each([
    // Reached the server, which (or whose payment provider) failed.
    [
      "502",
      () => new ApiError(502, "payment_provider_error", "Bad gateway."),
      PAYMENT_SERVICE_DOWN,
    ],
    // Never reached the server: fetch itself threw.
    ["network_error", () => new TypeError("Failed to fetch"), CONNECTION_FAILED],
    // apiRequest's S2 silent renewal couldn't tell whether the session
    // survived -- a connectivity problem from the user's point of view.
    ["renewal_unsure", () => new RenewalUnsureError(), CONNECTION_FAILED],
  ] as const)(
    "test_pay_%s_shows_its_error_message_on_the_card",
    async (_label, makeError, expectedMessage) => {
      const user = userEvent.setup();
      mockApiRoutes({ list: () => pageOf([buildAppointment({ status: "pending_payment" })]) });
      mockedPay.mockRejectedValue(makeError());

      renderDashboard();
      const card = await findCard("Manicure");

      await user.click(within(card).getByRole("button", { name: "Оплатити" }));

      await waitFor(() => expect(within(card).getByText(expectedMessage)).toBeInTheDocument());
    },
  );

  it("test_pay_error_on_one_card_does_not_show_on_another", async () => {
    const user = userEvent.setup();
    const first = buildAppointment({ status: "pending_payment", service: { id: 1, name: "First" } });
    const second = buildAppointment({
      status: "pending_payment",
      service: { id: 2, name: "Second" },
    });
    mockApiRoutes({ list: () => pageOf([first, second]) });
    mockedPay.mockRejectedValue(new ApiError(502, "payment_provider_error", "Bad gateway."));

    renderDashboard();
    const firstCard = await findCard("First");
    const secondCard = await findCard("Second");

    await user.click(within(firstCard).getByRole("button", { name: "Оплатити" }));

    await waitFor(() =>
      expect(within(firstCard).getByText(PAYMENT_SERVICE_DOWN)).toBeInTheDocument(),
    );
    expect(within(secondCard).queryByText(PAYMENT_SERVICE_DOWN)).not.toBeInTheDocument();
    expect(screen.getAllByText(PAYMENT_SERVICE_DOWN)).toHaveLength(1);
  });

  // --- 5b. Appointment time in the salon's wall time -----------------------
  // docs/DECISIONS.md § "Appointment times in the salon's time zone", points
  // 2 and 3: the card shows the wall time carried in the API string, whatever
  // the zone the browser (here, the test runner) is in. The runner zone is
  // switched by assigning process.env.TZ, which Node applies at once to
  // Date's local getters and Intl's default zone; vitest's default forks pool
  // keeps it inside this file's process, and it is restored after the block.
  // The guard test proves the switch took effect.

  describe.each([
    { zone: "Asia/Tbilisi", localHourOf0915Utc: 13 },
    { zone: "America/New_York", localHourOf0915Utc: 5 },
  ])("under runner zone ($zone)", ({ zone, localHourOf0915Utc }) => {
    let previousTz: string | undefined;

    beforeAll(() => {
      previousTz = process.env.TZ;
      process.env.TZ = zone;
    });

    afterAll(() => {
      if (previousTz === undefined) {
        delete process.env.TZ;
      } else {
        process.env.TZ = previousTz;
      }
    });

    it("test_runner_zone_switch_took_effect", () => {
      expect(Intl.DateTimeFormat().resolvedOptions().timeZone).toBe(zone);
      expect(new Date("2026-07-15T09:15:00Z").getHours()).toBe(localHourOf0915Utc);
    });

    it("test_card_shows_the_salon_wall_time_from_the_api_string", async () => {
      mockApiRoutes({
        list: () =>
          pageOf([
            buildAppointment({
              status: "confirmed",
              start_datetime: "2026-07-15T12:15:00+03:00",
              end_datetime: "2026-07-15T13:15:00+03:00",
            }),
          ]),
      });

      renderDashboard();
      const card = await findCard("Manicure");

      expect(within(card).getByText("15 лип. 2026 р., 12:15")).toBeInTheDocument();
    });
  });

  // --- 6. Empty state --------------------------------------------------

  it("test_empty_state_renders_when_there_are_no_appointments", async () => {
    mockApiRoutes({ list: emptyPage });

    renderDashboard();

    await waitFor(() =>
      expect(screen.getByText("У вас поки немає жодного запису.")).toBeInTheDocument(),
    );
    expect(screen.getByRole("link", { name: "Забронювати візит" })).toHaveAttribute(
      "href",
      "/services",
    );
    expect(screen.queryByText("Найближчі")).not.toBeInTheDocument();
    expect(screen.queryByText("Минулі")).not.toBeInTheDocument();
  });

  // --- 7. New booking button (docs/DECISIONS.md § "New booking button on
  // the client dashboard") ----------------------------------------------
  //
  // Absence checks match the name by regex, so a button whose name wrongly
  // includes the "+" still counts as present there.

  describe("new booking button", () => {
    const NEW_BOOKING = "Нове бронювання";
    const NEW_BOOKING_ANY = /Нове бронювання/;

    it("test_new_booking_button_links_to_services_with_upcoming_appointments", async () => {
      mockApiRoutes({
        list: () => pageOf([buildAppointment({ status: "confirmed", start_datetime: FUTURE })]),
      });

      renderDashboard();
      await findCard("Manicure");

      expect(screen.getByText("Найближчі")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: NEW_BOOKING })).toHaveAttribute("href", "/services");
    });

    it("test_new_booking_button_shown_with_only_past_appointments", async () => {
      mockApiRoutes({
        list: () => pageOf([buildAppointment({ status: "completed", start_datetime: PAST })]),
      });

      renderDashboard();
      await findCard("Manicure");

      expect(screen.getByText("Немає майбутніх записів.")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: NEW_BOOKING })).toHaveAttribute("href", "/services");
    });

    it("test_new_booking_button_absent_in_empty_state", async () => {
      mockApiRoutes({ list: emptyPage });

      renderDashboard();

      await waitFor(() =>
        expect(screen.getByText("У вас поки немає жодного запису.")).toBeInTheDocument(),
      );
      expect(screen.getByRole("link", { name: "Забронювати візит" })).toHaveAttribute(
        "href",
        "/services",
      );
      expect(screen.queryByRole("link", { name: NEW_BOOKING_ANY })).not.toBeInTheDocument();
    });

    it("test_new_booking_button_absent_while_loading", async () => {
      // The list request never settles, so the page stays on its loading
      // text. The avatar appearing proves /auth/me/ resolved and the page
      // has re-rendered past its first frame.
      mockApiRoutes({ list: () => new Promise(() => {}) });

      renderDashboard();

      expect(await screen.findByRole("button", { name: "Меню акаунту" })).toBeInTheDocument();
      expect(screen.getByText("Завантаження...")).toBeInTheDocument();
      expect(screen.queryByRole("link", { name: NEW_BOOKING_ANY })).not.toBeInTheDocument();
    });

    it("test_new_booking_button_absent_on_error_state", async () => {
      mockApiRoutes({ list: () => Promise.reject(new Error("network down")) });

      renderDashboard();

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Не вдалося завантажити ваші записи. Спробуйте ще раз.",
      );
      expect(screen.queryByRole("link", { name: NEW_BOOKING_ANY })).not.toBeInTheDocument();
    });

    it("test_new_booking_button_plus_is_not_part_of_the_accessible_name", async () => {
      mockApiRoutes({
        list: () => pageOf([buildAppointment({ status: "confirmed", start_datetime: FUTURE })]),
      });

      renderDashboard();
      await findCard("Manicure");

      const link = screen.getByRole("link", { name: NEW_BOOKING_ANY });
      expect(link).toHaveAccessibleName(NEW_BOOKING);
      expect(link).toHaveTextContent("+ Нове бронювання");
      expect(within(link).getByText("+")).toHaveAttribute("aria-hidden", "true");
    });
  });
});
