# -*- coding: utf-8 -*-
{
    # «vehicle dealer» тут не синонім заради краси, а замір. У магазині
    # 06.09.2026: за запитом `car dealership` цей модуль знаходиться, а за
    # `vehicle dealer` видача — ТРИ додатки на весь каталог, і нашого серед них
    # немає. Усі троє мають слово `Vehicle` у назві. Ніша порожня, тож питання
    # не в конкуренції, а в тому, що нас там просто нема кому знайти.
    'name': "3A-dealer — Car Dealership, Vehicle Dealer & Service Workshop",

    'summary': "Car showroom · Auto parts · Service workshop — vehicle dealer management with a document-centric workflow for Odoo",
    # Для НАШОЇ сторінки: у `summary` англійські слова стоять
    # заради пошуку в магазині, читачеві aktiv.in.ua вони ні до
    # чого. Odoo невідомі ключі маніфеста ігнорує.
    'summary_uk': 'Автосалон, запчастини й сервіс: продаж і купівля авто, '
                  'замовлення-наряди, склад запчастин і друковані форми — робота йде '
                  'документами, як в 1С.',

    'description': """
3A-dealer — a vertical solution for car dealers and service workshops
=====================================================================

Car showroom, auto-parts stock and service workshop in a single module,
with a familiar document-centric workflow.

Key features:

* Document chain: Sale Order, Repair Order, Delivery note / Act / Invoice (each document created "on the basis of" the previous one).
* Workshop repair orders: customer, vehicle (VIN), mileage, mechanics, service advisor, parts & labour, stock control.
* Customer vehicle card file: VIN, brand (logo), repair history, service booking calendar, maintenance reminders.
* Showroom stock: cars as inventory with statuses, trims, colors, options, trade-in.
* Parts & analogs, standard hours, mechanic output.
* Reports in two styles: "Ready reports" (parameter header, Generate, statement) and the interactive Odoo pivot.
* Printable forms (UA): invoice for payment, delivery note, return note, goods-receipt note, power of attorney, reconciliation act.
* Document journals: Date, Number, Customer, Vehicle, Amount, Status.
* Interface in English, Ukrainian, French, German, Spanish, Dutch and Polish.
    """,

    'application': True,
    'post_init_hook': 'post_init_hook',
    'author': "3A Studio",
    # Адреса для звернень покупців (видима лише тим, хто завантажив модуль).
    # Її не було взагалі — тобто людині, у якої модуль не встановився, не було
    # куди написати; 17 завантажень і жодного листа саме тому й дивними не були.
    'support': "adealer@aktiv.in.ua",
    'website': "https://aktiv.in.ua/dodatky/",
    # Кнопка «Live Preview» на сторінці додатка в Odoo Apps. Це єдиний дозволений
    # спосіб дати зовнішнє посилання: в описі й маніфесті сторонні лінки
    # заборонені правилами стору, а для цього поля воно й передбачене.
    # Вхід demo/demo, дані вигадані й щоніч перестворюються.
    'live_test_url': "https://demo-3adealer.aktiv.in.ua",
    'license': "LGPL-3",
    'category': 'Sales',
    'version': '19.0.1.24.0',
    'images': [
        # The first image is the card picture in the App Store listing. A
        # screenshot shrunk to a thumbnail reads as a grey smudge; the banner
        # keeps the name legible. The screenshots stay, as the gallery.
        'static/description/banner.png',
        'static/description/screenshot_1.png',  # Showroom dashboard (EN, USD)
        'static/description/screenshot_2.png',  # Service dashboard (EN)
        'static/description/screenshot_3.png',  # Parts dashboard (EN)
        'static/description/screenshot_4.png',  # Repair order — form (EN)
        'static/description/screenshot_5.png',  # Service calendar (EN)
        'static/description/screenshot_6.png',  # Sales — ready report (EN)
        'static/description/screenshot_7.png',  # ABC analysis report (EN)
        'static/description/screenshot_8.png',  # Customer vehicles (EN)
        'static/description/screenshot_9.png',  # Repair order — journal/list (EN)
    ],

    # any module necessary for this one to work correctly
    'depends': ['base',
                'mail',
                'stock',
                'sale_management',
                'account',
                'purchase',
                'hr',
                'fleet',
                'maintenance',
                'repair',
                'contacts',
                'crm',
                # Сканер штрихкодів (штатний, LGPL): ловить «набір» сканера
                # і віддає код у документ — models/barcode_scan.py.
                'barcodes',
                # Навчальні тури вимкнено (models/res_users.py) — перекриваємо
                # web_tour, тож він мусить завантажитись раніше за нас.
                'web_tour',
                ],
    # always loaded
    'data': [
        'security/adealer_groups.xml',
        # Одразу після груп і БЕЗ noupdate: під'єднання до штатних
        # груп мусить переприкладатись при КОЖНОМУ оновленні.
        'security/adealer_groups_wiring.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        # Підпис податкового номера в організаціях України — за серією Odoo (models/ua_tax_ids.py).
        'data/ua_tax_ids.xml',
        'views/partner_child_cleanup_wizard_view.xml',  # <-- цей файл має бути раніше за views.xml!
        'views/addresses_import_wizard.xml',  # <-- цей файл має бути раніше за views.xml!
        'views/partner_import_wizard.xml', # <-- цей файл має бути раніше за views.xml!
        'views/journals.xml',  # <-- журнальні list-view; мають бути раніше за views.xml (actions на них посилаються)
        'views/product_category.xml',  # <-- список товарів із деревом груп; раніше за views.xml (дія товарів на нього посилається)
        'views/views.xml',
        # Структура підпорядкованості документів. Після views.xml: прив'язки
        # дій показуються в шестерні «Дії», а не власним меню.
        'views/doc_chain_views.xml',
        'views/doc_basis_views.xml',
        # ОДРАЗУ після views.xml, хоч це й файл налаштувань: тут оголошено меню
        # adealer.configuration, а батьком його називають service_booking.xml,
        # error_report_views.xml і organization.xml нижче. На ЧИСТІЙ базі файли
        # читаються по порядку, тож із попереднім місцем (22-м) встановлення падало
        # ParseError «External ID not found: adealer.configuration». Оновлення
        # наявної бази цього не показувало — меню там уже було з минулих версій.
        'views/res_config_settings_views.xml',
        'views/dashboard.xml',  # <-- ПІСЛЯ views.xml: меню «Головна» посилається на menu_root
        'views/templates.xml',
        'views/partner_view.xml',
        'views/vehicles.xml',
        'views/product_template.xml',
        'views/service.xml',
        'views/parts_issue_views.xml',  # майстер «видано понад наряд» (після service.xml)
        'views/service_request.xml',  # <-- має бути ПІСЛЯ views.xml: перевизначає меню requests/request_calendar
        'views/service_booking.xml',  # попередній запис + пости + види ремонту
        'data/repair_stage_data.xml',  # стандартні стадії наряду (перед alfa_features)
        'views/alfa_features.xml',  # розширення: нормо-години, стадії, склад авто, кампанії, аналоги
        'views/crm_lead_views.xml',  # заявка CRM ↔ авто зі складу (1.20.0)
        'views/vehicle_service.xml',  # історія обслуговування + нагадування про ТО
        'views/reports_alfa.xml',  # друковані форми UA: наряд, акт робіт, акт прийому-передачі авто
        'views/reports_ua.xml',  # друковані форми UA: рахунок, видаткова, повернення, прибуткова, довіреність, акт звірки
        'views/sale.xml',
        'views/error_report_views.xml',  # звіти про помилки: список/форма/меню (ПІСЛЯ settings — вживає menu configuration)
        'views/organization.xml',  # generic: Organization dimension on every document
        'views/report_partner_balance.xml',
        'views/report_wizards.xml',
        'views/reports.xml',
        # Сканер штрихкодів у заказ-наряді, продажу й закупівлі.
        'views/barcode_scan_views.xml',
        # Списки за значками верхньої панелі (models/counters.py).
        'views/counters_views.xml',
        'data/cron.xml',
        # Навчальні тури вимкнено всім, хто вже є в базі (при кожному оновленні).
        'data/tours_off.xml',
    ],
    # only loaded in demonstration mode
    'demo': [
        'demo/demo.xml',
    ],
    'assets': {
        'web.report_assets_common': [
            'adealer/static/src/css/report.css',
        ],
        'web.assets_backend': [
            'adealer/static/src/css/custom.css',
            'adealer/static/src/css/theme.css',  # фірмова тема (navy/gold), гейт body.adealer-theme
            'adealer/static/src/css/dashboard.css',
            'adealer/static/src/js/custom.js',
            # OWL 2 (Odoo 18/19) і OWL 3 (Odoo 20) — той самий JS; див. сам файл.
            'adealer/static/src/js/owl_compat.js',
            'adealer/static/src/js/icons.js',
            # Віджет сканера для Odoo 20 (у 18/19 — штатний з `barcodes`).
            'adealer/static/src/js/barcode_handler_field.js',
            # Лічильники у верхній панелі (models/counters.py).
            'adealer/static/src/css/counters.css',
            'adealer/static/src/js/counters.js',
            'adealer/static/src/xml/counters.xml',
            'adealer/static/src/js/adealer_sidebar.js',
            'adealer/static/src/xml/adealer_sidebar.xml',
            'adealer/static/src/js/dashboard/dashboard.js',
            'adealer/static/src/xml/dashboard.xml',
            'adealer/static/src/css/booking_board.css',
            'adealer/static/src/js/booking_board/board.js',
            'adealer/static/src/xml/booking_board.xml',
            # Список товарів «За групами»: групи деревом, як теки довідника.
            'adealer/static/src/css/category_tree_list.css',
            'adealer/static/src/js/category_tree_list/category_tree_list.js',
            'adealer/static/src/js/category_tree_list/category_tree_list.xml',
        ],
    },
    # Без зовнішніх Python-залежностей: .xlsx читаємо через openpyxl,
    # який входить у стандартні залежності Odoo (працює і на Odoo Online).
}
