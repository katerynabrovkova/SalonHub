"""
Every text of the import template (docs/DECISIONS.md § Salon onboarding,
"Template"), in the language of its explanations. For another language, add a
second TemplateTexts.

No limit, default or value list is typed here: a limit is a placeholder that
template.py fills from the code, and the default and the allowed values are
added after the text. Only the meaning of a value is written here.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class TemplateTexts:
    # Language code -> its name.
    languages: dict[str, str]
    # Salon section -> its heading.
    sections: dict[str, str]
    # Sheet -> field -> (heading, explanation). "name_*" is the field "name" in
    # one language; "key" and "active" of "*" are the same in every sheet.
    fields: dict[str, dict[str, tuple[str, str]]]
    # Replaces an explanation with an {example} in all languages but the main one.
    other_language: str
    if_empty: str
    any_of: str
    # Allowed value -> what it means. Values that need no explanation are left
    # out, but then all values of that field.
    meanings: dict[str, str]
    # Input message of a cell with a list: at most 32 and 255 characters.
    list_title: str
    list_prompt: str
    keys_prompt: str
    list_error: str
    # (kind, text); a line is not wrapped.
    instructions: tuple[tuple[str, str], ...]
    palette_heads: tuple[str, ...]
    palette_samples: tuple[str, ...]


_ALL_OR_NONE = "Заполните на всех языках сайта или ни на одном."
_LINK = "Если пусто, на сайте не показывается."
_FOCUS_X = "От {percent_min} (левый край) до {percent_max} (правый край)."
_FOCUS_Y = "От {percent_min} (верх) до {percent_max} (низ)."
_DAY = "Часы, как в понедельник, или off."

RUSSIAN = TemplateTexts(
    languages={"en": "английский", "uk": "украинский", "ka": "грузинский", "ru": "русский"},
    sections={
        "main": "ГЛАВНОЕ",
        "booking": "ПРАВИЛА ЗАПИСИ",
        "texts": "ТЕКСТЫ НА САЙТЕ",
        "contacts": "КОНТАКТЫ",
        "address": "АДРЕС",
        "photos": "ФОТО",
        "look": "КАК ВЫГЛЯДИТ САЙТ",
        "blocks": "ЧТО ПОКАЗЫВАТЬ НА САЙТЕ",
        "filled": "УЖЕ ЗАПОЛНЕНО: проверьте",
        "rare": "НУЖНО РЕДКО",
    },
    fields={
        "Salon": {
            "name": (
                "Название салона",
                "Одно название для всех языков сайта. Например, Magnolia Beauty.",
            ),
            "name_*": (
                "Название салона, {language}",
                "Заполните, только если на этом языке название другое.",
            ),
            "slug": (
                "Адрес сайта",
                "Первая часть адреса: маленькие латинские буквы, цифры и дефис, до {slug_max} "
                "знаков, кроме www. Например, salon-magnolia.",
            ),
            "contact_email": (
                "Почта салона для уведомлений",
                "Сюда приходят письма для салона. На сайте не видна. Например, salon@example.com.",
            ),
            "deposit_percentage": (
                "Предоплата (в процентах)",
                "Какую часть цены клиент платит при записи: от {percent_min} до {percent_max}, "
                "без знака %. Если салон не берёт предоплату, напишите 0.",
            ),
            "min_lead_time_hours": (
                "Запись перед визитом (в часах)",
                "За сколько часов до визита ещё можно записаться. Например, 2: на 18:00 можно "
                "записаться до 16:00.",
            ),
            "max_advance_days": (
                "Запись вперёд (в днях)",
                "На сколько дней вперёд можно записаться. Не больше {advance_days_max}.",
            ),
            "slot_granularity_minutes": (
                "Шаг времени для записи (в минутах)",
                "Через сколько минут предлагать следующее время. Например, 30: клиент увидит "
                "10:00, 10:30, 11:00.",
            ),
            "about_*": (
                "О салоне, {language}",
                "Стоит на главной странице в блоке «О салоне». До {about_max} знаков. "
                "Например: {example}. " + _ALL_OR_NONE,
            ),
            "home_headline_*": (
                "Фраза на главной странице, {language}",
                "Короткая фраза на большом фото. До {home_headline_max} знаков. "
                "Например: {example}. " + _ALL_OR_NONE,
            ),
            "phone": (
                "Телефон для клиентов",
                "С плюсом и кодом страны. Например, +995 555 12 34 56. " + _LINK,
            ),
            "whatsapp": (
                "WhatsApp",
                "Номер с плюсом и кодом страны. Например, +995 555 12 34 56. " + _LINK,
            ),
            "viber": (
                "Viber",
                "Номер с плюсом и кодом страны. Например, +995 555 12 34 56. " + _LINK,
            ),
            "telegram": ("Telegram", "Имя или ссылка. Например, @salon_magnolia. " + _LINK),
            "instagram": ("Instagram", "Имя или ссылка. Например, @salon.magnolia. " + _LINK),
            "facebook": (
                "Facebook",
                "Имя или ссылка. Например, https://www.facebook.com/salon.magnolia. " + _LINK,
            ),
            "address_*": (
                "Адрес, {language}",
                "Город, улица, дом. До {address_max} знаков. Например: {example}. " + _ALL_OR_NONE,
            ),
            "how_to_find_us_*": (
                "Как найти вход, {language}",
                "До {how_to_find_us_max} знаков. Например: {example}. " + _ALL_OR_NONE,
            ),
            "cover": (
                "Большое фото на главной странице",
                "Полное имя файла, например cover.jpg. Подходят {photo_types}. Лучше "
                "горизонтальное. Если пусто, главная страница будет без фото.",
            ),
            "logo": (
                "Логотип",
                "Полное имя файла, например logo.png. Лучше PNG без фона. "
                "Если пусто, сайт будет без логотипа.",
            ),
            "palette": ("Цвета сайта", "Образцы на листе Instructions."),
            "button_shape": ("Форма кнопок", ""),
            "show_reviews": ("Блок отзывов", "Показывать на сайте отзывы клиентов."),
            "show_gallery": ("Блок работ", "Показывать на сайте фото работ."),
            "show_team": ("Блок специалистов", "Показывать на сайте раздел со специалистами."),
            "main_language": ("Основной язык сайта", "Один из языков сайта."),
            "enabled_languages": (
                "Все языки сайта",
                "Коды через запятую, например ka, ru, en.",
            ),
            "timezone": (
                "Часовой пояс",
                "Область и город на английском, например Asia/Tbilisi или Europe/Kyiv.",
            ),
            "currency": ("Валюта цен", "Три заглавные буквы, например GEL: грузинский лари."),
            "latitude": (
                "Широта",
                "Число с точкой от -{latitude_limit} до {latitude_limit}, например 41.641519. "
                "Только вместе с долготой.",
            ),
            "longitude": (
                "Долгота",
                "Число с точкой от -{longitude_limit} до {longitude_limit}, например 41.637127. "
                "Только вместе с широтой.",
            ),
            "cover_focus_x": ("Центр большого фото по горизонтали", _FOCUS_X),
            "cover_focus_y": ("Центр большого фото по вертикали", _FOCUS_Y),
            "heading_font": ("Шрифт заголовков", ""),
            "headline_placement": ("Где стоит фраза на главной странице", ""),
            "empty_block_display": ("Если работ или отзывов ещё нет", ""),
            "specialist_wording": ("Как украинский сайт называет специалистов", ""),
        },
        "OpeningHours": {
            "weekday": ("День недели", ""),
            "hours": (
                "Часы работы салона",
                "От открытия до закрытия, без перерывов: 10:00-20:00.\n"
                "Выходной: off.\nДо полуночи: 10:00-23:59.",
            ),
        },
        "Categories": {
            "name_*": (
                "Название, {language}",
                "Например: {example}. Порядок строк здесь = порядок на сайте.",
            ),
        },
        "Services": {
            "category": ("Категория", "Ключ с листа Categories, например manicure."),
            "name_*": (
                "Название, {language}",
                "Например: {example}. Порядок строк здесь = порядок на сайте.",
            ),
            "description_*": (
                "Описание, {language}",
                "Что входит в услугу. До {description_max} знаков. Например: {example}. "
                + _ALL_OR_NONE,
            ),
            "duration_minutes": (
                "Длительность (в минутах)",
                "Число от {duration_min} до {duration_max}, которое делится на "
                "{duration_multiple}. Например, 90.",
            ),
            "buffer_minutes": (
                "Пауза после услуги (в минутах)",
                "Время на уборку до следующего клиента. Например, 10.",
            ),
            "price": ("Цена", "Только число, копейки через точку. Например, 60 или 45.50."),
            "specialists": (
                "Кто делает",
                "Ключи с листа Specialists через запятую. Например, nino, mariam. "
                "Не нужно, если active = no.",
            ),
        },
        "Specialists": {
            "name_*": ("Имя, {language}", "Как показать имя на сайте. Например: {example}."),
            "role_*": (
                "Профессия, {language}",
                "До {role_max} знаков. Например: {example}.",
            ),
            "bio_*": (
                "О специалисте, {language}",
                "Опыт и сильные стороны. Например: {example}. " + _ALL_OR_NONE,
            ),
            "photo": (
                "Фото",
                "Полное имя файла, например nino.jpg. Если пусто, специалист будет без фото.",
            ),
        },
        "WorkingHours": {
            "specialist": (
                "Специалист",
                "Ключ с листа Specialists, например nino. Одна строка на каждого специалиста.",
            ),
            "monday": (
                "Понедельник",
                "Не раньше открытия и не позже закрытия салона: 10:00-19:00.\n"
                "С перерывом: 10:00-13:00, 14:00-19:00.\nВыходной: off.",
            ),
            "tuesday": ("Вторник", _DAY),
            "wednesday": ("Среда", _DAY),
            "thursday": ("Четверг", _DAY),
            "friday": ("Пятница", _DAY),
            "saturday": ("Суббота", _DAY),
            "sunday": ("Воскресенье", _DAY),
        },
        "Gallery": {
            "service": ("Услуга на фото", "Ключ с листа Services, например gel-manicure."),
            "specialist": (
                "Кто сделал",
                "Ключ с листа Specialists, например nino. Если пусто, имени под фото не будет.",
            ),
            "photo": (
                "Фото работы",
                "Полное имя файла, например nails-1.jpg. Порядок строк здесь = порядок на сайте.",
            ),
            "before_photo": (
                "Фото «до»",
                "Полное имя второго файла, например nails-1-before.jpg. "
                "Если пусто, будет только фото работы.",
            ),
            "before_photo_focus_x": ("Центр фото «до» по горизонтали", _FOCUS_X),
            "before_photo_focus_y": ("Центр фото «до» по вертикали", _FOCUS_Y),
            "show_on_home": (
                "На главную страницу",
                "yes не больше чем у {home_works} работ. Если yes нет нигде, на главной будут "
                "первые {home_works}.",
            ),
        },
        "FAQ": {
            "question": (
                "Вопрос клиента",
                "В готовом файле на английском: лист читает только ИИ-помощник. Пока текст на "
                "русском, украинском или грузинском, импорт напомнит о переводе. "
                "До {question_max} знаков, не больше {faq_rows} вопросов. "
                "Например: Do you have parking? Лист можно оставить пустым.",
            ),
            "answer": (
                "Ответ",
                "Тоже на английском. До {answer_max} знаков. Например: Yes, there is free parking "
                "behind the building. О предоплате и отмене не пишите: эти правила помощник "
                "уже знает.",
            ),
        },
        "Starters": {
            "text_*": (
                "Вопрос-подсказка, {language}",
                "Кнопка с готовым вопросом в чате с ИИ-помощником. До {starter_max} знаков, "
                "не больше {starter_rows} вопросов. Например: {example} "
                "Лист можно оставить пустым.",
            ),
        },
        "*": {
            "key": (
                "Ключ",
                "Короткое имя строки, по нему на неё ссылаются другие листы: маленькие латинские "
                "буквы, цифры и дефис между ними, до {key_max} знаков. Например, nino-nails. "
                "На этом листе ключ не повторяется. После импорта его не меняйте.",
            ),
            "active": ("Показывать на сайте", ""),
            "photo_focus_x": ("Центр фото по горизонтали", _FOCUS_X),
            "photo_focus_y": ("Центр фото по вертикали", _FOCUS_Y),
        },
    },
    other_language="То же на этом языке. Например: {example}",
    if_empty="Если пусто: {default}.",
    any_of="Можно: {values}.",
    meanings={
        "yes": "да",
        "no": "нет",
        "en": "английский",
        "uk": "украинский",
        "ka": "грузинский",
        "ru": "русский",
        "monday": "понедельник",
        "tuesday": "вторник",
        "wednesday": "среда",
        "thursday": "четверг",
        "friday": "пятница",
        "saturday": "суббота",
        "sunday": "воскресенье",
        "bordo-cream": "бордо и крем",
        "mocha-powder": "мокко и пудра",
        "chocolate-vanilla": "шоколад и ваниль",
        "olive-linen": "олива и лён",
        "wine-ivory": "вино и слоновая кость",
        "round": "полностью круглые края",
        "soft": "слегка скруглённые углы",
        "card": "в карточке на фото",
        "cover": "крупно на самом фото",
        "hidden": "блока не видно",
        "caption": "видна короткая подпись",
        "feminine": "в женском роде",
        "general": "общим словом",
    },
    list_title="Выберите из списка",
    list_prompt="Можно: {values}.",
    keys_prompt="Ключи с листа {sheet}. Список пуст? Сначала заполните лист {sheet}.",
    list_error="Такого значения нет в списке.",
    instructions=(
        ("title", "Данные нового салона"),
        ("text", "Языки сайта: {site_languages}. Основной: {main_language}."),
        ("head", "Цвета"),
        ("required", "Обязательная ячейка, ещё пустая. Когда она заполнена, становится белой."),
        ("text", "На листах с таблицами она зеленеет, только когда в её строке что-то есть."),
        ("optional", "Можно оставить пустой: в пояснении написано, что тогда будет."),
        ("rare", "Уже заполнено или нужно редко."),
        ("text", "Обязательные поля отмечены звёздочкой *. Толстая рамка: есть список значений."),
        ("head", "Как заполнять"),
        ("item", "Лист Salon: значения в столбце C. Остальные листы: с третьей строки."),
        ("item", "Сначала Categories и Specialists, потом Services, потом WorkingHours и Gallery:"),
        ("text", "списки показывают ключи с уже заполненных листов."),
        ("item", "Перевод нужен на всех языках сайта. Лишние языки скрыты."),
        ("item", "Не объединяйте и не скрывайте ячейки с данными, не пишите формулы."),
        ("item", "Из других файлов вставляйте только значения, иначе собьётся формат ячеек."),
        ("item", "Не вставляйте строку над самой первой строкой данных: она будет защищена."),
        ("head", "Фото"),
        ("item", "Положите фото рядом с этой таблицей, в ту же папку, без вложенных папок."),
        ("item", "Пишите полное имя файла, с окончанием и теми же большими и маленькими буквами."),
        ("item", "Подходят {photo_types}, до {photo_mb} МБ каждое. HEIC не подходит."),
        ("head", "Цвета сайта (palette)"),
        ("palettes", ""),
    ),
    palette_heads=("Имя", "Фон", "Карточка", "Текст", "Мелкий текст", "Кнопка"),
    palette_samples=("Фон", "Карточка", "Текст", "Мелкий текст", "Записаться"),
)

# (Sheet, field) -> an example in the language of its column.
EXAMPLES: dict[tuple[str, str], dict[str, str]] = {
    ("Salon", "about"): {
        "en": "A cosy salon by the sea, open since 2015",
        "uk": "Затишний салон біля моря, працюємо з 2015 року",
        "ka": "მყუდრო სალონი ზღვასთან, ვმუშაობთ 2015 წლიდან",
        "ru": "Уютный салон у моря, работаем с 2015 года",
    },
    ("Salon", "home_headline"): {
        "en": "Beauty right by the sea",
        "uk": "Краса біля самого моря",
        "ka": "სილამაზე ზღვასთან",
        "ru": "Красота у самого моря",
    },
    ("Salon", "address"): {
        "en": "10 Morskaya Street, Batumi",
        "uk": "Батумі, Морська вулиця, 10",
        "ka": "ბათუმი, ზღვის ქუჩა 10",
        "ru": "Батуми, Морская улица, 10",
    },
    ("Salon", "how_to_find_us"): {
        "en": "Entrance from the yard, second floor",
        "uk": "Вхід з двору, другий поверх",
        "ka": "შესასვლელი ეზოდან, მეორე სართული",
        "ru": "Вход со двора, второй этаж",
    },
    ("Categories", "name"): {
        "en": "Manicure",
        "uk": "Манікюр",
        "ka": "მანიკური",
        "ru": "Маникюр",
    },
    ("Services", "name"): {
        "en": "Gel polish manicure",
        "uk": "Манікюр з гель-лаком",
        "ka": "მანიკური გელ-ლაქით",
        "ru": "Маникюр с гель-лаком",
    },
    ("Services", "description"): {
        "en": "Removal, shaping, polish",
        "uk": "Зняття, форма, покриття",
        "ka": "მოხსნა, ფორმა, დაფარვა",
        "ru": "Снятие, форма, покрытие",
    },
    ("Specialists", "name"): {"en": "Nino", "uk": "Ніно", "ka": "ნინო", "ru": "Нино"},
    ("Specialists", "role"): {
        "en": "Nail artist",
        "uk": "Майстриня манікюру",
        "ka": "მანიკურის ოსტატი",
        "ru": "Мастер маникюра",
    },
    ("Specialists", "bio"): {
        "en": "Working since 2016",
        "uk": "Працює з 2016 року",
        "ka": "მუშაობს 2016 წლიდან",
        "ru": "Работает с 2016 года",
    },
    ("Starters", "text"): {
        "en": "How much is a manicure?",
        "uk": "Скільки коштує манікюр?",
        "ka": "რა ღირს მანიკური?",
        "ru": "Сколько стоит маникюр?",
    },
}
