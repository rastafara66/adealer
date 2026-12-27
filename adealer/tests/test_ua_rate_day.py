# -*- coding: utf-8 -*-
"""Курс самого дня — в обліку у гривні; решта фірм — за правилом своєї серії Odoo."""
from datetime import date

from odoo import release
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestUaRateDay(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.uah, cls.eur, cls.pln = (cls.env.ref("base." + code) for code in ("UAH", "EUR", "PLN"))
        (cls.uah | cls.eur | cls.pln).active = True

    def company(self, currency):
        company = self.env["res.company"].create({"name": "Приклад %s" % currency.name, "currency_id": currency.id})
        for day, rate in ((24, 50.0), (25, 40.0)):
            self.env["res.currency.rate"].create({
                "currency_id": self.eur.id, "company_id": company.id, "name": date(2026, 6, day), "rate": 1 / rate})
        return company

    def amount(self, company, day):
        return self.eur._convert(100, company.currency_id, company, date(2026, 6, day))

    def test_document_takes_the_rate_of_its_own_day(self):
        company = self.company(self.uah)
        self.assertEqual([self.amount(company, day) for day in (24, 25, 26)], [5000.0, 4000.0, 4000.0])

    def test_other_currencies_keep_the_rule_of_odoo(self):
        company = self.company(self.pln)
        expected = 5000.0 if release.version_info[0] >= 20 else 4000.0
        self.assertEqual(self.amount(company, 25), expected)
