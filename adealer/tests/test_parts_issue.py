# -*- coding: utf-8 -*-
"""Видача ЗЧ у цех за нарядом ↔ продаж видатковою: одна відповідність «видано — продано».

До 18.12.2026 (проба на демо-базі): повторне «Видати ЗЧ» видавало все ще раз, видаткова
склад не чіпала взагалі (продане лишалось на складі назавжди), друга видаткова продавала
ті самі рядки вдруге, а замовлення покупця після видаткової з наряду лишалось «до
виставлення рахунку». Кожен тест тут — червоний на тому коді.
"""
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPartsIssue(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.wh = env["stock.warehouse"].search([("company_id", "=", env.company.id)], limit=1)
        cls.stock = cls.wh.lot_stock_id
        cls.part = env["product.product"].create({
            "name": "Test brake pads", "type": "consu", "is_storable": True, "list_price": 100})
        cls.labour = env["product.product"].create({
            "name": "Test labour", "type": "service", "list_price": 50})
        env["stock.quant"]._update_available_quantity(cls.part, cls.stock, 10)
        cls.partner = env["res.partner"].create({"name": "Test customer"})
        env["ir.config_parameter"].sudo().set_param("adealer.parts_stock_sync_off", False)

    def _order(self, qty=2):
        return self.env["repair.order"].create({
            "partner_id": self.partner.id,
            "operations": [
                (0, 0, {"product_id": self.part.id, "product_uom_qty": qty, "price_unit": 100}),
                (0, 0, {"product_id": self.labour.id, "product_uom_qty": 1, "price_unit": 50}),
            ],
        })

    def _validate(self, picking):
        picking.action_assign()
        for mv in picking.move_ids:
            mv.quantity = mv.product_uom_qty
            mv.picked = True
        picking.button_validate()
        return picking

    def _zone_qty(self):
        return sum(self.env["stock.quant"].search([
            ("product_id", "=", self.part.id), ("location_id.name", "=", "Repair Zone"),
        ]).mapped("quantity"))

    def _stock_qty(self):
        return self.part.with_context(warehouse_id=self.wh.id).qty_available

    # ------------------------------------------------------------------
    def test_second_issue_takes_only_the_difference(self):
        ro = self._order(2)
        self._validate(ro._issue_parts_picking())
        self.assertEqual(self._zone_qty(), 2)
        self.assertFalse(ro._issue_parts_picking(),
                         "повторна видача видала все ще раз (було: 4 у цеху на 2 в наряді)")
        ro.operations.filtered(lambda l: l.product_id == self.part).product_uom_qty = 3
        extra = ro._issue_parts_picking()
        self.assertEqual(extra.move_ids.product_uom_qty, 1, "видати треба лише дописану 1 шт")

    def test_waiting_transfer_is_not_issued_twice(self):
        ro = self._order(2)
        ro._issue_parts_picking()  # не проведене
        self.assertFalse(ro._issue_parts_picking(),
                         "непроведене переміщення в цех мусить рахуватись як «чекає видачі»")

    def test_delivery_note_writes_off_from_the_workshop(self):
        ro = self._order(2)
        self._validate(ro._issue_parts_picking())
        move = ro._build_chain_move("goods", "Delivery note")
        move.action_post()
        self.assertEqual(self._zone_qty(), 0, "продане лишилось у цеху")
        self.assertEqual(self._stock_qty(), 8, "продане лишилось на складі (було: 10 і після продажу)")
        line = ro.operations.filtered(lambda l: l.product_id == self.part)
        self.assertEqual((line.qty_issued, line.qty_sold), (2, 2))

    def test_sale_without_issue_writes_off_from_the_warehouse(self):
        ro = self._order(2)
        ro._build_chain_move("goods", "Delivery note").action_post()
        self.assertEqual(self._stock_qty(), 8)
        self.assertEqual(self._zone_qty(), 0)

    def test_reset_to_draft_brings_the_parts_back(self):
        ro = self._order(2)
        move = ro._build_chain_move("goods", "Delivery note")
        move.action_post()
        move.button_draft()
        self.assertEqual(self._stock_qty(), 10, "скасована видаткова лишила склад списаним")
        move.action_post()
        self.assertEqual(self._stock_qty(), 8, "повторне проведення мусить списати рівно раз")

    def test_second_delivery_note_sells_only_the_difference(self):
        ro = self._order(2)
        ro._build_chain_move("goods", "Delivery note").action_post()
        with self.assertRaises(Exception, msg="друга видаткова продала ті самі рядки вдруге"):
            ro._build_chain_move("goods", "Delivery note")
        ro.operations.filtered(lambda l: l.product_id == self.part).product_uom_qty = 3
        second = ro._build_chain_move("goods", "Delivery note")
        self.assertEqual(second.invoice_line_ids.quantity, 1)

    def test_proforma_does_not_block_the_delivery_note(self):
        ro = self._order(2)
        ro._build_chain_move("all", "Invoice")  # проформа, чернетка
        note = ro._build_chain_move("goods", "Delivery note")
        self.assertEqual(note.invoice_line_ids.quantity, 2)

    def test_return_of_unused_parts(self):
        ro = self._order(3)
        self._validate(ro._issue_parts_picking())
        ro.operations.filtered(lambda l: l.product_id == self.part).product_uom_qty = 1
        self.assertIn("issued 3", ro.parts_excess_note or "")
        picking = self.env["stock.picking"].browse(ro.action_return_parts()["res_id"])
        self._validate(picking)
        self.assertEqual(self._zone_qty(), 1)
        self.assertFalse(ro._parts_excess())

    def test_finishing_with_excess_asks_first(self):
        ro = self._order(3)
        self._validate(ro._issue_parts_picking())
        ro.operations.filtered(lambda l: l.product_id == self.part).product_uom_qty = 1
        # Odoo 18-19 закінчують ремонт зі стану «Ремонтується», Odoo 20 — з «Підтверджено»
        if "under_repair" in ro._fields["state"].get_values(self.env):
            ro.state = "under_repair"
        action = ro.action_repair_end()
        self.assertEqual(action.get("res_model"), "adealer.parts.excess.wizard",
                         "наряд закрився мовчки з видане понад рядки")

    def test_order_from_sale_order_is_invoiced_and_not_reserved(self):
        so = self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "order_line": [(0, 0, {"product_id": self.part.id, "product_uom_qty": 1,
                                   "price_unit": 100})]})
        so.action_confirm()
        model = self.env["fleet.vehicle.model"].search([], limit=1) or \
            self.env["fleet.vehicle.model"].create({
                "name": "Test model",
                "brand_id": self.env["fleet.vehicle.model.brand"].create({"name": "Test"}).id})
        so.vehicle_id = self.env["fleet.vehicle"].create({"model_id": model.id}).id
        ro = self.env["repair.order"].browse(so.action_create_repair_order()["res_id"])
        self.assertFalse(so.picking_ids.filtered(lambda p: p.state not in ("done", "cancel")),
                         "відвантаження замовлення лишилось вічним резервом")
        ro._build_chain_move("goods", "Delivery note").action_post()
        self.assertEqual(so.order_line.qty_invoiced, 1)
        self.assertEqual(so.order_line.qty_delivered, 1)
        self.assertNotEqual(so.invoice_status, "to invoice",
                            "замовлення лишилось «до виставлення рахунку» після видаткової")

    def test_sync_can_be_turned_off(self):
        self.env["ir.config_parameter"].sudo().set_param("adealer.parts_stock_sync_off", "True")
        ro = self._order(2)
        ro._build_chain_move("goods", "Delivery note").action_post()
        self.assertEqual(self._stock_qty(), 10)

    def test_report_lists_issued_not_sold(self):
        ro = self._order(2)
        self._validate(ro._issue_parts_picking())
        wiz = self.env["adealer.report.wizard"].create({
            "report_type": "issued_parts", "date_from": "2000-01-01", "date_to": "2100-01-01",
            "partner_id": self.partner.id})
        wiz.action_generate()
        rows = wiz.line_ids.filtered(lambda l: l.line_type == "row")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows.qty2, rows.qty3), (2, 0))
        ro._build_chain_move("goods", "Delivery note").action_post()
        wiz.action_generate()
        self.assertFalse(wiz.line_ids.filtered(lambda l: l.line_type == "row"),
                         "проданий наряд лишився у звіті")
