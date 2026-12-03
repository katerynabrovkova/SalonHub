# AI assistant

Sizes phone / desktop where they differ; everything else from foundations.md and components.md. Error, greeting and limit texts come from the code (Stage 17) except the changes listed in this file.

## Where it appears
- Home, "Усі послуги", "Майстрині", "Роботи", "Відгуки" and all booking steps except payment. Not on login, registration, "Мої записи", profile, service pages (404, pause, salon not found, server down). Off while the salon is paused.
- Master pages: the widget stays on the master page (`/specialists/<id>`), as recorded in Stage 17. "Роботи" joins the allowlist when the gallery page is built.
- Under open menus and windows the button goes under the overlay.

## Button
- Phone: a glass tab 28 × 84 at the right edge, a little below the middle, with a star icon (the chat bubble icon belongs to "Звʼязатися"). A soft "glow" movement and a deep shadow so it is noticed.
- Desktop: a round glass-float button bottom right, next to "Звʼязатися"; the same star icon.
- Dark theme: on the phone the tab stays light glass with the accent glow, glow softened to accent 28%; on desktop the assistant and "Звʼязатися" are both dark glass (site background 72% + a thin light border), icon in the light accent, glow accent 28% (decided 28.11.2026).
- With reduced motion there is no glow movement.

## Hint bubble (phone)
- "Я тут, якщо є питання" above the tab, with a messenger-style tail; tapping the text opens the chat, the cross closes it.
- Appears 5 seconds after the site opens. After the cross it does not show again until the end of the visit; on a new visit it shows again. Once the customer has opened the assistant, it never shows again. "Dismissed this visit" is kept in sessionStorage, "ever opened" in localStorage.
- Dark theme: the bubble and its tail are dark.
- Desktop: the hint bubble is not designed yet; ask before implementing.

## Chat window
- Phone: a glass bottom sheet (86% of the height) with a light accent glow; closes by swiping down or tapping the overlay; no visible "Згорнути" button (a hidden one for screen readers stays).
- Desktop: a small window bottom right 340 × 460 over the page, no overlay; a full side panel 440 that pushes the page (Stage 17). Header buttons "розгорнути" and "згорнути". The chat and "Звʼязатися" never open at the same time; the floating "Записатися" stays visible.
- Header: star icon without fill next to the title "Асистентка <full salon name>"; no "AI" badge; on the right an ⓘ icon whose popover says "Вам відповідає штучний інтелект. Він знає лише те, що салон розмістив на сайті: послуги, ціни, вільний час, контакти і відповіді на часті питання." with the link "Як ми обробляємо дані" (the only privacy link in the chat).
- Without a salon name, the header and the greeting use plain "Асистентка", as docs/DECISIONS.md records.
- No "ШІ може помилятися. Перевіряйте важливу інформацію." line. The greeting says it is AI: "Вітаю! Я AI-асистентка салону <назва>. …" (before the pilot: ask the lawyer whether this disclosure is enough).

## Messages
- Assistant replies without a bubble; customer messages in an accent bubble with a tail.
- While the assistant is writing: pulsing dots until the first status and for an unknown step (with the hidden "Асистентка пише…" for screen readers), as recorded in Stage 17; once a known status arrives, a status line as text with a shimmer replaces them (e.g. "Перевіряю вільний час…"); static with reduced motion.
- Offer card (service with time): glass without an extra background; price to the right of the name; times grouped by day (the date once, under it outline time buttons, no calendar icon); under them the link "Інший день або час".
- The offer-card logic stays as recorded in Stage 17; only the look changes: 1 slot is one "Записатися на …" button, 0 slots only "Обрати час", 2-3 slots are time buttons grouped by day, and the deposit lines stay.
- "Попередня розмова завершилась": a thin line with the text in the middle.
- A "↓" glass circle centred above the input, only when there is more conversation below.
- Input: a glass field with radius 14 (never fully round and never following the button shape; decided 22.11.2026) with the round send button inside, placeholder "Напишіть питання"; grows up to 5 lines, then scrolls. Send button: accent circle; when sending is not possible (empty or not allowed) pale but visible on glass (accent 30% on white).

## Errors in the chat
- Glass card without an icon, shadow-float, the content behind slightly darkened (components.md); the same on phone, desktop and dark theme.
- Actions are accent underlined text without a background ("Повторити" with an arrow, "Записатись самостійно"), so they never look like the customer's accent bubble. Which actions each state has follows the Stage 17 code.
- History failed to load: the same card with only "Спробувати ще раз" (no "Записатись самостійно"); the greeting and frequent questions are hidden.
- Blocked customer: a card with the Stage 17 text and only "Записатись самостійно".
- No connection: "Не вдалося отримати відповідь. Перевірте підключення до інтернету." (and the page-level offline plate, components.md).
- The limit text is in the feminine form, as in the code.
