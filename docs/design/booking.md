# Booking, payment and the guest booking page

Sizes phone / desktop where they differ; everything else from foundations.md and components.md.

## Steps
- Order: service → master → time → confirmation. Steps already chosen are skipped: "+" next to a service starts at the master step; "+" next to a master shows only her services; a time button (expanded service, work viewer) goes straight to confirmation. If only one master performs the service, the master step is skipped (server-side redirect by count), and "back" from the time step then goes to services. The number of steps (4, 3 or 2) is shown honestly.
- Phone header: back arrow on the left, "Крок N з M" centred, close cross on the right; under it a thin step bar (segments, filled up to the current step, 3 px). The header background is transparent so the top tint runs through.
- Desktop: the booking page has the common header with the logo, language and account in their usual places; its centre shows "‹", "Крок N з M" with the step bar (440) and "✕". No menu. Left the step, right a sticky "Ваш запис" card (360): service with duration, master with a short note, date and time, "Змінити" on confirmation, price, deposit, rest to pay in the salon, free cancellation; the "Далі" / "Підтвердити запис" button and the consent line under it are inside this card. No separate summary on the left.
- Step titles (page title size): "Оберіть послугу", "Оберіть майстриню", "Оберіть час", "Підтвердження".
- Phone bottom: a short summary of the choices and a button that says what comes next ("Далі: майстриня", "Далі: час", "Далі: контакти"); disabled (opacity .35) until something is chosen.

## Service and master steps
- Rows look exactly like on the home page (▾ next to the name, "+" on the right). Tap anywhere on a row selects it: "+" becomes a check, the row is highlighted, "Далі" becomes active. Only ▾ (44 touch zone) expands the description; then the other rows blur.
- Master step: the first card is "Будь-хто вільний" with "найшвидший запис". Each master shows her nearest free time ("найближчий: сьогодні 12:00"). Only masters who perform the service are listed. Per-master rating follows home.md (shown only when she has reviews). Until the nearest-free-time endpoint exists (see open items), masters are shown without a time.
- "Будь-хто вільний": the backend assigns the master when the booking is created (fewest bookings that day), so confirmation shows no name; the name appears only on "Ви записані".
- Service or master becomes unavailable on the time step: the calendar stays; under it a quiet text and a link: "Ніно не виконує обрану послугу." + "Обрати іншу майстриню", or "Ця послуга зараз недоступна." + "До всіх послуг".

## Time step
- Month calendar, weeks start on Monday, month arrows. No dots under days: a day with free time is dark and tappable, a day without is pale. Under the calendar only "Запис відкрито на N днів уперед.", where N is the salon's max_advance_days (never hardcoded); when N divides by 7 it is shown in weeks (e.g. "Запис відкрито на 2 тижні вперед.").
- Then the selected day as a heading ("Понеділок, 23 листопада") and time buttons (44) grouped "Ранок", "День", "Вечір".
- Times failed to load: inline text "Не вдалося завантажити доступні години." with "Спробувати ще раз" in the error colour and "почати спочатку" next to it; the calendar stays.

## Confirmation
- A card with one row per choice; each row has "Змінити", which opens that step, and "Готово" returns to confirmation.
- Contacts ("Ваші контакти"):
  - Guest: name, phone and email, all required, translucent fields (components.md). Errors: "Вкажіть імʼя.", "Перевірте номер телефону.", "Перевірте адресу пошти." Phone: "Увійти" next to the "Ваші контакти" title; desktop: login only in the header.
  - Logged-in customer with a linked customer record: "Запис на імʼя акаунта" with name and phone; "Змінити" opens the "Ваші контакти" window (phone: bottom sheet) to edit name and phone, saved to the profile. Email only through the profile, because a new email needs verification.
  - Logged-in customer with an unverified email: sees the guest form; under "Ваші контакти" a quiet grey line with an envelope icon "Підтвердіть пошту, щоб бронювати з акаунта."; "Увійти" hidden. Rare case (server answers email_not_verified after submit): no window; the site refetches, the account card turns into the guest form with the same line, the choices are kept, and a glass capsule "Спершу підтвердіть пошту" shows for a few seconds.
- "Нагадати про запис" and "Коментар для салону": no sheets or windows; each block expands downward inside the card (arrow turns down); only one block open at a time; the last option row has no bottom line. Reminder options: "За день" or "Не нагадувати"; "За день" is not offered when the visit is less than a day away. Comment: hint "Коментар побачить салон. До 300 символів." with "Зберегти" (accent, 14, 500) on the right; closing the block also saves.
- Price rows: price, deposit now, rest in the salon, free cancellation until … The main button is "Підтвердити запис", or "Перейти до оплати <сума> ₾" when the salon takes a deposit; under it "Натискаючи кнопку…".
- Send failed: the button label becomes "↻ Спробувати ще раз" (same size); a hidden role=alert "Не вдалося надіслати запис. Спробуйте ще раз."
- Slot taken and "Підтвердження: стало недоступно": windows as in components.md. The unavailable window: icon (person for the master, calendar with a cross for the service), "Ніно не виконує обрану послугу." / "Ця послуга зараз недоступна.", "Решту обраного ми збережемо." / "Ваші контакти ми збережемо.", one button "Обрати іншу майстриню" / "До всіх послуг".

## Payment ("Передоплата")
- Phone: title centred (no step header above). Desktop: common header without steps, content in a light card 520 centred, "‹ Назад" in the card above the title, no cross.
- Summary (service, master, when), sums (deposit now / at the visit), a small centred "Оплатити <сума> ₾" button (not full width), the note "Оплата відбувається на захищеній сторінці банку. Салон не бачить даних вашої картки."
- Hold line under the button, always in the error colour, 13: "Тримаємо цей час для вас до 14:35"; in the last 5 minutes the same place shows a countdown, 14: "Залишилось 04:59, щоб оплатити". The slot is held 15 minutes.
- Failed to open payment: the button label becomes "↻ Спробувати ще раз" (same width); the hold line place shows "Не вдалося відкрити оплату. Спробуйте ще раз."; nothing shifts.
- A guest reaches payment right after booking and from the emails "Оплатити передоплату" / "Оплата не пройшла"; a logged-in customer pays from "Мої записи".
- Leaving the payment page: nothing extra for now (slot held 15 minutes, email "Запис створено" with "Оплатити", the booking in "Мої записи" with "Передоплата" and "Оплатити"; after 15 minutes "Час бронювання минув"). Later (after the pilot): an on-site reminder such as "У вас є неоплачений запис · Оплатити" with a countdown.

## After the bank (shared by guests and logged-in customers)
State pages / state windows (components.md):
- "Перевіряємо оплату…"
- "Запис підтверджено": details (service, master, time) and "Деталі ми надіслали на вашу пошту."; "Переглянути запис" is a link. Opening a payment link after paying shows this same screen.
- "Оплата не пройшла": button to try again.
- "Час бронювання минув": "Оплата не надійшла протягом 15 хвилин, тому цей час більше не закріплений за вами." + "Обрати новий час".
- "Бронювання недоступне": "Його скасовано або час уже минув. Ви можете записатися знову."

## "Ви записані"
- Circle 92 with a check (accent), title, booking details, "Додати в календар" (large outline). Text: logged in "Запис можна переглянути в розділі «Мої записи»."; guest "Деталі запису ми надіслали на вашу пошту."
- Guest: an offer to create an account ("Створіть акаунт з поштою <email>, і цей запис зʼявиться в розділі «Мої записи»."). Desktop: content in a light card 520 centred; under the card, 40 below, "Хочете бачити всі записи в одному місці? Створити акаунт".

## Guest booking page "Ваш запис"
- Only for guest bookings and only from emails: emails of a booking made from an account lead to «Мої записи»; emails of a guest booking lead to the guest page. An unpaid guest booking opens only the payment page, so there is no "Очікує оплати" state here.
- Phone: page with the salon name top left. Desktop: a 420 window over the home page (height by content, at least 560), cross top right; on payment also a back arrow to the booking; screens switch inside the same window.
- Booking details in a card like "Деталі запису" in "Мої записи" (first row "Послуга"); status chip (components.md).
- Short states as a compact centred capsule sized to the text: "Дякуємо за візит!", "Запис скасовано." (cancelled by the guest), "Цей запис уже минув." (past or no-show). Full width only: "На жаль, нам довелося скасувати цей запис. Передоплату повернемо повністю."
- Cancel through our window "Скасувати бронювання?" (texts depend on the refund deadline), never window.confirm. Cancel failed: "Скасувати запис" becomes "↻ Спробувати ще раз" in the same place (retry without the confirmation window again) and a glass capsule "Не вдалося скасувати запис" shows for a few seconds above the window / title.
- After a visit: "Записатися знову" (medium outline) after any past visit; "Залишити відгук" (medium outline) next to it only for a completed booking without a review. After a review the page shows "Ваш відгук: «…»" with the stars instead of "Залишити відгук".
- At the bottom: "Потрібно перенести запис? Звʼяжіться з нами" with the salon's enabled contact buttons (as on the home page).
- A confirmed booking whose time has passed must not be cancellable (frontend and backend).
