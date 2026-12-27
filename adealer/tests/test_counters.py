# -*- coding: utf-8 -*-
"""Counters in the top bar: the number is the list behind it, red means the time has passed."""
from datetime import timedelta
from unittest.mock import patch

from odoo import SUPERUSER_ID, api, fields
from odoo.tests import TransactionCase, new_test_user, tagged


class CountersCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, lang='en_US', tracking_disable=True))
        cls.Counters = cls.env['adealer.counters']
        cls.partner = cls.env['res.partner'].create({'name': 'Counter customer'})
        cls.now = fields.Datetime.now()
        cls.env['ir.config_parameter'].sudo().set_param('adealer.hide_counters', False)
        cls.env['ir.config_parameter'].sudo().set_param('adealer.parts_stock_sync_off', False)

    def _one(self, key, env=None):
        items = (env or self.env)['adealer.counters'].get_counters()
        return next((item for item in items if item['key'] == key), None)

    def _listed(self, key):
        action = self.Counters.open_counter(key)
        return self.env[action['res_model']].search(action['domain'])


@tagged('post_install', '-at_install')
class TestCounters(CountersCase):

    def test_every_number_equals_its_list(self):
        items = self.Counters.get_counters()
        self.assertEqual([i['key'] for i in items][:5], ['leads', 'bookings', 'repairs', 'parts', 'purchases'])
        for item in items:
            self.assertTrue(item['icon'], item['key'])
            if item['count'] < 100:
                self.assertEqual(len(self._listed(item['key'])), item['count'], item['key'])
            action = self.Counters.open_counter(item['key'])
            self.assertIn('Nothing is waiting', action['help'])
            self.assertTrue(action['views'][0][0], 'own list for %s' % item['key'])
            self.env[action['res_model']].get_view(action['views'][0][0], 'list')

    def test_lead_nobody_has_taken(self):
        Lead = self.env['crm.lead']
        before = self._one('leads')['count']
        free = Lead.create({'name': 'From the site', 'user_id': False})
        robot = Lead.create({'name': 'Brought by the scheduler', 'user_id': SUPERUSER_ID})
        taken = Lead.create({'name': 'Mine', 'user_id': self.env.ref('base.user_admin').id})
        self.assertEqual(self._one('leads')['count'], before + 2)
        self.assertEqual(self._listed('leads') & (free | robot | taken), free | robot)
        self.env.flush_all()
        self.env.cr.execute("UPDATE crm_lead SET create_date = create_date - interval '2 days' WHERE id = %s", [free.id])
        self.env.invalidate_all()
        item = self._one('leads')
        self.assertEqual(item['tone'], 'late')
        self.assertIn('overdue: ', item['title'])
        user = new_test_user(self.env, login='counter_seller', groups='base.group_user')
        free.with_user(user).action_adealer_take()
        self.assertEqual(free.user_id, user)
        self.assertNotIn(free, self._listed('leads'))

    def test_bookings_of_today_only(self):
        self.env['adealer.service.booking'].search([]).state = 'cancel'
        self.assertEqual(self._one('bookings')['text'], '')
        start, end = self.Counters._today_bounds()
        Booking = self.env['adealer.service.booking']

        def booking(when, **kw):
            return Booking.create({'appointment_datetime': when, 'partner_id': self.partner.id, **kw})
        first = booking(start)
        last = booking(end - timedelta(minutes=1), state='confirmed')
        booking(start - timedelta(minutes=1))
        booking(end)
        booking(start, state='arrived')
        self.assertEqual(self._listed('bookings'), first | last)
        self.assertEqual(self._one('bookings')['count'], 2)
        with patch.object(fields.Datetime, 'now', lambda: start - timedelta(seconds=1)):
            self.assertEqual(self._one('bookings')['tone'], 'wait')
        with patch.object(fields.Datetime, 'now', lambda: start + timedelta(minutes=5)):
            self.assertEqual(self._one('bookings')['tone'], 'late')

    def test_today_is_the_day_of_the_person(self):
        self.env.user.tz = 'Pacific/Auckland'
        start, end = self.Counters._today_bounds()
        self.assertEqual(end - start, timedelta(days=1))
        self.assertIn(start.hour, (11, 12), 'midnight in Auckland is noon or 11 a.m. UTC the day before')

    def test_repair_past_the_planned_date(self):
        start = self.Counters._today_bounds()[0]
        vals = {'partner_id': self.partner.id}
        Repair = self.env['repair.order']
        before = self._one('repairs')['count']
        late = Repair.create({**vals, 'schedule_date': start - timedelta(days=2)})
        today = Repair.create({**vals, 'schedule_date': start + timedelta(minutes=1)})
        self.assertEqual(self._one('repairs')['count'], before, 'New orders are not in work yet')
        for order in late, today:
            order.action_validate()
        self.assertEqual(self._one('repairs')['count'], before + 1)
        self.assertIn(late, self._listed('repairs'))
        self.assertEqual(self._one('repairs')['tone'], 'late')

    def test_debts_only_without_aktiv(self):
        """«Актив» shows the very same counter itself."""
        self.assertEqual(self._one('debts') is None, 'l10n_ua.counters' in self.env)

    def test_can_be_switched_off(self):
        settings = self.env['res.config.settings'].create({})
        self.assertTrue(settings.adealer_counters, 'shown unless switched off')
        settings.adealer_counters = False
        settings.set_values()
        self.assertEqual(self.Counters.get_counters(), [])
        self.assertFalse(self.env['res.config.settings'].create({}).adealer_counters)

    def test_hidden_section_hides_its_icons(self):
        self.env.ref('adealer.menu_maintenance').active = False
        keys = [item['key'] for item in self.Counters.get_counters()]
        self.assertFalse({'bookings', 'repairs', 'parts'} & set(keys))
        self.assertIn('purchases', keys)

    def test_any_model_may_bring_a_counter(self):
        """Paid add-ons describe a counter on their own model and do not touch ours."""
        @api.model
        def extra(model):
            return [{'key': 'extra', 'sequence': 1, 'title': 'Extra', 'icon': 'M0 0', 'model': 'res.partner',
                     'domain': [('id', '=', self.partner.id)], 'late': True}]
        with patch.object(self.env.registry['adealer.workplace'], '_dealer_counters', extra, create=True):
            item = self.Counters.get_counters()[0]
            self.assertEqual((item['key'], item['text'], item['tone'], item['title']), ('extra', '1', 'late', 'Extra: 1'))
            self.assertEqual(self._listed('extra'), self.partner)

    def test_unknown_icon_and_long_number(self):
        self.assertFalse(self.Counters.open_counter('no such'))
        self.assertEqual((self.Counters._counter_text(99), self.Counters._counter_text(100)), ('99', '99+'))


@tagged('post_install', '-at_install')
class TestPartsWaiting(CountersCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.shelf = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id
        cls.part, cls.other = cls.env['product.product'].create([
            {'name': name, 'type': 'consu', 'is_storable': True, 'list_price': 100}
            for name in ('Counter brake pads', 'Counter filter')])
        cls.soon = cls.now + timedelta(days=3)

    def _stock(self, qty, product=None):
        self.env['stock.quant']._update_available_quantity(product or self.part, self.shelf, qty)

    def _order(self, qty=1, product=None, **kw):
        return self.env['repair.order'].create({
            'partner_id': self.partner.id, 'schedule_date': self.soon,
            'operations': [(0, 0, {'product_id': (product or self.part).id, 'product_uom_qty': qty, 'price_unit': 1})],
            **kw})

    def _waiting(self, *orders):
        self.env.invalidate_all()
        orders = self.env['repair.order'].union(*orders)
        listed = self._listed('parts') & orders
        self.assertEqual(listed, orders.filtered('parts_waiting'), 'the field and its search agree')
        self.assertEqual(self.env['repair.order'].search([('parts_waiting', '=', False), ('id', 'in', orders.ids)]),
                         orders - listed)
        return listed

    def _purchase(self, days, qty=5):
        order = self.env['purchase.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': self.part.id, 'product_qty': qty, 'price_unit': 1,
                                   'date_planned': self.now + timedelta(days=days)})]})
        order.button_confirm()
        order.order_line.date_planned = self.now + timedelta(days=days)
        return order

    def test_names_what_is_missing(self):
        self._stock(1)
        order = self._order(3)
        self.assertEqual(self._waiting(order), order)
        self.assertEqual(order.parts_missing_note, 'Counter brake pads — 2')
        self.env['res.lang'].search([('code', '=', 'en_US')]).decimal_point = ','
        order.operations.product_uom_qty = 3.5
        self.env.invalidate_all()
        self.assertEqual(order.parts_missing_note, 'Counter brake pads — 2,5')
        order.operations.product_uom_qty = 3
        self.assertFalse(order.parts_expected)
        self.assertFalse(order.parts_supply_late)
        self._stock(2)
        self.assertFalse(self._waiting(order))

    def test_one_part_does_not_serve_two_orders(self):
        self._stock(1)
        later = self._order(schedule_date=self.soon + timedelta(days=1))
        earlier = self._order()
        self.assertEqual(self._waiting(earlier, later), later)
        later.action_validate()
        self.assertEqual(self._waiting(earlier, later), earlier, 'the order in work goes first')

    def test_issued_parts_are_not_missing(self):
        self._stock(2)
        order = self._order(2)
        picking = order._issue_parts_picking()
        picking.action_assign()
        self.assertFalse(self._waiting(order), 'reserved for this very order')
        self.assertTrue(self._waiting(self._order()), 'and for nobody else')
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        picking.button_validate()
        self.assertFalse(self._waiting(order), 'lies in the workshop')

    def test_late_supply(self):
        order = self._order()
        purchase = self._purchase(days=2)
        self.assertEqual(self._waiting(order), order)
        self.assertEqual(order.parts_expected, purchase.order_line.date_planned)
        self.assertFalse(order.parts_supply_late, 'arrives a day before the car')
        purchase.order_line.date_planned = self.now + timedelta(days=5)
        self.env.invalidate_all()
        self.assertTrue(order.parts_supply_late, 'arrives after the car')
        purchase.order_line.date_planned = self.now - timedelta(days=1)
        self.env.invalidate_all()
        self.assertTrue(order.parts_supply_late, 'the supplier has missed the date')
        self.assertIn(order, self.env['repair.order'].search([('parts_supply_late', '=', True)]))
        self.assertEqual(self._one('parts')['tone'], 'late')

    def test_planned_date_has_come(self):
        order = self._order(schedule_date=self.now - timedelta(hours=1))
        self.assertEqual(self._waiting(order), order)
        self.assertTrue(order.parts_supply_late)

    def test_forgotten_draft_and_finished_order_do_not_wait(self):
        old = self._order(schedule_date=self.now - timedelta(days=60))
        cancelled = self._order()
        cancelled.action_repair_cancel()
        self.assertFalse(self._waiting(old, cancelled))

    def test_stock_kept_by_another_system(self):
        order = self._order()
        self.assertEqual(self._waiting(order), order)
        self.env['ir.config_parameter'].sudo().set_param('adealer.parts_stock_sync_off', True)
        self.env.invalidate_all()
        self.assertFalse(order.parts_waiting)
        self.assertFalse(self.env['repair.order'].search([('parts_waiting', '=', True)]))
        self.assertIsNone(self._one('parts'), 'an icon that can never show anything is not needed')

    def test_purchase_past_the_delivery_date(self):
        waiting = self._purchase(days=5)
        late = self._purchase(days=-3)
        self.assertEqual(self._listed('purchases') & (waiting | late), late)
        self.assertEqual(self._one('purchases')['tone'], 'late')
        for move in late.picking_ids.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        late.picking_ids.button_validate()
        self.assertNotIn(late, self._listed('purchases'))
