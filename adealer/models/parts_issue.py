# -*- coding: utf-8 -*-
"""Видача запчастин у цех за нарядом і їх продаж — одна відповідність «видано — продано».

Ланцюжок наряду: «Видати ЗЧ у цех» переносить запчастини склад → «Repair Zone» (вони
ще наші, лише лежать у цеху), видаткова накладна їх продає. До 18.12.2026 ці два кроки
нічим не були зв'язані:
- видаткова зі складу НЕ списувала нічого — продане лишалось на складі назавжди;
- повторне «Видати ЗЧ» видавало всі рядки наряду ще раз;
- друга видаткова брала рядки наряду цілком — те саме продавалось двічі;
- видаткова з наряду, створеного із замовлення покупця, замовлення не закривала.

Тепер кожен наряд сам знає по кожному товару: замовлено (рядки), видано в цех, продано
(проведені видаткові) і вже списано зі складу (рухи до клієнта). Після кожного проведення,
повернення в чернетку чи скасування видаткової склад вирівнюється до проданого
(`_sync_parts_out`): спершу береться видане в цех за цим нарядом, решта — зі складу.
Звідси й звіт «Видано, але не продано» — це залишок у цеху по наряду.

Стан, а не подія: функція вирівнювання щоразу рахує «скільки мусить бути списано» з
документів і доводить до цього рухи. Тому повтор, скасування й повторне проведення не
множать рухів.
"""
from collections import defaultdict

from odoo import models, fields, api, _
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare, float_is_zero

from .res_config_settings import PARAM_SYNC_OFF  # noqa: E402  (вимикач: склад веде інша система)
from .uom_util import move_series_vals, uom_rounding  # noqa: E402  (одиниця виміру й рух складу в усіх серіях)
ZONE_NAME = 'Repair Zone'


def _rounding(product):
    return uom_rounding(product.uom_id)


class RepairOrderPartsIssue(models.Model):
    _inherit = 'repair.order'

    parts_excess_note = fields.Text(
        compute='_compute_parts_excess', string='Parts issued beyond the order',
        help='Parts issued to the workshop for this order in a larger quantity than the '
             'order lines have. They will not get into the delivery note: add them to the '
             'order or return them to the warehouse.')
    parts_issue_used = fields.Boolean(
        compute='_compute_parts_excess', string='Parts were issued to the workshop',
        help='At least one part of this order was issued to the workshop.')

    # ---------- де що лежить ----------
    def _parts_warehouse(self):
        self.ensure_one()
        return self.env['stock.warehouse'].search(
            [('company_id', '=', self.company_id.id)], limit=1)

    def _parts_zone(self, warehouse):
        """«Repair Zone» склада без створення (рахувати можна й без неї)."""
        if not warehouse:
            return self.env['stock.location']
        return self.env['stock.location'].search(
            [('name', '=', ZONE_NAME), ('location_id', '=', warehouse.view_location_id.id)],
            limit=1)

    @api.model
    def _parts_sync_enabled(self):
        return self.env['ir.config_parameter'].sudo().get_param(PARAM_SYNC_OFF) not in (
            'True', 'true', '1')

    # ---------- кількості по товару ----------
    def _parts_ordered(self):
        """Замовлено: рядки наряду зі складськими товарами, в одиниці товару."""
        self.ensure_one()
        res = defaultdict(float)
        for op in self.operations:
            product = op.product_id
            if not product or product.type == 'service' or not product.is_storable:
                continue
            qty = op.product_uom_qty
            if op.product_uom and op.product_uom != product.uom_id:
                qty = op.product_uom._compute_quantity(qty, product.uom_id)
            res[product] += qty
        return res

    def _parts_moves(self):
        """Рухи складу цього наряду: його переміщення й відвантаження замовлення-джерела."""
        self.ensure_one()
        Move = self.env['stock.move']
        moves = Move.search([('picking_id.source_repair_order_id', '=', self.id)])
        if self.source_sale_order_id:
            moves |= Move.search([('sale_line_id.order_id', '=', self.source_sale_order_id.id),
                                  ('picking_id.source_repair_order_id', '=', False)])
        return moves

    def _parts_stock_state(self):
        """По товару: видано в цех (нетто), лежить у цеху, списано до клієнта (нетто),
        чекає видачі (переміщення в цех ще не проведене)."""
        self.ensure_one()
        return self._parts_state_of(self._parts_moves(), self._parts_zone(self._parts_warehouse()))

    @staticmethod
    def _parts_state_of(moves, zone):
        """Те саме з готових рухів: значок «чекають запчастин» рахує багато нарядів одним запитом."""
        issued = defaultdict(float)
        in_zone = defaultdict(float)
        out = defaultdict(float)
        pending = defaultdict(float)
        for mv in moves:
            product = mv.product_id
            src, dest = mv.location_id, mv.location_dest_id
            if mv.state == 'cancel':
                continue
            if mv.state != 'done':
                if zone and dest == zone:
                    pending[product] += mv.product_qty
                continue
            qty = mv.product_qty
            if zone and dest == zone and src != zone:
                issued[product] += qty
                in_zone[product] += qty
            elif zone and src == zone and dest.usage == 'internal':
                issued[product] -= qty
                in_zone[product] -= qty
            elif dest.usage == 'customer':
                out[product] += qty
                if zone and src == zone:
                    in_zone[product] -= qty
                elif mv.sale_line_id and not mv.picking_id.source_repair_order_id:
                    # відвантажене замовленням покупця: видали клієнту ще до наряду
                    issued[product] += qty
            elif src.usage == 'customer':
                out[product] -= qty
                if mv.sale_line_id and not mv.picking_id.source_repair_order_id:
                    issued[product] -= qty
        return issued, in_zone, out, pending

    def _parts_sale_lines(self, states=('posted',)):
        """Рядки видаткових цього наряду (і рахунків його замовлення-джерела)."""
        self.ensure_one()
        AML = self.env['account.move.line']
        dom_common = [('display_type', '=', 'product'), ('product_id', '!=', False),
                      ('parent_state', 'in', list(states))]
        lines = AML.search(dom_common + [
            '|', ('move_id.source_repair_order_id', '=', self.id),
            ('move_id.reversed_entry_id.source_repair_order_id', '=', self.id)])
        if self.source_sale_order_id:
            lines |= AML.search(dom_common + [
                ('sale_line_ids.order_id', '=', self.source_sale_order_id.id)])
        return lines

    @staticmethod
    def _line_qty(line):
        product = line.product_id
        qty = line.quantity
        if line.product_uom_id and line.product_uom_id != product.uom_id:
            qty = line.product_uom_id._compute_quantity(qty, product.uom_id)
        return qty

    def _parts_sold(self, with_refunds=True):
        """Продано (проведені видаткові). Склад вирівнюється БЕЗ кредит-нот: кредит-нота
        буває й знижкою, а не поверненням товару, — повернення комірник оформлює сам."""
        self.ensure_one()
        res = defaultdict(float)
        for line in self._parts_sale_lines():
            # той самий відбір, що й у «замовлено»: робота з акта — не запчастина
            if line.product_id.type == 'service' or not line.product_id.is_storable:
                continue
            mtype = line.move_id.move_type
            if mtype == 'out_invoice':
                res[line.product_id] += self._line_qty(line)
            elif mtype == 'out_refund' and with_refunds:
                res[line.product_id] -= self._line_qty(line)
        return res

    # ---------- видача в цех: лише різниця ----------
    def _parts_to_issue(self):
        """Скільки ще видати: замовлено − видано − чекає видачі."""
        self.ensure_one()
        ordered = self._parts_ordered()
        issued, _in_zone, _out, pending = self._parts_stock_state()
        res = {}
        for product, qty in ordered.items():
            rest = qty - issued[product] - pending[product]
            if float_compare(rest, 0.0, precision_rounding=_rounding(product)) > 0:
                res[product] = rest
        return res

    def _format_parts_nothing_to_issue(self):
        """Чому видавати нічого: немає складських рядків — чи все вже видано / чекає."""
        self.ensure_one()
        if not self._parts_ordered():
            return _("Order %s has no stock parts to issue. Fill in the parts "
                     "lines with stocked products first.") % self.name
        waiting = self.picking_ids.filtered(
            lambda p: p.state not in ('done', 'cancel')
            and p.location_dest_id == self._parts_zone(self._parts_warehouse()))
        if waiting:
            return _("Every stock part of order %(name)s is already issued or waiting in "
                     "transfer %(pickings)s. Validate that transfer; to issue more, increase "
                     "the quantity in the order line first.") % {
                         'name': self.name, 'pickings': ", ".join(waiting.mapped('name'))}
        return _("Every stock part of order %s is already issued to the workshop. To issue "
                 "more, increase the quantity in the order line first.") % self.name

    # ---------- повернення невикористаного ----------
    def _parts_to_return(self):
        """Що повернути з цеху на склад: лежить у цеху понад те, що ще треба продати."""
        self.ensure_one()
        ordered = self._parts_ordered()
        _issued, in_zone, out, _pending = self._parts_stock_state()
        res = {}
        for product, qty in in_zone.items():
            need = max(ordered.get(product, 0.0) - out[product], 0.0)
            back = qty - need
            if float_compare(back, 0.0, precision_rounding=_rounding(product)) > 0:
                res[product] = back
        return res

    def _parts_picking(self, ptype, src, dest, quantities, validate=True, to_sale_lines=False):
        """Переміщення наряду з рядками `quantities` {товар: кількість}; проведене.
        `to_sale_lines` — прив'язати рухи до рядків замовлення-джерела: тоді замовлення
        бачить відвантажене (qty_delivered), як при штатному відвантаженні."""
        self.ensure_one()
        sale_lines = self.source_sale_order_id.order_line if to_sale_lines else False
        moves = []
        for product, qty in quantities.items():
            vals = {
                'product_id': product.id,
                'product_uom_qty': qty,
                'location_id': src.id,
                'location_dest_id': dest.id,
            }
            vals.update(move_series_vals(self.env, product))
            sol = sale_lines and sale_lines.filtered(lambda l: l.product_id == product)[:1]
            if sol:
                vals['sale_line_id'] = sol.id
            moves.append((0, 0, vals))
        picking = self.env['stock.picking'].create({
            'picking_type_id': ptype.id,
            'origin': self.name,
            'source_repair_order_id': self.id,
            'partner_id': self.partner_id.id,
            'location_id': src.id,
            'location_dest_id': dest.id,
            'move_ids': moves,
        })
        picking.action_confirm()
        self.env['adealer.doc.link'].link(self, picking, 'basis')
        if validate:
            for mv in picking.move_ids:
                mv.quantity = mv.product_uom_qty
                mv.picked = True
            # skip_sms: інакше «Склад — SMS» питає про повідомлення клієнтові з телефоном, і
            # переміщення лишається непроведеним. Те саме — з будь-яким іншим запитанням
            # при проведенні: рух повторює вже проведений документ, питати нема про що.
            picking = picking.with_context(
                skip_backorder=True, cancel_backorder=True, skip_sms=True)
            picking.button_validate()
            if picking.state != 'done':
                picking._action_done()
        return picking.with_context(self.env.context)

    def _parts_unfinished_out(self):
        """Переміщення «до клієнта» й «від клієнта» цього наряду, що лишились непроведеними."""
        return self.env['stock.picking'].search([
            ('source_repair_order_id', 'in', self.ids),
            ('state', 'not in', ('done', 'cancel')),
            '|', ('location_dest_id.usage', '=', 'customer'),
            ('location_id.usage', '=', 'customer')])

    def action_return_parts(self):
        """Повернути на склад запчастини, видані в цех понад потрібне наряду."""
        self.ensure_one()
        back = self._parts_to_return()
        if not back:
            raise UserError(_(
                "Nothing to return for order %s: every part in the workshop is still needed "
                "for the order lines. Return is for parts issued beyond the order: if a part "
                "is not needed, first reduce its quantity in the order line or remove the "
                "line, then return it.") % self.name)
        warehouse = self._parts_warehouse()
        zone = self._parts_zone(warehouse)
        ptype = warehouse.int_type_id or self.env['stock.picking.type'].search(
            [('code', '=', 'internal'), ('warehouse_id', '=', warehouse.id)], limit=1)
        picking = self._parts_picking(ptype, zone, warehouse.lot_stock_id, back, validate=False)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Return parts to the warehouse'),
            'res_model': 'stock.picking',
            'res_id': picking.id,
            'view_mode': 'form',
        }

    # ---------- списання проданого ----------
    def _sync_parts_out(self):
        """Довести рухи «до клієнта» до проданого: спершу з цеху (видане за цим нарядом),
        решта — зі складу; продаж зменшився (видаткову скасовано) — повернути на склад."""
        if not self._parts_sync_enabled():
            return
        customers = self.env.ref('stock.stock_location_customers', raise_if_not_found=False)
        for order in self:
            warehouse = order._parts_warehouse()
            if not warehouse or not customers:
                continue
            # непроведене списання не рахується списаним: без скасування кожен наступний
            # документ наряду створював би ще одне на ті самі запчастини
            order._parts_unfinished_out().action_cancel()
            zone = order._parts_zone(warehouse)
            sold = order._parts_sold(with_refunds=False)
            _issued, in_zone, out, _pending = order._parts_stock_state()
            from_zone, from_stock, back = {}, {}, {}
            for product in set(sold) | set(out):
                if not product.is_storable:
                    continue
                rnd = _rounding(product)
                diff = sold.get(product, 0.0) - out.get(product, 0.0)
                if float_is_zero(diff, precision_rounding=rnd):
                    continue
                if diff > 0:
                    take = min(diff, max(in_zone.get(product, 0.0), 0.0)) if zone else 0.0
                    if float_compare(take, 0.0, precision_rounding=rnd) > 0:
                        from_zone[product] = take
                    rest = diff - take
                    if float_compare(rest, 0.0, precision_rounding=rnd) > 0:
                        from_stock[product] = rest
                else:
                    back[product] = -diff
            ptype_out = warehouse.out_type_id
            ptype_in = warehouse.in_type_id
            if from_zone:
                order._parts_picking(ptype_out, zone, customers, from_zone, to_sale_lines=True)
            if from_stock:
                order._parts_picking(ptype_out, warehouse.lot_stock_id, customers, from_stock,
                                     to_sale_lines=True)
            if back:
                order._parts_picking(ptype_in, customers, warehouse.lot_stock_id, back,
                                     to_sale_lines=True)

    # ---------- попередження: видано понад наряд ----------
    def _parts_excess(self):
        self.ensure_one()
        ordered = self._parts_ordered()
        issued, _in_zone, _out, _pending = self._parts_stock_state()
        res = []
        for product, qty in issued.items():
            if float_compare(qty, ordered.get(product, 0.0),
                             precision_rounding=_rounding(product)) > 0:
                res.append((product, qty, ordered.get(product, 0.0)))
        return res

    @api.depends('operations.product_uom_qty', 'operations.product_id')
    def _compute_parts_excess(self):
        for order in self:
            if not order.id:
                order.parts_excess_note = False
                order.parts_issue_used = False
                continue
            issued = order._parts_stock_state()[0]
            order.parts_issue_used = any(q for q in issued.values())
            excess = order._parts_excess()
            order.parts_excess_note = "\n".join(
                _("• %(product)s: issued %(issued)s, in the order %(ordered)s") % {
                    'product': p.display_name, 'issued': i, 'ordered': o}
                for p, i, o in excess) or False

    def action_repair_end(self):
        """Перед закриттям наряду: видане в цех понад рядки наряду до видаткової не потрапить.
        Не блокуємо — питаємо (майстер з переліком), бо буває, що так і задумано."""
        if not self.env.context.get('adealer_parts_checked'):
            excess = self.filtered(lambda o: o._parts_excess())
            if excess:
                wizard = self.env['adealer.parts.excess.wizard'].create({
                    'repair_ids': [(6, 0, self.ids)],
                    'note': "\n\n".join(
                        "%s\n%s" % (o.display_name, o.parts_excess_note) for o in excess),
                })
                return {
                    'type': 'ir.actions.act_window',
                    'name': _('Parts issued beyond the order'),
                    'res_model': 'adealer.parts.excess.wizard',
                    'res_id': wizard.id,
                    'view_mode': 'form',
                    'target': 'new',
                }
        return super().action_repair_end()


class RepairLinePartsIssue(models.Model):
    _inherit = 'repair.line'

    qty_issued = fields.Float(
        'Issued', compute='_compute_parts_qty', digits='Product Unit',
        help='Issued to the workshop for this order (parts only). Several lines of the same '
             'part share the total in line order.')
    qty_sold = fields.Float(
        'Sold', compute='_compute_parts_qty', digits='Product Unit',
        help='Sold in posted delivery notes of this order, less credit notes (parts only).')

    @api.depends('product_id', 'product_uom_qty', 'repair_id')
    def _compute_parts_qty(self):
        self.qty_issued = 0.0
        self.qty_sold = 0.0
        for order in self.repair_id:
            if not order.id:
                continue
            issued = dict(order._parts_stock_state()[0])
            sold = dict(order._parts_sold())
            lines = order.operations.filtered(
                lambda l: l.product_id and l.product_id.type != 'service'
                and l.product_id.is_storable).sorted('id')
            last = {}
            for line in lines:
                last[line.product_id] = line
            for line in lines:
                product = line.product_id
                want = line.product_uom_qty
                if line.product_uom and line.product_uom != product.uom_id:
                    want = line.product_uom._compute_quantity(want, product.uom_id)
                for store, field in ((issued, 'qty_issued'), (sold, 'qty_sold')):
                    have = store.get(product, 0.0)
                    part = have if last[product] == line else min(have, want)
                    store[product] = have - part
                    if line in self:
                        line[field] = part


class AccountMovePartsIssue(models.Model):
    _inherit = 'account.move'

    repair_doc_kind = fields.Selection(
        [('proforma', 'Invoice (proforma)'), ('goods', 'Delivery note'),
         ('services', 'Act')], string='Document of the order', copy=False,
        help='Which document of the repair order this is. A proforma invoice does not '
             'sell anything until posted; a delivery note sells the parts.')

    def _parts_orders(self):
        return (self.source_repair_order_id
                | self.reversed_entry_id.source_repair_order_id).filtered('id')

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        posted._parts_orders()._sync_parts_out()
        return posted

    def button_draft(self):
        orders = self._parts_orders()
        res = super().button_draft()
        orders._sync_parts_out()
        return res

    def button_cancel(self):
        orders = self._parts_orders()
        res = super().button_cancel()
        orders._sync_parts_out()
        return res


class PartsExcessWizard(models.TransientModel):
    _name = 'adealer.parts.excess.wizard'
    _description = 'Parts issued beyond the order'

    repair_ids = fields.Many2many('repair.order', string='Repair orders',
                                  help='The orders being finished.')
    note = fields.Text('What was issued beyond the order', readonly=True,
                       help='Parts issued to the workshop in a larger quantity than the order '
                            'lines have. Without a fix they stay in the workshop unsold.')

    def action_finish_anyway(self):
        return self.repair_ids.with_context(adealer_parts_checked=True).action_repair_end()
