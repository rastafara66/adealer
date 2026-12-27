# -*- coding: utf-8 -*-

from . import error_report  # декоратор report_errors + модель звітів (перший — його імпортують інші)
from . import addresses_import
from . import addresses_import_wizard
from . import maintenance
from . import partner_child_cleanup_wizard
from . import partner_import
from . import ua_tax_ids  # перед partner: псевдонім `edrpou` читає правило звідти
from . import ua_rate_day  # курс самого дня операції в обліку у гривні (Odoo 20)
from . import partner
from . import partner_import_wizard
from . import product
from . import product_category
from . import res_config_settings
from . import res_users
from . import sale
from . import service
# Сканер штрихкодів: після service — розширює repair.order звідти.
from . import barcode_scan
from . import service_request
from . import document_chain
# Видача ЗЧ у цех ↔ продаж: після document_chain — перевизначає action_repair_end і рядки видаткової.
from . import parts_issue
from . import parts_waiting
from . import stock
from . import ir_http
from . import vehicle_import
from . import vehicle_model_import
from . import vehicle
from . import report_wizards
# --- Alfa-фічі (Альфа-Авто): нормо-години, стадії наряду, аналоги ЗЧ,
#     склад авто (VIN), сервісні кампанії, виробіток механіків ---
from . import normo_hours
from . import mechanic_report
from . import repair_stage
from . import part_analog
from . import dealer_car
from . import crm_lead
from . import car_image
from . import service_campaign
from . import vehicle_service
from . import report_helpers
from . import app_update
from . import organization
from . import dashboard
from . import service_booking
# Документ-підстава і структура підпорядкованості. Після document_chain:
# читає його типовані поля як друге джерело зв'язків.
from . import doc_link
from . import doc_chain
# «Ввести на підставі»: після doc_link — пише зв'язок при створенні.
from . import doc_basis
# Підказки про платні надбудови. Останнім: домішує міксин у моделі вище.
from . import addon_hint
# Після addon_hint: бере звідти канонічний перелік надбудов, щоб не заводити
# другий список, який мовчки розійдеться з першим.
from . import adealer_update
from . import counters
