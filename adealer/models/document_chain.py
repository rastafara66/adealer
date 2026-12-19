# -*- coding: utf-8 -*-
"""Ланцюжок документів «ввод на підставі» from наряду (repair.order):
- Invoice (проформа, товари+послуги) — account.move, чернетка (без проводок).
- Delivery note (товари) — account.move, проводить дохід to товарах.
- Act of completed works (послуги) — account.move, проводить дохід to послугах.
- Issue parts from stock — stock.picking (відвантаження, «кладовщик видає»).
Кожен документ тримає посилання на наряд-джерело (subordination).
"""
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare

from .error_report import report_errors
from .uom_util import uom_rounding


class AccountMove(models.Model):
    _inherit = 'account.move'

    source_repair_order_id = fields.Many2one(
        'repair.order', string='Source order', copy=False, index=True,
        help='The repair order this document was created from')


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    source_repair_order_id = fields.Many2one(
        'repair.order', string='Source order', copy=False, index=True,
                                             help='The repair order this transfer was made for.')


class RepairOrderChain(models.Model):
    _inherit = 'repair.order'

    # compute=None: в Odoo 20 однойменне поле ядра обчислюване (рахунки замовлення покупця, на всю
    # пачку нарядів разом) — з успадкованим compute документи переходили до іншого наряду.
    invoice_ids = fields.One2many(
        'account.move', 'source_repair_order_id', string='Invoices/Delivery notes/Acts',
        compute=None,
                                  help='Invoices, delivery notes and acts created from this repair order.')
    invoice_count = fields.Integer(compute='_compute_chain_counts',
                                   help='How many invoices, delivery notes and acts this repair order has.')
    picking_ids = fields.One2many(
        'stock.picking', 'source_repair_order_id', string='Shipping',
                                  help='Stock transfers made for this repair order.')
    picking_count = fields.Integer(compute='_compute_chain_counts',
                                   help='How many stock transfers this repair order has.')

    @api.depends('invoice_ids', 'picking_ids')
    def _compute_chain_counts(self):
        for order in self:
            order.invoice_count = len(order.invoice_ids)
            order.picking_count = len(order.picking_ids)

    # ---------- рахунки / видаткові / акти (account.move) ----------
    def _chain_billed(self):
        """Що вже є в документах продажу наряду, по товару (в одиниці рядка документа):
        проведені видаткові й акти мінус кредит-ноти, плюс ще не проведені видаткові й
        акти. Проформа («Рахунок») нічого не продає, поки її не провели."""
        self.ensure_one()
        res = {}
        for line in self._parts_sale_lines(states=('posted', 'draft')):
            move = line.move_id
            if move.state == 'draft' and move.repair_doc_kind not in ('goods', 'services'):
                continue
            sign = -1 if move.move_type == 'out_refund' else 1
            res[line.product_id] = res.get(line.product_id, 0.0) + sign * line.quantity
        return res

    def _chain_invoice_lines(self, mode):
        """mode: 'goods' | 'services' | 'all'.

        🔴 Видаткова й акт беруть лише РІЗНИЦЮ «у наряді − уже в документах» (18.12.2026):
        до того друга видаткова брала рядки цілком, і те саме продавалось двічі.
        Проформа ('all') — завжди весь наряд: це рахунок на оплату, а не продаж."""
        self.ensure_one()
        billed = dict(self._chain_billed()) if mode != 'all' else {}
        sale_lines = self.source_sale_order_id.order_line
        lines = []
        for op in self.operations:
            if not op.product_id:
                continue
            is_service = op.product_id.type == 'service'
            if mode == 'goods' and is_service:
                continue
            if mode == 'services' and not is_service:
                continue
            qty = op.product_uom_qty
            if mode != 'all':
                done = billed.get(op.product_id, 0.0)
                take = min(max(done, 0.0), qty)
                billed[op.product_id] = done - take
                qty -= take
                if float_compare(qty, 0.0, precision_rounding=(
                        uom_rounding(op.product_id.uom_id))) <= 0:
                    continue
            vals = {
                'product_id': op.product_id.id,
                'quantity': qty,
                'price_unit': op.price_unit,
                'discount': op.discount,
                'tax_ids': [(6, 0, op.tax_id.ids)],
            }
            if op.product_uom:
                vals['product_uom_id'] = op.product_uom.id
            # Наряд із замовлення покупця: рядок видаткової закриває рядок замовлення, інакше
            # замовлення назавжди лишається «до виставлення рахунку».
            sol = sale_lines.filtered(lambda s: s.product_id == op.product_id)[:1]
            if sol and mode != 'all':
                vals['sale_line_ids'] = [(6, 0, sol.ids)]
            lines.append((0, 0, vals))
        return lines

    def _build_chain_move(self, mode, label, post=False, silent=False):
        """Створити account.move (out_invoice) на підставі наряду.
        silent=True — не кидати помилку, якщо немає рядків (для авто-проведення).
        post=True — одразу провести. Повертає move (або порожній, якщо silent і нема рядків)."""
        self.ensure_one()
        if not self.partner_id:
            if silent:
                return self.env['account.move']
            raise UserError(_("No customer is specified on order %s. Fill in the "
                              "customer first: the document is issued to them.") % self.name)
        lines = self._chain_invoice_lines(mode)
        if not lines:
            if silent:
                return self.env['account.move']
            if mode != 'all' and self._chain_invoice_lines('all'):
                raise UserError(_(
                    "Everything on order %(name)s for the '%(label)s' document is already in "
                    "its documents: %(docs)s. A second document would sell the same lines "
                    "twice. To sell more, add the lines to the order first.") % {
                        'name': self.name, 'label': label,
                        'docs': ", ".join(self.invoice_ids.filtered(
                            lambda m: m.state != 'cancel').mapped('display_name')) or '—'})
            raise UserError(
                _("Order %(name)s has no lines for the '%(label)s' document. Fill in "
                  "the matching lines (parts for a delivery note, labour for an act) "
                  "first.") % {
                    'name': self.name, 'label': label})
        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.partner_id.id,
            'invoice_origin': self.name,
            'ref': '%s %s' % (label, self.name),
            'source_repair_order_id': self.id,
            'repair_doc_kind': {'all': 'proforma', 'goods': 'goods',
                                'services': 'services'}[mode],
            'invoice_line_ids': lines,
        })
        # 🔴 Зв'язок пишемо ТУТ, а не лише типованим полем. Інакше структура
        # підпорядкованості наповнюється лише імпортом з 1С, а документ,
        # заведений у нас руками, у неї не потрапляє.
        self.env['adealer.doc.link'].link(self, move, 'basis')
        if post:
            move.action_post()
        return move

    def _create_chain_invoice(self, mode, label):
        move = self._build_chain_move(mode, label)
        return {
            'type': 'ir.actions.act_window',
            'name': label,
            'res_model': 'account.move',
            'res_id': move.id,
            'view_mode': 'form',
        }

    @report_errors('chain_create_invoice')
    def action_create_rakhunok(self):
        """Invoice (проформа, товари+послуги) — лишається чернеткою."""
        return self._create_chain_invoice('all', _("Invoice"))

    @report_errors('chain_create_delivery_note')
    def action_create_vydatkova(self):
        """Delivery note (товари) — проводить дохід to товарах."""
        return self._create_chain_invoice('goods', _("Delivery note"))

    @report_errors('chain_create_act')
    def action_create_akt(self):
        """Act of completed works (послуги) — проводить дохід to послугах."""
        return self._create_chain_invoice('services', _("Act"))

    def action_view_invoices(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': _('Invoices/Delivery notes/Acts'),
            'res_model': 'account.move',
            'domain': [('source_repair_order_id', '=', self.id)],
        }
        if self.invoice_count == 1:
            action.update(view_mode='form', res_id=self.invoice_ids.id)
        else:
            action.update(view_mode='list,form')
        return action

    # ---------- видача ЗЧ у цех: внутрішнє переміщення (для нового наряду) ----------
    def _service_location(self, warehouse):
        """Внутрішня локація «Repair Zone» для видачі ЗЧ у цех.
        Створюється за потреби (аналог 1С внутрішнього переміщення в цех)."""
        Loc = self.env['stock.location']
        loc = Loc.search([('name', '=', 'Repair Zone'),
                          ('location_id', '=', warehouse.view_location_id.id)], limit=1)
        if not loc:
            loc = Loc.create({
                'name': 'Repair Zone',
                'usage': 'internal',
                'location_id': warehouse.view_location_id.id,
                'company_id': warehouse.company_id.id,
            })
        return loc

    def _issue_parts_picking(self):
        """Внутрішнє переміщення складських ЗЧ наряду зі складу в ремонтну зону
        (створюється і проводиться для нового наряду). Повертає picking або False."""
        self.ensure_one()
        # 🔴 Лише те, що ще не видано і не чекає в непроведеному переміщенні (18.12.2026):
        # до того кожне натискання видавало всі рядки наряду ще раз.
        to_issue = self._parts_to_issue()
        if not to_issue:
            return False
        warehouse = self.env['stock.warehouse'].search(
            [('company_id', '=', self.company_id.id)], limit=1)
        if not warehouse:
            raise UserError(_("No warehouse found for the company. Create one in "
                              "Inventory > Configuration > Warehouses first."))
        ptype = warehouse.int_type_id or self.env['stock.picking.type'].search(
            [('code', '=', 'internal'), ('warehouse_id', '=', warehouse.id)], limit=1)
        if not ptype:
            raise UserError(_("'Internal transfer' type is not configured on the warehouse. "
                              "Open the warehouse and set its internal transfer type."))
        src = warehouse.lot_stock_id
        dest = self._service_location(warehouse)
        return self._parts_picking(ptype, src, dest, to_issue, validate=False)

    @report_errors('chain_issue_parts')
    def action_issue_parts(self):
        """Видати ЗЧ у цех (внутрішнє переміщення) — на підставі наряду."""
        self.ensure_one()
        picking = self._issue_parts_picking()
        if not picking:
            raise UserError(self._format_parts_nothing_to_issue())
        return {
            'type': 'ir.actions.act_window',
            'name': _('Issue parts to the workshop'),
            'res_model': 'stock.picking',
            'res_id': picking.id,
            'view_mode': 'form',
        }

    # ---------- проведення наряду (Відремонтовано → авто віддали клієнту) ----------
    def _autopost_docs_enabled(self):
        return self.env['ir.config_parameter'].sudo().get_param(
            'adealer.autopost_repair_docs', 'False') in ('True', 'true', '1', True)

    @report_errors('chain_repair_end_autopost')
    def action_repair_end(self):
        """Проведення наряду (авто віддали клієнту): якщо в налаштуваннях увімкнено
        авто-режим — формуємо реалізацію: Act (послуги) + Delivery note (товари)."""
        res = super().action_repair_end()
        if not self._autopost_docs_enabled():
            return res
        for order in self:
            if order.state != 'done' or order.invoice_ids:
                continue
            akt = order._build_chain_move('services', _("Act"), post=True, silent=True)
            vyd = order._build_chain_move('goods', _("Delivery note"), post=True, silent=True)
            parts = ["%s — %.2f %s" % (m.name, m.amount_total, m.currency_id.symbol or '')
                     for m in (akt + vyd) if m]
            if parts:
                order.message_post(body=_(
                    "Repair order posted (sold to customer): %s.") % "; ".join(parts))
        return res

    def action_view_source_order(self):
        """Open order покупця, на підставі якого створено наряд."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sale order'),
            'res_model': 'sale.order',
            'res_id': self.source_sale_order_id.id,
            'view_mode': 'form',
        }

    def action_view_pickings(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': _('Shipping'),
            'res_model': 'stock.picking',
            'domain': [('source_repair_order_id', '=', self.id)],
        }
        if self.picking_count == 1:
            action.update(view_mode='form', res_id=self.picking_ids.id)
        else:
            action.update(view_mode='list,form')
        return action
