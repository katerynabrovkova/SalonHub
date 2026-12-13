# Components

Shared building blocks. Sizes are phone / desktop where they differ. All values come from foundations.md tokens.

## Elevation and glass tokens
The mockups contain many near-identical shadows and glass mixes; code uses only these named levels:
- shadow-soft: 0 2px 10px rgba(59,42,32,.07) (cards that need a lift, e.g. "Відповідь салону", summary cards)
- shadow-float: 0 8px 24px rgba(0,0,0,.12) (floating round buttons, capsule messages, chat error cards)
- shadow-menu: 0 12px 32px rgba(59,42,32,.16) (dropdowns: language, account, filters)
- shadow-window: 0 24px 60px rgba(40,20,14,.28) (windows and sheets, "deep" shadow, no border)
- glass-window: bg 88%, blur 14px (windows, sheets)
- glass-float: bg 72%, blur 22px, saturate 1.3, 1px border in the palette's raised colour at 60%, in both themes (capsules, floating buttons, offline plate, chat)
- field: fill color-mix(ink 6%, bg), the same formula in both themes; no border, no shadow (Fields below)
- overlay: rgba(30,22,18,.25) with backdrop blur 6px, the same in both themes (foundations.md § Glass and overlays)
In the dark theme shadow-soft and shadow-menu use rgba(241,231,218) at exactly 0.45 of the light opacity: shadow-soft .0315, shadow-menu .072; shadow-window (rgb(40,20,14)) and shadow-float (pure black) stay as recorded in both themes (see foundations.md).
In the dark theme windows and bottom sheets also get a light top edge and a soft light glow, added to shadow-window (decided 03.12.2026): edge inset 0 1px 0 rgba(241,231,218,.24) plus inset 0 0 0 1px rgba(241,231,218,.07); glow 0 0 44px 2px rgba(241,231,218,.11). Their glass-window surface and the overlay stay as recorded; the light theme has neither.

## Buttons
Size depends on role, not on the page. Touch target is at least 44 everywhere.
- Large: height 50, text 16. Main action of a page, form or bottom sheet. Full width on pages and in bottom sheets; in large desktop windows also full width.
- Medium: height 44, text 15, width by text, centred. The single action in a small window; actions inside cards and rows ("Маршрут", "У календар", "Написати", "Показати ще", "Записатися знову", "Записатися до …"). "Записатися знову" is a medium outline button in cards and on the guest page after a visit; it is a large filled button only on state screens where it is the main action.
- Small: height 36 (touch target 44), text 14. Time slots, categories, filters, language, chat suggestion chips. Exception: time buttons in the booking step and in the "<time> уже зайняли" window are 44.
- Filled and outline buttons use the same three sizes. Filled = accent background; text in the palette's bg in light themes, the palette's ink in dark themes (foundations.md). Destructive confirm ("Видалити") is filled accent, not red.
- Shape follows the salon setting (fully round by default, or 14).
- On error a button changes only its label (and a small icon), never its size or style.
- Text actions: an action equal in weight to the main button ("Скасувати запис", "Вийти з акаунта", "Деталі ›", "Обрати іншу майстриню", "Усі відгуки", "Інший день або час") is 15. A helper link next to a field or form ("Забули пароль?", "Надіслати ще раз", "Вказали не ту адресу? Змінити", "Змінити") is 13, accent. A link inside a sentence takes the sentence size. "Читати далі" is accent 13, no underline. "Спробувати ще раз" is error colour, no underline. Exception: actions in chat error cards (including "Спробувати ще раз") are accent and underlined (assistant.md).

## Fields
- The same field everywhere, on pages and in windows: the field fill (color-mix(ink 6%, bg), the same formula in light and dark), no border, no shadow, no backdrop blur. Height 50, the control radius (14), text 16. The focus state is designed with the field components in Stage 20.
- Label above the field, 13, with 8 to the field.
- Every field that can fail has a reserved line underneath so nothing shifts. The field itself does not change on error (no red border or fill). The hint line under the field (e.g. "Щонайменше 8 символів.") turns into the error text in the error colour, weight 500; nothing shifts. (decided 16.11.2026)
- Exception: the service search line keeps its own simpler style (thin border, own "Очистити" cross instead of the browser one; hide the browser's search cross).
- Exception: the chat input is a glass field with radius 14 (never fully round and never following the button shape; decided 22.11.2026), with the send button inside (not the thin-border style); it grows up to 5 lines, then scrolls (assistant.md).
- Every input closes the keyboard easily: Enter / "Пошук" / the keyboard check either closes it or moves to the next field; scrolling a search result list also closes it. Never rely on "tap an empty area".
- A button inside a field (clear cross, show-password eye) must not be inside the <label>.

## Windows and sheets
Overlay behind all of them: see foundations.md (25% + blur 6). Tapping the overlay closes; Esc closes; screen readers get a hidden "Закрити" button.
Phone:
- Small window (question, or window with one field): slightly above the middle, so it stays centred in the visible area above the keyboard; 16 from screen edges; glass-window; radius 22; shadow-window. Close cross top right (no "Скасувати" / "Закрити" buttons). Icon above the title without a circle (red for "Видалити"); title Golos 500, 22, centred, short rule under it; explanation 14; fields as above; one medium button 44/15 by text, centred.
- Bottom sheet ("Звʼязатися", contacts, "Деталі запису", "Ваші контакти", filters, reminder): sticks to the bottom; glass-window; radius 26 on top corners; shadow-window; drag handle; title Golos 22 centred with an icon and a full-width line under it; closes by swipe down or overlay tap, no cross. Exceptions: in "Деталі запису" the service name is the heading font; filters have two buttons side by side. Buttons in sheets are full width.
- No cross: the slot-taken window "<time> уже зайняли" and "Увійдіть знову" (desktop only, see below).
- Slot-taken window "<time> уже зайняли" (booking step 4): the three nearest free times on the same day as time buttons (44); a tap sets the new time and the customer stays on step 4. Below them the text action "Інший день або час" (opens step 3 with the taken time crossed out).
- Session loss: no window on the phone. The login page shows a glass capsule "Сесія закінчилася. Увійдіть знову" that stays until the user starts typing.
Desktop:
- All windows exactly centred horizontally and vertically (the phone "above the middle" does not apply).
- Widths: small windows 400 (questions and one-field windows: "Скасувати бронювання?", "Вийти?", "Змінити імʼя", "Змінити телефон", "Залишити відгук", "Ваші контакти" (editing name and phone), "Спершу скасуйте записи", "Видалити акаунт?", "Увійдіть знову", "<time> уже зайняли", "Підтвердження: стало недоступно"); large windows 420 (login, registration, profile sub-pages, the guest booking page "Ваш запис" opened from the email (a window over the home page), state windows, "Деталі запису"); master window 720. Height by content; large windows at least 560 except "Деталі запису". If content is taller than the screen the window scrolls inside.
- "Підтвердження: стало недоступно" is shown at step 4 when the booking API answers that the specialist does not perform the service or the service is inactive; the flow is described in booking.md.
- Session loss: login is a window over the site, not a separate page. A small window "Увійдіть знову" (no cross) opens over the current page; its "Увійти" opens the login window.
- Small window: title 22, explanation 14, labels 13, button 44/15 by text. Large window: title 32, button 50/16 full width, text action 15.
- What is a bottom sheet on the phone ("Деталі запису", "Ваші контакти", "Звʼязатися") has all four corners 22 on desktop.
- "Звʼязатися" and the chat are small panels bottom right without overlay; they never open at the same time.
- While a window is open the floating "Записатися" is hidden.

## Capsule messages
- Glass-float capsule, centred, width by text. Short ones disappear by themselves or on tap.
- Phone: 16 from the top of the screen. Desktop: centred 16 under the header line (88 from the top), also when a window is open (the guest-window capsule sits above the window, not inside it).
- "Немає інтернету" is a state, not a short message: glass plate with a Wi-Fi-with-slash icon (20) and "Немає інтернету. Оновимо сторінку, щойно звʼязок повернеться." (16) on one line, padding 12 / 16; it stays until the connection returns. Desktop: 12 under the header, or 24 from the top when a window is open.
- When the connection returns, the page re-fetches its data; it does not do a full reload, so nothing the user typed is lost.
- Errors and messages never shift page content.

## Status chips and success marks
- Booking status chip, same everywhere (guest page, "Мої записи", cards, details): capsule without border, text 12 regular, background 14% of the status colour on the page bg, padding 4 / 8. Colours: "Скасовано" error, "Завершено" success, "Пропущено", "Минув", "Термін минув" muted. There is no "Очікує оплати" chip; an unpaid booking shows an accent line "Передоплата: …".
- Big 92 circles on state pages are accent-tinted. Small success marks ("Збережено", "Пароль змінено", "Адресу пошти змінено") are success green. Selection checks (chosen service, master, time) are accent.

## Cards and banners
- Card: card background, radius 18, padding 16, no border.
- Review card (same on the home page and "Усі відгуки"): circle with initial in an accent tint; name 15 and stars on the right in one line; "процедура · майстриня · дата" 12 muted; text. On the home page the card is 280 wide, scrolls sideways, text clamped to 4 lines with "Читати далі". Salon reply block, after v1 (designed; shown only when a reply exists): radius 14, background 9% of ink on bg, shadow-soft, padding 12, label "Відповідь салону" 12 muted, text 13.
- Chat error cards: glass as other chat cards, shadow-float, and the content seen through the glass slightly darkened (backdrop brightness .93); same on phone, desktop and dark theme.
- Banner "Підтвердіть пошту" in "Мої записи": desktop 560 wide, centred under the title, padding 12 / 16.

## State pages and state windows
One template for all states (link invalid, payment failed, check your email, confirmed, etc.):
- Phone page: salon name with back arrow on top; circle 92 with a 42 icon (line 2.8); title 32 (if it does not fit in two lines, 24); text; button at the bottom.
- Desktop: a 420 × 560 window, circle 92 with a 42 icon at 64 from the top, title 32 at 176, full-width button at the bottom. The 64 and 176 positions are fixed constants of this 420 × 560 state window, not spacing tokens. Windows with a link instead of a button ("Адресу пошти змінено", "Акаунт видалено", "Запис підтверджено", "Вже оплачено") keep the link.
- Small windows (like "<time> уже зайняли") use a smaller icon; they are not state pages.

## Loading skeletons
- Show a skeleton only if loading takes longer than about 0.3 s, so fast loads do not flash grey.
- Show for real everything that does not depend on loaded data: header with logo, menu and language, page titles, step label and step bar, static labels ("Ваш запис" labels, "Ще не обрано"), the "Записатися" and "Далі" buttons, the calendar (month, weekdays, numbers).
- Grey only what is loading (services, masters, times, free days, bookings, address, rating): bars exactly as wide as the text they replace, colour color-mix(accent 13%, bg), soft blinking.
- The assistant button and desktop "Звʼязатися" appear only after loading, with a soft fade-in. On the phone the "Звʼязатися" button in the bottom bar stays real, otherwise "Записатися" would jump in width.
- Skeletons repeat the real page layout exactly. Build them from a few shared grey blocks (text line, service row, master card, booking card); no separate design per page. Pages without loaded data (privacy, 404, pause) need no skeleton.
