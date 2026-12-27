# -*- coding: utf-8 -*-

from odoo import api, fields, models, _

from .error_report import DEFAULT_URL, PARAM_CONSENT, PARAM_URL

# Той самий ключ, що й `addon_hint.PARAM_HIDE`, але НЕ імпортований звідти:
# `res_config_settings` завантажується першим, і будь-який імпорт з `addon_hint`
# витягнув би його моделі-розширення в реєстр раніше за `dealer.car`, який вони
# розширюють, — Odoo 19 падає на цьому з «Model 'dealer.car' does not exist».
PARAM_HIDE_HINTS = 'adealer.hide_addon_hints'
#: Видаткові наряду НЕ списують запчастини (parts_issue). Інвертовано: «немає» = увімкнено.
#: 🔴 Живе тут, а не в parts_issue: імпорт parts_issue звідси підвантажував його раніше за
#: service.py, і Odoo 19 не знаходив модель repair.line (18.12.2026).
PARAM_SYNC_OFF = 'adealer.parts_stock_sync_off'
#: Лічильники у верхній панелі (counters.py). Теж інвертовано: «немає» = показуються.
PARAM_HIDE_COUNTERS = 'adealer.hide_counters'

# Home page користувача -> дія (res.users.action_id)
HOME_ACTIONS = {
    'dashboard': 'adealer.action_dashboard',
    'calendar': 'adealer.action_window_repair_calendar',
    'vehicles': 'adealer.action_window_vehicles',
    'repairs': 'adealer.action_window_repair_orders',
    'orders': 'adealer.action_window_sale_orders',
    'products': 'adealer.action_window_products',
    'reports': 'adealer.action_report_ready_sales',
}

# Прапорці показу верхніх розділів меню: поле налаштувань -> xmlid меню.
# Дозволяє відключити будь-який розділ (напр. СТО не потрібен «Showroom»).
# Наші друковані форми — для перемикання формату PDF/HTML глобально
OUR_REPORTS = [
    'adealer.action_report_repair_order', 'adealer.action_report_repair_act',
    'adealer.action_report_car_handover', 'adealer.action_report_invoice_pay',
    'adealer.action_report_vydatkova', 'adealer.action_report_povernennia',
    'adealer.action_report_nadhodzhennia', 'adealer.action_report_dovirenist',
    'adealer.action_report_akt_zvirky',
]

MENU_SECTIONS = {
    'show_menu_vehicles': 'adealer.menu_vehicles',
    'show_menu_showroom': 'adealer.menu_showroom',
    'show_menu_products': 'adealer.menu_products',
    'show_menu_contacts': 'adealer.menu_contacts',
    'show_menu_maintenance': 'adealer.menu_maintenance',
    'show_menu_sales': 'adealer.menu_sales',
    'show_menu_purchases': 'adealer.menu_purchases',
    'show_menu_reports': 'adealer.menu_reports',
}


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'
    # WareHouses
    wh_id_3a = fields.Char("WH ID 3A", default="WareHouse ID 3A",
                           help='Technical, for data migration: warehouse identifier in this database.')
    wh_id_1c = fields.Char('WH ID (source)', default="WareHouse ID (source)",
                           help='Technical, for data migration: warehouse identifier in the source system.')    
    wh_name_3a = fields.Char('WH Name 3A', default="WareHouse Name 3A",
                             help='Technical, for data migration: warehouse name in this database.')
    wh_name_1c = fields.Char("WH Name (source)", default="WareHouse Name (source)",
                             help='Technical, for data migration: warehouse name in the source system.')
    adealer_sidebar_enabled = fields.Boolean(
        string="Branded theme + side menu (sidebar)",
        help="Enable the 3A-dealer branded theme (navy/gold) and the classic left side "
             "menu. On by default.")
    adealer_brand_logo_default = fields.Boolean(
        string="Brand logo instead of photo",
        help="Show the brand logo as the vehicle image by default")
    adealer_lang = fields.Selection(
        selection='_adealer_lang_selection', string="Interface language",
        help="Interface language for the current user")
    adealer_print_format = fields.Selection([
        ('qweb-pdf', 'PDF (file)'),
        ('qweb-html', 'HTML (in browser)'),
    ], string="Printable form format", default='qweb-pdf',
        help="PDF — a file is downloaded (opens in a PDF viewer). "
             "HTML — the form opens directly in a browser tab (no Adobe/download).")
    adealer_dashboard_tab = fields.Selection([
        ('showroom', 'Showroom'),
        ('service', 'Service'),
        ('parts', 'Parts'),
    ], string="Dashboard tab on open", default='showroom',
        help="Which dashboard tab opens first. A workshop wants Service, "
             "a showroom wants Showroom — the tab used to be fixed in the code.")
    adealer_home = fields.Selection([
        ('none', 'Automatic by role'),
        ('dashboard', 'Dashboard (Home)'),
        ('calendar', 'Service calendar (workshop)'),
        ('vehicles', 'Vehicles (showroom)'),
        ('repairs', 'Repair order'),
        ('orders', 'Sale orders'),
        ('products', 'Product list'),
        ('reports', 'Reports — Sales (manager)'),
    ], string="Home page", default='none',
        help="What to open after login for the CURRENT user. Automatic: a "
             "manager gets the 3A-dealer Home dashboard, an accountant gets the "
             "accounting app's home page if one is installed.")
    adealer_parts_stock_sync = fields.Boolean(
        string="Delivery notes write parts off the stock",
        help="When a delivery note of a repair order is posted, its parts leave the stock: "
             "first those issued to the workshop for this order, the rest from the warehouse. "
             "Resetting or cancelling the delivery note brings them back. Turn off only if "
             "another system keeps the stock (for example, a base migrated with summary "
             "stock entries).")
    adealer_autopost_docs = fields.Boolean(
        string="Auto-invoice when the repair order is done",
        help="When a repair order moves to \"Repaired\", automatically create and post "
             "the Act (services) + Delivery note (goods). If off, documents are created "
             "with the \"Create act/delivery note\" buttons.")

    # --- Automatic error reports (opt-in, off by default) ---
    adealer_error_reports = fields.Selection(
        [
            ("on", "Send automatic error reports"),
            ("off", "Do not send anything"),
        ],
        string="3A-dealer error reports",
        config_parameter=PARAM_CONSENT,
        help="Reports carry the error type and the line of code that failed, "
             "never the text of the error, and never anything about your vehicles, "
             "customers or amounts. You can read every queued report before it leaves.")
    adealer_report_url = fields.Char(
        string="3A-dealer reporting endpoint",
        config_parameter=PARAM_URL,
        default=DEFAULT_URL,
        help="Where reports are sent. Point it at your own collector if your "
             "policy forbids outbound calls to third parties.")

    # --- Підказки про платні надбудови ---
    adealer_addon_hints = fields.Boolean(
        string="Show add-on hints",
        help="A short note on the vehicle, repair-order and part forms about what the "
             "paid 3A-dealer add-ons would add there. A hint disappears by itself once "
             "that add-on is installed.")

    adealer_counters = fields.Boolean(
        string="Counters in the top bar",
        help="Icons next to the bell: how many leads, service bookings, repair orders, "
             "purchase orders and debts are waiting. Red means the time has passed. A click "
             "opens the list. Sections hidden below hide their icons too.")

    # --- Прапорці показу розділів меню ---
    show_menu_vehicles = fields.Boolean("Vehicles and models",
                                        help='Show the Vehicles and models menu.')
    show_menu_showroom = fields.Boolean("Showroom",
                                        help='Show the Showroom menu.')
    show_menu_products = fields.Boolean("Products and services",
                                        help='Show the Products and services menu.')
    show_menu_contacts = fields.Boolean("Partners and users",
                                        help='Show the Partners and users menu.')
    show_menu_maintenance = fields.Boolean("Maintenance and repair",
                                           help='Show the Maintenance and repair menu.')
    show_menu_sales = fields.Boolean("Sales",
                                     help='Show the Sales menu.')
    show_menu_purchases = fields.Boolean("Purchases",
                                         help='Show the Purchases menu.')
    show_menu_reports = fields.Boolean("Reports",
                                       help='Show the Reports menu.')

    def _adealer_lang_selection(self):
        langs = self.env['res.lang'].search([('active', '=', True)])
        return [(l.code, l.name) for l in langs]

    def set_values(self):
        super(ResConfigSettings, self).set_values()
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_param('adealer.wh_id_3a', self.wh_id_3a)
        ICP.set_param('adealer.wh_id_1c', self.wh_id_1c)
        ICP.set_param('adealer.wh_name_3a', self.wh_name_3a)
        ICP.set_param('adealer.wh_name_1c', self.wh_name_1c)
        ICP.set_param('adealer.sidebar_enabled', self.adealer_sidebar_enabled)
        ICP.set_param('adealer.brand_logo_default', self.adealer_brand_logo_default)
        ICP.set_param('adealer.autopost_repair_docs', self.adealer_autopost_docs)
        # Інвертовано: «параметра немає» = увімкнено (parts_issue.PARAM_SYNC_OFF).
        ICP.set_param(PARAM_SYNC_OFF, not self.adealer_parts_stock_sync)
        ICP.set_param('adealer.dashboard_default_tab', self.adealer_dashboard_tab or 'showroom')
        # Зберігаємо ІНВЕРТОВАНО (hide_*): «параметра немає» має означати
        # «підказки показуються». Прямий прапорець показу зробив би кожну базу,
        # оновлену зі старої версії, мовчки німою.
        ICP.set_param(PARAM_HIDE_HINTS, not self.adealer_addon_hints)
        ICP.set_param(PARAM_HIDE_COUNTERS, not self.adealer_counters)
        if self.adealer_lang and self.adealer_lang != self.env.user.lang:
            self.env.user.lang = self.adealer_lang
        if self.adealer_home and self.adealer_home != 'none':
            self.env.user.action_id = self.env.ref(HOME_ACTIONS[self.adealer_home]).id
        else:
            self.env.user.action_id = False
        # показ/приховування розділів меню (глобально) через ir.ui.menu.active
        for fname, xmlid in MENU_SECTIONS.items():
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            if menu:
                menu.sudo().active = bool(self[fname])
        # формат друкованих форм (PDF/HTML) — глобально для наших звітів
        if self.adealer_print_format:
            for xmlid in OUR_REPORTS:
                rep = self.env.ref(xmlid, raise_if_not_found=False)
                if rep and rep.report_type != self.adealer_print_format:
                    rep.sudo().report_type = self.adealer_print_format

    def get_values(self):
        res = super(ResConfigSettings, self).get_values()
        ICP = self.env['ir.config_parameter'].sudo()
        res.update({
            'wh_id_3a': ICP.get_param('adealer.wh_id_3a'),
            'wh_id_1c': ICP.get_param('adealer.wh_id_1c'),
            'wh_name_3a': ICP.get_param('adealer.wh_name_3a'),
            'wh_name_1c': ICP.get_param('adealer.wh_name_1c'),
            'adealer_sidebar_enabled': ICP.get_param('adealer.sidebar_enabled', 'True') in ('True', 'true', '1', True),
            'adealer_brand_logo_default': ICP.get_param('adealer.brand_logo_default', 'True') in ('True', 'true', '1', True),
            'adealer_lang': self.env.user.lang,
            'adealer_autopost_docs': ICP.get_param('adealer.autopost_repair_docs') in ('True', 'true', '1', True),
            'adealer_parts_stock_sync': ICP.get_param(PARAM_SYNC_OFF) not in ('True', 'true', '1'),
            'adealer_dashboard_tab': ICP.get_param('adealer.dashboard_default_tab', 'showroom'),
            'adealer_addon_hints': not (
                ICP.get_param(PARAM_HIDE_HINTS) in ('True', 'true', '1', True)),
            'adealer_counters': ICP.get_param(PARAM_HIDE_COUNTERS) not in ('True', 'true', '1'),
        })
        for fname, xmlid in MENU_SECTIONS.items():
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            res[fname] = bool(menu.active) if menu else True
        rep0 = self.env.ref('adealer.action_report_repair_order', raise_if_not_found=False)
        res['adealer_print_format'] = rep0.report_type if rep0 else 'qweb-pdf'
        home = 'none'
        uid_action = self.env.user.action_id
        if uid_action:
            for key, xmlid in HOME_ACTIONS.items():
                if self.env.ref(xmlid, raise_if_not_found=False) == uid_action:
                    home = key
                    break
        res['adealer_home'] = home
        # Незадана згода на екрані має читатись як «off»: форма не повинна
        # показувати згоду, якої не давали ([[error_report]] — три стани, не булеве).
        if not res.get('adealer_error_reports'):
            res['adealer_error_reports'] = 'off'
        return res
