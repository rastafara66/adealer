# -*- coding: utf-8 -*-
"""Icons with counters in the top bar: how many documents wait for a person.

Each icon is a number and the list behind it. Both come from ONE description of
the counter (its `domain`), so "5" on the icon can never open a list of six.

One request for all icons (`get_counters`). Any model may bring its own counters:
it only has to define

    @api.model
    def _dealer_counters(self):
        return [{'key': ..., 'sequence': ..., 'title': ..., 'icon': ..., 'model': ...,
                 'domain': [...], 'late': [...]}]

🔴 Paid add-ons do exactly that on their OWN models instead of inheriting
`adealer.counters`: with an older core on disk `_inherit` of a model that does not
exist yet stops the whole database, while a method nobody calls costs nothing.

Keys of a counter:
* `icon` — the `d` of one SVG path in a 24×24 box, drawn with a line, not filled;
* `domain` — what is counted and what the list shows;
* `late` — the part of it past its time, a full domain; `True` — all of it;
* `menu` — xmlid of a menu section: hidden in the settings, it hides its icons too;
* `view` — xmlid of the list view (without it — the usual list of the model);
* `context` — extra context of the list.

Everything is counted with the rights of the person (no `sudo`) and for the
companies picked in the top bar, exactly like the list.
"""
from datetime import datetime, time, timedelta

import pytz
from markupsafe import Markup

from odoo import SUPERUSER_ID, _, api, fields, models

#: Inverted on purpose: no parameter means the icons are shown — also in a
#: database upgraded from a version that did not have them.
#: Lives in res_config_settings (loaded first), see the note there.
from .res_config_settings import PARAM_HIDE_COUNTERS

#: The icon says "99+" from here on, so there is no point in counting further.
LIMIT = 100

ICONS = {
    # a person and a plus: somebody new
    'leads': 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-6.5 7-6.5 1.6 0 3.1.4 4.3 1.1M18 14v7M14.5 17.5h7',
    # a calendar and a clock
    'bookings': 'M12 20H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2v4M3 9h17M7.5 2v4M15.5 2v4'
                'M17.5 22a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9zM17.5 15.3v2.4l1.5 1',
    # a wrench
    'repairs': 'M14.7 6.3a4.5 4.5 0 0 0-6 5.6L3 17.6V21h3.4l5.7-5.7a4.5 4.5 0 0 0 5.6-6l-3 3-2.7-.6-.6-2.7z',
    # a box
    'parts': 'M12 3l8 4.3v9.4L12 21l-8-4.3V7.3zM4 7.3l8 4.4 8-4.4M12 11.7V21M8 5.2l8 4.3',
    # a truck
    'purchases': 'M2 6h11v10H2zM13 9.5h4.5L21 13v3h-8zM6 19.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4z'
                 'M17 19.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4z',
    # a coin and a clock
    'debts': 'M9 10.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM3 20c0-3.6 2.6-6 6-6 .8 0 1.6.1 2.3.4'
             'M17 21a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9zM17 14.2v2.5l1.6 1',
}


class DealerCounters(models.AbstractModel):
    _name = 'adealer.counters'
    _description = '3A-dealer: counters in the top bar'

    # ------------------------------------------------------------------
    # For the top bar
    # ------------------------------------------------------------------
    @api.model
    def get_counters(self):
        """The icons in the order they are shown: [{key, title, count, text, tone, icon}]."""
        if self.env['ir.config_parameter'].sudo().get_param(PARAM_HIDE_COUNTERS) in ('True', 'true', '1'):
            return []
        return [self._counter_view(item) for item in self._counters()]

    @api.model
    def open_counter(self, key):
        """The list behind the icon: the same documents as in the number."""
        item = next((item for item in self._counters() if item['key'] == key), None)
        if not item:
            return False
        view = item.get('view') and self.env.ref(item['view'], raise_if_not_found=False)
        return {
            'type': 'ir.actions.act_window',
            'name': item['title'],
            'res_model': item['model'],
            'views': [(view.id if view else False, 'list'), (False, 'form')],
            'view_mode': 'list,form',
            'domain': item['domain'],
            'context': dict(item.get('context') or {}, create=False),
            'target': 'current',
            'help': self._counter_empty(),
        }

    def _counter_view(self, item):
        count = self._count(item['model'], item['domain'])
        late = item.get('late') or 0
        if late is True:
            late = count
        elif late:
            late = count and self._count(item['model'], late)
        title = '%s: %s' % (item['title'], self._counter_text(count))
        if late and item.get('late') is not True:
            title += _(', overdue: %s', self._counter_text(late))
        return {
            'key': item['key'],
            'title': title,
            'count': count,
            'text': self._counter_text(count) if count else '',
            'tone': 'late' if late else 'wait',
            'icon': item['icon'],
        }

    def _counter_text(self, count):
        return '%d+' % (LIMIT - 1) if count >= LIMIT else str(count)

    def _count(self, model, domain):
        return self.env[model].search_count(domain, limit=LIMIT)

    def _counter_empty(self):
        """An empty list behind an icon is good news, not a broken page."""
        return Markup('<p class="o_view_nocontent_smiling_face">%s</p><p>%s</p>') % (
            _('Nothing is waiting'),
            _('As soon as a document needs attention, the icon shows how many there are.'))

    # ------------------------------------------------------------------
    # What is counted
    # ------------------------------------------------------------------
    def _counters(self):
        """Descriptions of all the counters this person may see, in order."""
        items = []
        for name, model_class in self.env.registry.items():
            if getattr(model_class, '_dealer_counters', None):
                items += self.env[name]._dealer_counters()
        return sorted((item for item in items if self._counter_allowed(item)), key=lambda item: item['sequence'])

    def _counter_allowed(self, item):
        if not self.env[item['model']].has_access('read'):
            return False
        menu = item.get('menu') and self.env.ref(item['menu'], raise_if_not_found=False)
        return not menu or menu.sudo().active

    @api.model
    def _today_bounds(self):
        """Start of today and of tomorrow for this person, as stored (UTC)."""
        zone = pytz.timezone(self.env.user.tz or 'UTC')
        today = fields.Date.context_today(self)
        return tuple(
            zone.localize(datetime.combine(day, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
            for day in (today, today + timedelta(days=1)))

    @api.model
    def _dealer_counters(self):
        """Counters of the free core."""
        now = fields.Datetime.now()
        start, end = self._today_bounds()
        companies = ('company_id', 'in', self.env.companies.ids)
        # A lead brought in by the scheduler is written on OdooBot: nobody has taken it either.
        leads = [('user_id', 'in', (False, SUPERUSER_ID)), ('stage_id.is_won', '=', False),
                 ('company_id', 'in', [False] + self.env.companies.ids)]
        bookings = [('state', 'in', ('draft', 'confirmed')), ('appointment_datetime', '>=', start),
                    ('appointment_datetime', '<', end), companies]
        items = [
            {'key': 'leads', 'sequence': 10, 'title': _('New leads nobody has taken'), 'model': 'crm.lead',
             'domain': leads, 'late': leads + [('create_date', '<', now - timedelta(days=1))],
             'view': 'adealer.view_counter_lead_list'},
            {'key': 'bookings', 'sequence': 20, 'title': _('Service bookings for today, not arrived yet'),
             'model': 'adealer.service.booking', 'menu': 'adealer.menu_maintenance',
             'domain': bookings, 'late': bookings + [('appointment_datetime', '<', now)],
             'view': 'adealer.view_counter_booking_list'},
            {'key': 'repairs', 'sequence': 30, 'title': _('Repair orders past the planned date'),
             'model': 'repair.order', 'menu': 'adealer.menu_maintenance', 'late': True,
             'domain': [('state', 'not in', ('draft', 'done', 'cancel')), ('schedule_date', '<', start), companies],
             'view': 'adealer.view_counter_repair_list'},
        ]
        # Another system keeps the stock: the icon could never show anything.
        if self.env['repair.order']._parts_sync_enabled():
            items.append({
                'key': 'parts', 'sequence': 40, 'title': _('Repair orders waiting for parts'),
                'model': 'repair.order', 'menu': 'adealer.menu_maintenance',
                'domain': [('parts_waiting', '=', True)], 'late': [('parts_supply_late', '=', True)],
                'view': 'adealer.view_counter_parts_list'})
        # The receipt status comes with purchase_stock, installed by Odoo itself for purchase + stock.
        if 'receipt_status' in self.env['purchase.order']._fields:
            items.append({
                'key': 'purchases', 'sequence': 50, 'title': _('Purchase orders past the delivery date'),
                'model': 'purchase.order', 'menu': 'adealer.menu_purchases', 'late': True,
                'domain': [('state', 'in', ('purchase', 'done')), ('receipt_status', 'in', ('pending', 'partial')),
                           ('date_planned', '<', start), companies],
                'view': 'adealer.view_counter_purchase_list'})
        # "Актив" (Ukrainian accounting) shows this very counter itself: two icons for one number would only confuse.
        if 'l10n_ua.counters' not in self.env:
            items.append({
                'key': 'debts', 'sequence': 60, 'title': _('Overdue customer debts'), 'model': 'account.move',
                'late': True,
                'domain': [('move_type', 'in', ('out_invoice', 'out_receipt')), ('state', '=', 'posted'),
                           ('payment_state', 'in', ('not_paid', 'partial')),
                           ('invoice_date_due', '<', fields.Date.context_today(self)), companies],
                'view': 'adealer.view_counter_debt_list', 'context': {'default_move_type': 'out_invoice'}})
        for item in items:
            item['icon'] = ICONS[item['key']]
        return items


class CrmLeadTake(models.Model):
    _inherit = 'crm.lead'

    def action_adealer_take(self):
        """The person takes the lead: from now on it is theirs."""
        self.write({'user_id': self.env.uid})
        return True
