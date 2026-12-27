# -*- coding: utf-8 -*-
"""Repair orders waiting for parts: what is missing in stock, and when it arrives.

The standard "parts available" mark of a repair order looks at its stock moves. The
parts of a 3A-dealer order are its lines, and they move only when issued to the
workshop, so that mark says nothing here.

Counted for all open orders together, because they compete for the same shelf: with
one filter in stock and two orders needing it, one of them does wait. The part goes
to orders already in work first, then by planned date.
"""
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models
from odoo.tools.float_utils import float_compare

from .uom_util import uom_rounding

#: A new order whose planned date is long past is a forgotten draft, not a car
#: waiting for parts (a base moved from another system has hundreds of them).
DRAFT_DAYS = 30


class RepairOrderPartsWaiting(models.Model):
    _inherit = 'repair.order'

    parts_waiting = fields.Boolean(
        'Waiting for parts', compute='_compute_parts_waiting', search='_search_parts_waiting',
        help='The warehouse does not have enough parts for this order, apart from those '
             'already issued to it or reserved for it.')
    parts_supply_late = fields.Boolean(
        'Parts are late', compute='_compute_parts_waiting', search='_search_parts_supply_late',
        help='The parts will not be here in time: the planned date of the order has come, '
             'the supplier has missed the delivery date, or the delivery is expected after '
             'the planned date.')
    parts_missing_note = fields.Char(
        'What is missing', compute='_compute_parts_waiting',
        help='Which parts are missing in the warehouse and how many.')
    parts_expected = fields.Datetime(
        'Expected delivery', compute='_compute_parts_waiting',
        help='When all the missing parts should be here, by the purchase orders. Empty: '
             'at least one of them is not ordered.')

    @api.depends('state', 'schedule_date', 'operations.product_id', 'operations.product_uom_qty')
    def _compute_parts_waiting(self):
        shortages = self._parts_shortages() if any(self._ids) else {}
        point = self.env['res.lang']._get_data(code=self.env.lang or 'en_US').decimal_point or '.'
        for order in self:
            found = shortages.get(order._origin.id)
            order.parts_waiting = bool(found)
            order.parts_supply_late = bool(found and found['late'])
            order.parts_expected = found['expected'] if found else False
            order.parts_missing_note = ', '.join(
                '%s — %s' % (product.display_name, ('%g' % round(qty, 3)).replace('.', point))
                for product, qty in found['missing'].items()) if found else False

    def _search_parts_waiting(self, operator, value):
        return self._parts_flag_domain(operator, value, list(self._parts_shortages()))

    def _search_parts_supply_late(self, operator, value):
        return self._parts_flag_domain(
            operator, value, [order for order, found in self._parts_shortages().items() if found['late']])

    @staticmethod
    def _parts_flag_domain(operator, value, order_ids):
        """Domain of a computed flag; Odoo 19 and 20 pass a set of values instead of one."""
        wanted = any(value) if hasattr(value, '__iter__') else bool(value)
        if operator in ('!=', 'not in'):
            wanted = not wanted
        return [('id', 'in' if wanted else 'not in', order_ids)]

    @api.model
    def _parts_shortages(self):
        """{order id: {'missing': {product: quantity}, 'late': bool, 'expected': date or False}}
        for every open order of the chosen companies that lacks parts."""
        if not self._parts_sync_enabled():
            return {}   # another system keeps the stock: the quantities here mean nothing
        now = fields.Datetime.now()
        orders = self.search([
            ('company_id', 'in', self.env.companies.ids),
            '|', ('state', 'not in', ('draft', 'done', 'cancel')),
            '&', ('state', '=', 'draft'), ('schedule_date', '>=', now - timedelta(days=DRAFT_DAYS))])
        lines = self.env['repair.line'].search([
            ('repair_id', 'in', orders.ids), ('product_id.is_storable', '=', True)])
        orders = lines.repair_id
        if not orders:
            return {}
        moves = self._parts_moves_by_order(orders)
        result = {}
        for company in orders.company_id:
            own = orders.filtered(lambda o: o.company_id == company).sorted(
                lambda o: (o.state == 'draft', o.schedule_date or now, o.id))
            warehouse = own[:1]._parts_warehouse()
            if warehouse:
                result.update(self._parts_shortages_in(own, warehouse, moves))
        self._parts_supply(result, now)
        return result

    @api.model
    def _parts_moves_by_order(self, orders):
        """Stock moves of many orders at once — the same ones `_parts_moves` finds for one."""
        Move = self.env['stock.move']
        moves = defaultdict(lambda: Move)
        for move in Move.search([('picking_id.source_repair_order_id', 'in', orders.ids),
                                 ('state', '!=', 'cancel')]):
            moves[move.picking_id.source_repair_order_id.id] |= move
        by_sale = defaultdict(list)
        for order in orders:
            if order.source_sale_order_id:
                by_sale[order.source_sale_order_id.id].append(order.id)
        if by_sale:
            for move in Move.search([('sale_line_id.order_id', 'in', list(by_sale)), ('state', '!=', 'cancel'),
                                     ('picking_id.source_repair_order_id', '=', False)]):
                for order_id in by_sale[move.sale_line_id.order_id.id]:
                    moves[order_id] |= move
        return moves

    @api.model
    def _parts_shortages_in(self, orders, warehouse, moves):
        zone = self._parts_zone(warehouse)
        needs = {}
        for order in orders:
            own = moves[order.id]
            _issued, in_zone, out, _pending = self._parts_state_of(own, zone)
            reserved = defaultdict(float)
            for move in own.filtered(lambda m: m.state not in ('done', 'cancel')):
                reserved[move.product_id] += sum(move.move_line_ids.mapped('quantity_product_uom'))
            rest = {}
            for product, qty in order._parts_ordered().items():
                qty -= in_zone[product] + out[product] + reserved[product]
                if float_compare(qty, 0.0, precision_rounding=uom_rounding(product.uom_id)) > 0:
                    rest[product] = qty
            if rest:
                needs[order.id] = rest
        products = self.env['product.product'].browse({p.id for rest in needs.values() for p in rest})
        # The shelf itself: what lies in the workshop is already issued to some order.
        shelf = {p.id: p.free_qty for p in products.with_context(location=warehouse.lot_stock_id.id)}
        result = {}
        for order_id, rest in needs.items():
            missing = {}
            for product, qty in rest.items():
                take = min(qty, max(shelf[product.id], 0.0))
                shelf[product.id] -= take
                if float_compare(qty - take, 0.0, precision_rounding=uom_rounding(product.uom_id)) > 0:
                    missing[product] = qty - take
            if missing:
                result[order_id] = {'missing': missing}
        return result

    @api.model
    def _parts_supply(self, shortages, now):
        """When the missing parts arrive, and whether that is too late for the order."""
        products = {p.id for found in shortages.values() for p in found['missing']}
        arrival = {}
        # sudo: a mechanic may not read purchases; only the date reaches the order.
        for line in self.env['purchase.order.line'].sudo().search([
                ('product_id', 'in', list(products)), ('order_id.state', 'in', ('purchase', 'done')),
                ('company_id', 'in', self.env.companies.ids), ('date_planned', '!=', False)]):
            if line.qty_received < line.product_qty:
                known = arrival.get(line.product_id.id)
                arrival[line.product_id.id] = min(known, line.date_planned) if known else line.date_planned
        for order in self.browse(shortages):
            found = shortages[order.id]
            dates = [arrival.get(product.id) for product in found['missing']]
            expected = max(dates) if all(dates) else False
            planned = order.schedule_date
            found['expected'] = expected
            found['late'] = bool(
                (planned and planned < now) or any(date and date < now for date in dates)
                or (planned and expected and expected > planned))
