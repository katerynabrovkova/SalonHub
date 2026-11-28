# Service pages, demo and emails

Sizes phone / desktop where they differ; everything else from foundations.md and components.md. These pages use the top tint unless stated otherwise. Big illustrations: line 2.8, round caps, accent colour; they move once on open and appear finished with reduced motion.

## 404 ("Видихніть")
- Two powder circles "breathe" in an 8 s cycle with the labels "Вдих" / "Видих" (22); circles 230 / 345.
- Title "Видихніть." (28 / 40), text "Такої сторінки в нас немає. Але ми точно знаємо, де вам буде добре." (14); one button "На головну" (50/16), appears after the first breath (immediately with reduced motion); small "Помилка 404" at the bottom of the screen. The block sits a little above the middle (check on a real iPhone).
- Top: only the salon name in its usual place; no menu, language, account, floating "Записатися" or round buttons. The server returns 404.

## Salon paused
- Replaces the home page; the server returns 503. Page on the background, no card. Coffee cup on a saucer without a circle, 92, steam rises and fades in turns.
- Title "Ми тимчасово не приймаємо записи онлайн" (24 on the phone because 32 does not fit in two lines / 40), text "Але ми на звʼязку: напишіть або зателефонуйте, і ми підберемо зручний час.", round contact buttons in a row (only the methods the salon enabled), address and hours. All of this as one block a little above the middle; a line and "Уже маєте запис? Переглянути чи скасувати його можна в листі або в «Мої записи»." («Мої записи» links to login) at the bottom of the screen. Salon name on top in the usual place and size.
- While paused: email links, the guest booking page, login, password reset, "Мої записи" and profile keep working. In "Мої записи" bookings are visible and can be cancelled; "Записатися" and "Записатися знову" are hidden and replaced by a quiet line "Онлайн-запис тимчасово недоступний" with the contact methods. The assistant is off.
- Dark theme: the cup is the accent text colour.

## "Такого салону немає"
- Top left "SalonHub" instead of the salon logo (14, Golos 500, muted / 18). Compass with a spinning needle, 132 / 198 (letters are part of the drawing).
- Title "Такого салону немає" (32 / 40), text "Здається, адреса привела не туди. Перевірте, чи немає в ній помилки." (14). No button, nothing at the bottom. Its own top glow instead of the usual tint.

## "Сайт не відповідає"
- Cloud with a cross, no circle, 92. Title "Щось пішло не так" (28, one line / 40), text "Спробуйте ще раз за хвилину." (14 / 16).
- With contacts: round contact buttons 44 (only if the contacts are already on the page; never fetched for this screen). Without contacts the salon name is hidden but its place is kept.
- Buttons "Спробувати ще раз" (phone: narrow; desktop 50/16) and the link "На головну" (16). Block a little above the middle; the two variants are not aligned with each other. Accent glow on top instead of the usual tint. Phone card radius 26 is a named exception of this page.

## No connection and failed blocks
- "Немає інтернету": the plate in components.md, everywhere the same (also on login and for the email banner); no red "could not connect" texts.
- A block that failed to load (e.g. available times): inline quiet text in place of the block and "Спробувати ще раз" in the error colour; the rest of the page stays.

## Privacy policy
- One policy per salon (a template filled with the salon's data): the salon is the controller, SalonHub the processor. The text is written with a lawyer; the mockup text is a placeholder.
- Phone: title centred with a rule and "Оновлено …" (13); sections collapse (number and title, ▾); normal text size; round "Нагору" button bottom centre; at the end a card "Залишилися питання про дані?" with "Написати".
- Desktop: full header with the menu (no item highlighted); title 40 centred with a rule, "Оновлено …" 13; grid 220 / 640 / 220: "Зміст" on the left (sticky, current section highlighted, click scrolls smoothly), all text in the middle (section titles 18, text 16, accent numbers); "Залишилися питання про дані?" with "Написати" centred below the text. No "Записатися", round buttons or "Нагору".
- Linked from booking, registration and the home footer ("Політика конфіденційності" above "Сайт зроблено на SalonHub").
- The policy must mention the booking comment (seen only by the salon, never by the assistant).

## Demo salon
- The same site plus a glass plate "ⓘ Це демо-сайт салону · Про SalonHub →" on every page: phone text 12, always on top while scrolling; desktop text 16, icon 20, one line, centred 12 under the header, over the photo on the home page; on other pages content starts 24 below the plate; it fades out when scrolling down and returns when scrolling up or near the top. "Про SalonHub" opens the marketing site.
- Client accounts are off in the demo: no "Увійти" or "Мої записи" in the menu or on the booking step.
- Last booking step: the real "Підтвердити запис" button with the line "ⓘ Це демо: запис не створиться" (13) above it; phone header as in booking (arrow, "Крок 3 з 3", cross), title 32, a "демо" tag right of the title.
- Result: like a real confirmation (check, booking details) but the title "Так виглядатиме підтвердження" (40 on desktop) and "Це демо, тому запис не створено і лист не надіслано. У справжньому салоні клієнтка отримала б лист із підтвердженням."; no "Додати в календар"; buttons "Хочу такий сайт" (filled, marketing site) and "На сторінку салону" (link).

## Emails to customers
- No header; a cream card on a light background; headings in the heading font (Gmail falls back to a serif); booking details in a tinted card; accent button full width; salon contacts in the footer. Load the fonts for Apple Mail.
- Texts come from the code, with these changes: "Переглянути запис" button in "Запис підтверджено" and in the reminder (was "Переглянути або скасувати запис:"); "Оплатити" in "Запис створено" and "Оплата не пройшла"; "Записатися знову" in the deposit refund email; "Майстер:" becomes "Майстриня:" (or "Майстер:", per the salon setting); remove "Оплатити передоплату можна в особистому кабінеті:".
- Guest and account emails look the same; only the button link differs. For an account booking "Оплатити" goes to the cabinet pay address ("оплатити запис №…"), which opens the bank payment directly (login first if needed; if the booking can no longer be paid or the bank does not respond, the same screens as in "Мої записи").
- Review request "Як пройшов ваш візит у <салон>?": greeting by name, "Дякуємо, що завітали до нас:", visit card, "Будемо вдячні за ваш відгук. Він допоможе іншим клієнткам обрати майстриню, а нам ставати кращими.", "Оцініть візит" and five star links (the review page opens with that rating preselected; saved only after "Надіслати"). Guests land on their booking page, account bookings in "Мої записи".
- Pilot without deposit: "Запис створено", "Оплата не пройшла", "Запис не підтверджено" and the refund email are not sent; "Запис підтверджено" has no "Передоплата" line, "Оплата при візиті" shows the full price, and instead of the 24-hour sentence: "Якщо плани зміняться, будь ласка, скасуйте запис, щоб цей час могла зайняти інша клієнтка."

## Account emails
- Same look; "Вітаємо!" without a name; no card; footer with the salon name only; link validity in small text under the button.
- Buttons: "Підтвердити пошту", "Задати новий пароль", "Відновити доступ", "Підтвердити адресу"; the email to the old address on email change gets a new button "Змінити пароль" (the profile's change-password page, through login if needed). Check the email-change texts against the code.
