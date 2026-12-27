# -*- coding: utf-8 -*-
"""Курс самого дня операції — в обліку у гривні, у кожній серії Odoo.

Курс Нацбанку встановлено НА дату, і операція цієї дати рахується саме за ним (НП(С)БО 21, п. 5). Odoo 18 і 19 так і
шукає (`name <= date`), а Odoo 20 бере курс ПОПЕРЕДНЬОГО дня (`name < date`). Для фірми з обліком у гривні повертаємо
курс самого дня — всюди одразу: рахунок, оплата, замовлення, зіставлення питають один метод `_get_rates`. Фірми з
іншою валютою обліку рахують, як вирішила Odoo.

Файл однаковий у кожному ядрі лінійки: продукти продаються окремо, а в одній базі зсунути день можна лише раз — це й
стереже мітка в контексті.
"""
from datetime import timedelta

from odoo import fields, models, release

SHIFTED = "l10n_ua_rate_on_day"
PREVIOUS_DAY = release.version_info[0] >= 20


class ResCurrency(models.Model):
    _inherit = "res.currency"

    def _get_rates(self, company, date):
        if PREVIOUS_DAY and date and not self.env.context.get(SHIFTED) and company.root_id.currency_id.name == "UAH":
            day = fields.Date.to_date(date) + timedelta(days=1)
            return super(ResCurrency, self.with_context(**{SHIFTED: True}))._get_rates(company, day)
        return super()._get_rates(company, date)
