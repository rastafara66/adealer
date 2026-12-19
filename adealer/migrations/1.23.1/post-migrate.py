# -*- coding: utf-8 -*-
"""Списання запчастин, що лишились непроведеними у 1.23.0 (і їхні повтори), довести до кінця."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    stuck = env['stock.picking'].search([
        ('source_repair_order_id', '!=', False), ('state', 'not in', ('done', 'cancel')),
        '|', ('location_dest_id.usage', '=', 'customer'), ('location_id.usage', '=', 'customer')])
    for order in stuck.source_repair_order_id:
        try:
            with cr.savepoint():
                order.with_company(order.company_id)._sync_parts_out()
        except Exception:  # одне переміщення не має зупинити оновлення модуля
            _logger.exception("adealer 1.23.1: parts of repair order %s were not written off",
                              order.name)
