# Home page and "All ..." pages

Sizes are phone / desktop where they differ; everything else comes from foundations.md and components.md.

## Header
Phone:
- Sticky light bar: salon name (logo 20) on the left; language button (globe + language code, small outline button) and menu button (round outline 40) on the right. The language is only in the header, not in the menu.
- Menu: drawer from the right (82% width, glass-window, radius 26 on the left corners, page behind blurred). Large full-width rows: Послуги, Майстрині, Роботи, Відгуки, Контакти, Мої записи; booking button also in the menu. Rows other than "Контакти" open their pages ("Послуги" opens "Усі послуги"), they do not only scroll the home page. "Контакти" scrolls the home page to the contacts block. The menu item is "Майстрині" on phone and desktop (not "Майстри").
- Languages are labelled in their own language (e.g. "ქართ", not "грузинська").
Desktop:
- Same header on every page except booking: logo left (24), menu centred (Головна, Послуги, Майстрині, Роботи, Відгуки, Контакти), on the right a divider line, language (code only, e.g. "UK") and account icon. Height 72, page width 1440, side padding 32, gaps 32. No "Записатися" in the header.
- Current section in accent with an underline; hover turns a menu item accent.
- "Контакти" scrolls the home page to the contacts block (no separate page); "Головна" and the logo go to the top of the home page; other items open their pages.
- Language and account menus: light dropdown under the icon (shadow-menu), cross on the right at the level of the first item, closes on outside click. Account for a guest: "Увійти", "Зареєструватися"; logged in: "Мої записи", "Профіль", "Вийти".
- On booking pages the header centre shows the steps instead of the menu; logo, language and account stay in exactly the same places.
- Use scrollbar-gutter: stable so the right side does not jump when a scrollbar appears.

## Bottom actions
Phone: a bottom bar with "Записатися" (large filled, flexible width) and a round outline "Звʼязатися" button (50, chat-bubble icon with three dots). Desktop: "Записатися" floats at the bottom centre, a bit wider than usual (side padding 40, a component constant of this button), always visible, also when chat or "Звʼязатися" are open, hidden while a window is open; bottom right two glass-float round buttons, "Звʼязатися" and the assistant. The page has bottom space for the floating button so it never covers the footer.
"Звʼязатися" shows only the contact methods the salon enabled. If only one method is enabled, the button acts directly (calls or opens the messenger) and shows that method's icon. Use the official messenger icons.

## Home page
Block order follows the customer's questions: services (what and how much), masters (who), works (how it looks), reviews (can I trust it), contacts (where).
First screen:
- Phone: interior photo in a rounded frame (radius 22, 8 from the screen edges, 440 high) with a soft accent tint (soft-light); at the bottom of the photo a glass card with rating, address and opening hours with icons.
- Desktop: photo 520 high, under it one line with rating, address and hours. No big hero block.
- The cover photo and the salon headline are both optional, and the page must look complete in all four combinations; how it looks without a cover is decided in Stage 20 (see the open items register in docs/DECISIONS.md).
- Salon headline (optional, written by the salon, up to 60 characters, translated like other salon content), placement is a salon setting: A, first line in the glass card (default), or B, large heading font on the photo above the card. Desktop placement of the headline is not designed yet: ask before implementing.
Services:
- Category switcher: a capsule when there are up to 4 categories, dark pills when there are 5 or more. Desktop: categories as a list on the left (220), services in 2 columns.
- Row: name, duration with a clock icon, price on the right as text, small "+" (light fill, no border, 44 touch target) that starts booking for this service. Tapping the row expands the description (▾) and shows "Найближчий вільний час: …" with time buttons (the backend computes this only for the opened service). Until the backend endpoint for it exists (see docs/DECISIONS.md, open items), the expanded row shows only the booking button.
- Phone: when a row is expanded, other rows blur. Desktop: on hover the other rows dim (only on devices with a mouse: @media (hover: hover) and (pointer: fine)).
- Link to all services: phone "Усі послуги: <категорія>" under the block; desktop "Усі послуги" to the right of the title. Both open "Усі послуги" on the current category.
Masters:
- Phone: rows with a round photo, name, role, rating; tap expands: "про себе" (first person), 3 works, one recent review, "Усі роботи", "Усі відгуки"; "+" on the right books with this master. Parts without data are not shown. Link "Усі майстрині (N)".
- Desktop: 4 per row, no card background, round photo or silhouette centred, name, role, rating, no booking button. The whole card is clickable (pointer cursor; on hover the other cards fade). Click opens the master window (720, centred): photo, name, role, rating, about, works, a review, "Записатися до …".
- No free time and no "Будь-хто вільний" on the home page (that choice is in booking step 2).
- No photo: beige circle with a person silhouette.
Works:
- 6 works (phone grid of 3, desktop grid of 6), no filters or captions; the salon marks up to 6 works for the home page, otherwise the 6 newest are shown. "до / після" tag (10 on the phone home page).
- Tap opens the full-screen viewer (dark background): before/after slider when there is a "before" photo, caption "послуга · майстриня" (only the service when the photo's master is inactive or not set), and "Записатися на цю послугу" (books this service with this master; without a preselected master when she is inactive or not set; hidden if the service is disabled). Opened from a master, the viewer pages only through her works ("1 з 3 · роботи: Ніно").
Reviews:
- Rating 4,9 (40) with stars and count on top; review cards (see components.md), newest first, the salon cannot hide a review. Salon reply: after v1 (designed; shown only when a reply exists). Phone: cards 280 wide scrolling sideways. Link "Усі відгуки (N)".
Contacts ("Як нас знайти"):
- Small map with "Відкрити в картах" (opens a small choice of Google Maps / Apple Maps showing the salon's place; Apple Maps is hidden on Android; if the platform cannot be detected, both are shown), address with "Копіювати", how-to-find hint, opening hours for the whole week with "Відкрито зараз".
Footer: "Сайт зроблено на SalonHub" on every salon site; the salon cannot turn it off.

## "Усі послуги"
- Title centred with a short rule. All services in one list with category headings; rows as on the home page.
- Phone: category capsule or pills stick to the top while scrolling, highlight the current section and jump to it on tap; search under the categories (scrolls away, categories stay). Desktop: search centred under the title (420); categories on the left (220, sticky), all categories in a row on the right; clicking a category scrolls to it; while searching no category is highlighted.
- Search field: thin border, own "Очистити" cross shown only when text is entered. Nothing found: "На жаль, такої послуги у нас немає."

## "Майстрині"
- Phone: cards by two with photo, name, role, rating; no filter, no works in the list. Tap opens the master page: photo, name, role, rating, about, her services with "+", works, a recent review, "Усі відгуки", "Записатися до …" at the bottom.
- Desktop: title centred with a rule; all masters in one row, cards as on the home page; click opens the same master window as on the home page.

## "Роботи"
- Phone: grid by two with caption "послуга · майстриня" (only the service when the master is inactive or not set) and "до / після" (12); filters as two outline capsules "Усі послуги ▾" (lists categories) and "Усі майстрині ▾", the choice opens a small glass window under its button with the works behind blurred; filters scroll with the page.
- Desktop: filters on the left (220): they expand in place inside the same frame (selected value on top, other options below, transparent background, the next filter moves down, no blur); works 4 per row with "до / після" and the same caption.
- "Усі роботи" from a master opens the page filtered to her.

## "Відгуки"
- Big 4,9 with stars centred under the title. Filters "Усі майстрині ▾" and "Найновіші ▾" (sorting: найновіші, найвища оцінка, найнижча оцінка; no star filter). Phone: capsules with a window under the button; desktop: on the left (220), expanding in place like on "Роботи", reviews in one centred column 560.
- Long text clamped with "Читати далі"; salon reply: after v1 (designed; shown only when a reply exists); "Показати ще" (desktop: 6 at a time).
- At the bottom under a thin line: "Відгук можна залишити після візиту в розділі «Мої записи»." where «Мої записи» is a link.
- "Усі відгуки" from a master opens the page filtered to her.

## New salon and hidden blocks
- The salon can hide "Майстрині", "Роботи", "Відгуки"; a hidden block also removes its menu item (header and footer).
- While there are no works or reviews, the block is either hidden (default) or shows a caption card: block title as usual, under it a card (card background, icon circle 40 / 44, text 14 / 16 muted): "Скоро тут зʼявляться роботи наших майстринь." and "Відгуків ще немає. Вони зʼявляються після візиту." Desktop card max width 560.
- With captions the menu items stay, and the "Роботи" and "Відгуки" pages show their title and the same caption card centred, without filters or lists.
- While the salon has no reviews, the rating line on the home page is not shown.
- Per master: rating, review quote and works are shown only for a master who has at least one review / work; otherwise only name, role and about. This applies to home cards, the master window or page, and booking.

## Hover (desktop, mouse devices only)
- "Усі …" links have a thin underline that slides away to the left on hover while the text turns accent.
- Main filled buttons lift slightly.
- In lists, the other rows dim.
