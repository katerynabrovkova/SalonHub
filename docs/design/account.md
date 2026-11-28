# Login, registration, "Мої записи" and profile

Sizes phone / desktop where they differ; everything else from foundations.md and components.md.

## Form pages (phone)
Login, registration, forgot and new password, change password, change email, delete account and profile share one template:
- Top tint background; only a back arrow at the top (always in the same place); title at 56 from the top (arrow row 48 + 8), side padding 16; content flows top-down, never vertically centred.
- Title in the heading font, centred, a thin rule under it.
- Field rhythm: label 13 with 8 to the field, field 50, a reserved line for hint or error, 24 between fields, 24 from the block above to the first field, 24 from the last hint to the main button or the text above it.
- Main button: large filled, full width. Password fields have a show/hide eye (outside the <label>).

## Login and registration
- Login from the menu: title "Мої записи", subtitle "Ваші записи завжди під рукою."; login from booking: title "Вхід", subtitle "Після входу повернемось до запису. Усе, що ви обрали, збережеться."
- "Забули пароль?" under the password field on the right (helper link 13, accent). At the bottom: "Ще немає акаунта? Зареєструватися".
- Registration has no "repeat password" field.
- Errors: wrong credentials "Неправильний email або пароль."; too many attempts "Забагато спроб. Спробуйте пізніше." No connection: the offline plate (components.md), no red "could not connect" texts.
- "Перевірте пошту" (after registration and "Забули пароль?"): a state page (salon name with back arrow, circle 92 with an envelope that jumps once, title), then the address with "Змінити", an outline "Надіслати ще раз" and a hint about the spam folder. After resending only the button changes, to "Лист надіслано."
- New password: the line "Після зміни пароля ми вийдемо з акаунта на всіх пристроях" under the button on the phone, under the title on desktop.
Desktop:
- Login and registration are a 420 window over the site, exactly centred, overlay behind. All screens inside have the same minimum height (560), so switching does not jump; only registration is taller and starts a little higher. Same screens as on the phone, without the salon name.
- Login and registration show only the cross (the arrow row stays empty so spacing is the same); other screens have a back arrow (one step back) and the cross (closes everything). Clicking outside closes.
- Windows with fields: title and explanation on top, field and button at the bottom.

## Screens opened from emails
- Phone: separate small state pages (no automatic redirects: email links are often opened in another browser or device where the user is not logged in). Desktop: the same screens inside the 420 window over the home page, without a back arrow.
- "Пошту підтверджено": same template as "Посилання застаріло".
- "Посилання застаріло" (new password or email verification): for the new-password link an Email field and "Надіслати нове посилання".
- Email change confirmed: "Адресу пошти змінено." "Для входу використовуйте нову адресу." with "Перейти до профілю".
- Email change link invalid: "Посилання недійсне" with "Надішліть запит ще раз у профілі." and "Перейти до профілю".
- New address already taken: envelope with a cross, "Цю адресу не можна використати" (no full stop), "Ваша пошта лишилася без змін.", button "Вказати іншу адресу" (opens an empty change-email form). Do not explain why the address is unavailable.
- State icons draw / move once on open; with reduced motion they appear finished.

## "Мої записи"
- Phone: page with title "Мої записи". Desktop: page 920 wide, title centred; cards two per row, equal height in a row; the floating "Записатися" as on the home page.
- Sections "Найближчі" (nearest first) and "Минулі" (newest first, 3 at a time with "Показати ще"). The first upcoming card is marked "Наступний візит" with "через N днів".
- Card: date block (weekday, day, month), service, time and master, the money line ("Оплата при візиті: 64 ₾", "Передоплата: 36 ₾" in accent when unpaid, "Повернено: 18 ₾" / "Повернення обробляється"), status chip for past ones ("Завершено", "Скасовано", "Пропущено", "Минув", "Термін минув"). Past cards have "Записатися знову"; a completed booking without a review also has "Залишити відгук" next to it. After a review the card shows "Ваш відгук: «…»" with the stars instead of "Залишити відгук".
- Tap opens "Деталі запису" (phone: bottom sheet; desktop: 420 window, centred): all details and actions: "Оплатити", "У календар", "Маршрут", "Скасувати запис", "Залишити відгук" (only for a completed booking without a review; after a review "Ваш відгук: «…»" with the stars), "Записатися знову".
- Cancel: the window "Скасувати бронювання?" with the refund rule ("Передоплату буде повернено." when applicable); never window.confirm. Failed: "Скасувати запис" becomes "↻ Спробувати ще раз" and the capsule "Не вдалося скасувати запис" shows. Already changed (409): details refresh to the real state (e.g. "Термін минув", no cancel button) and the capsule "Цей запис уже не можна скасувати"; no retry.
- Payment from the cabinet: payment service down: "Оплатити" becomes "Спробувати ще раз" in place; can no longer be paid (409): details refresh plus capsule "Цей запис уже не можна оплатити"; not found (404): details close, the booking disappears from the list, capsule "Запис не знайдено".
- Review: window "Як вам візит?" (title 22) with the service and master line, five stars (accent), a text field of 3 lines, one button. Failed: red line under the field "Не вдалося надіслати. Спробуйте ще раз.", the button stays, the text is kept (the line under the field is always reserved). After sending, the card shows "Ваш відгук: «…»" with the stars.
- Empty: circle with a calendar and "У вас поки немає жодного запису.", plus "Записатися".
- Unverified email: banner "Підтвердіть пошту" (light card with a soft shadow, compact, envelope icon next to the title): "Ми надіслали лист на <адреса>. Після підтвердження ви зможете бронювати з акаунта і бачити тут свої записи." with the text action "Надіслати лист ще раз"; under the banner the calendar circle without the "no bookings" line. Desktop: 560 wide, centred under the title, padding 12 / 16. Resend states in place of the action: "Надсилаємо…" (grey), "Лист надіслано на <адреса>.", "Забагато спроб. Спробуйте пізніше." (red), any other error only a red "Спробувати ще раз". No connection: the offline plate.

## Profile
- Phone: form-page template; groups in cards. Desktop: page with the common header, title centred, groups in a 560 column; change email, "Лист надіслано" and change password open as 420 windows over the profile; name, phone, "Вийти?" and "Видалити акаунт?" as small windows (400).
- Name and phone: edited in a small window (one field, one button; the keyboard check also saves). If missing, the row shows "Додати". After saving, a green check "Збережено" next to the changed row, no popup. Failed: red line under the field "Не вдалося зберегти. Спробуйте ще раз.", the button stays, the input is kept.
- Email: row with "Змінити" (opens the change-email form with password). A pending new address shows a line under the current one "Очікує підтвердження: …". An unverified email shows a red line "Підтвердіть пошту." under the address (no banner in the profile). Errors: "Це вже ваша адреса.", "Неправильний пароль."
- "Лист надіслано" (email change): title and text on top, full-width outline "Надіслати ще раз" and "Вказали не ту адресу? Змінити" at the bottom, like "Перевірте пошту".
- Change password: current password with "Забули поточний пароль?", new password (no repeat). Errors in the hint place: "Неправильний пароль.", "Новий пароль має відрізнятися від поточного.", "Цей пароль занадто простий. Оберіть інший."
- Section "Акаунт": "Вийти з акаунта" (confirm window "Вийти?") and "Видалити акаунт" (text action in the error colour).
- Delete account: window "Видалити акаунт?" (icon in the error colour, button accent): "Акаунт буде видалено без можливості відновлення, а ваше імʼя, телефон і пошту ми приберемо з історії записів." with a password field. With future bookings instead: "Спершу скасуйте записи" with "Щоб видалити акаунт, спершу скасуйте майбутні записи в розділі «Мої записи»." and a button to "Мої записи". After deletion: state screen "Акаунт видалено" (phone page, desktop window over the home page).
