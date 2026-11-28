# Foundations

## Colour tokens: light theme (default palette "Бордо і крем")
- bg #F4EDE3, card #FBF7F1, ink (main text) #3B2A20, muted (secondary text) #75573F, line #D9C9B5
- accent #4A0F18 (filled buttons, links, stars, selection checks)
- error #9B2C2F (error text, "Спробувати ще раз", status "Скасовано")
- success #2F7A45 (small success marks: "Збережено", "Пароль змінено", status "Завершено"; success card background = 12% of this colour, border 30%)
- icon circle: background color-mix(accent 13%, bg), icon in accent
- Big 92 px circles on state pages are always accent-tinted (not green). Selection checks are accent.
- Status chips: "Скасовано" error, "Завершено" success, "Пропущено" / "Минув" / "Термін минув" muted.
- Rating stars always use the accent (light: accent, dark: accent text colour). Never grey or beige.

## Dark theme (base: "мокко, світліше вино")
Same layout as light; only colours change.
- bg #2A201B, card #352A23, raised surface #3C3029, ink #F1E7DA, muted #B5A08C, line #4A3C33
- accent fill #7E2335 (buttons), accent text #E0A3AD (links, stars, icons); text on filled buttons is cream
- error #E8858A, success #86C79C
- icon circle: color-mix(#F1E7DA 14%, bg), icon in accent text colour
- thin lines, sheet handles, frames: semi-transparent rgba(241,231,218,…)
- shadows: same places and sizes as light, colour rgba(241,231,218) at 0.45 of the light opacity
- glass is dark (based on the dark bg)

## Palettes (the salon picks one; default is "Бордо і крем")
Light or dark theme is a per-salon setting (see docs/DECISIONS.md), not the visitor's device setting.

Light: bg / ink / muted / line / accent. Card = color-mix(bg 45%, #FFFFFF).
- Мокко і пудра: #F6ECE8 / #3A2A24 / #86726A / #E6D6CF / #6B4A3A
- Шоколад і ваніль: #F8F1E4 / #2A1A12 / #7B6553 / #E3D5BF / #3D2418
- Олива і льон: #F1EEE6 / #2F3122 / #6A6B57 / #D8D5C6 / #4B5233
- Вино і слонова кістка: #FAF6EF / #2E1E18 / #7A6A5E / #E5DCCF / #5C1A26
Dark: bg / card / raised / ink / muted / line / accent fill / accent text
- Мокко і пудра: #2B221F / #362B27 / #3D312C / #F3E8E3 / #B8A39A / #4B3D37 / #8A6450 / #E3BFAE
- Шоколад і ваніль: #241A14 / #2F231B / #362820 / #F5EBDC / #B9A58C / #45362A / #7A5236 / #E2C39C
- Олива і льон: #22241A / #2C2F22 / #333627 / #EEEBE0 / #AEAD98 / #40432F / #6A7348 / #C9D1A6
- Вино і слонова кістка: #261A1A / #312323 / #382929 / #F7F1E8 / #BBA99D / #4A3836 / #85293A / #E8AAB4
Implement all colours as CSS custom properties switched by theme and palette; components use only the variables.

## Fonts
- Headings and logo: Yeseva One 400 (default). The salon can choose another heading font: Playfair Display 500, Cormorant Garamond 600, Prata 400, Lora 500, Forum 400, Montserrat 500, Raleway 500.
- Body text, buttons, window titles: Golos Text 400/500.
- Georgian letters always use Noto Sans Georgian (headings and body). Georgian headings use mtavruli (uppercase) at weight 500, enabled only for :lang(ka). Load the Georgian font file only on Georgian pages.
- Button and capsule shape is a salon setting: fully round (default) or softly rounded 14.

## Type scale (phone / desktop)
- page or section title: 32 / 40
- large window title (login, profile): 32 / 32
- subsection title: 24 / 28
- small window, card and sheet title: 22 / 22
- important line: 17 / 18
- body text: 15 / 16
- secondary text (dates, sums, explanations): 14 / 14
- hints and field labels: 13 / 13
- small labels: 12 / 12 (nothing smaller than 12; one exception: the "до / після" tag on small home-page photos is 10)
- text inside input fields: 16 / 16 (prevents iPhone zoom)
- big rating number "4,9": 40 / 40
- logo: 20 / 24; header height: 48 / 72
- Named exceptions on the phone: 404 title and "Сайт не відповідає" title 28 (decided 22.11.2026).
Define the scale once as CSS variables for the two screen sizes. Phone/desktop switch by viewport width in CSS, not by device type (exact breakpoint is decided at implementation).

## Spacing
Only 4, 8, 12, 16, 24, 32, 48. Smaller inside a group, larger between groups. Fixed values: page title to first block 24; padding inside cards, banners and messages 16; between home-page sections 32 on the phone; on desktop the home sections are 80 apart, a fixed layout constant of the desktop home page, not a spacing token; field label 13 with 8 to the field.

## Radii
Only five: fully round (buttons, capsules, chips, toggles); 14 (inputs incl. chat input, time buttons, thumbnails and gallery photos, menu rows, "Відповідь салону"); 18 (cards, messages, banners); 22 (windows); 26 (bottom sheets, side menu). On desktop the windows that are bottom sheets on the phone have all four corners 22.

## Glass and overlays
- Glass is used only for things that float over the page (capsule messages, floating buttons, chat, windows). Page content (services, masters, reviews) is never glass.
- Overlay behind every window and sheet: rgba(30,22,18,.25) with backdrop blur 6px, on phone and desktop. Exceptions: the desktop "Звʼязатися" window and chat have no overlay; the full-screen work viewer has its own dark background.
- Top tint on every page: linear-gradient(to bottom, color-mix(accent 12%, bg), bg 300px) on phone, 420px on desktop, in all themes and palettes. Pages "Сайт не відповідає" and "Такого салону немає" have their own glow instead.

## Large illustrations
Line width always 2.8px on screen, round caps, single accent colour. State-page circle 92 px with a 42 px icon.
