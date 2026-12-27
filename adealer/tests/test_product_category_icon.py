# -*- coding: utf-8 -*-
"""Product groups: icons picked from names, and the product list as a tree of groups.

The icon rules are ordered, and two neighbouring rules often claim the same
name ("oil filter" is a filter and an oil). Each pair below pins one such
dispute, so reordering ICON_RULES shows up here instead of silently changing
the icons of dozens of groups.
"""
import importlib.util
import re

from lxml import etree

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path

from odoo.addons.adealer.models.product_category import icon_for_name


@tagged('post_install', '-at_install')
class TestProductCategoryIcon(TransactionCase):

    def test_narrow_rule_wins(self):
        cases = {
            'Фільтр масляний': 'fa-filter',          # filter, not oil
            'Масло КПП': 'fa-tint',                  # oil, not transmission
            'Масло кондиціонер': 'fa-tint',          # oil, not air conditioning
            'Мойка автомобиля': 'fa-shower',         # wash, not vehicle
            'Покраска автомобиля': 'fa-paint-brush',  # paint, not vehicle
            'Осмотр ходовой': 'fa-stethoscope',      # inspection, not chassis
            'Система охлаждения ДВС': 'fa-thermometer-half',  # cooling, not engine
            'Запчасти НЕ оригинал': 'fa-puzzle-piece',  # aftermarket, not genuine
            'Запчасти ОРИГИНАЛ': 'fa-certificate',
            'Аксессуары оригинал': 'fa-shopping-bag',  # accessories, not genuine
            'Неліквідні товари': 'fa-ban',           # obsolete, not goods
            'Хозтовары': 'fa-home',                  # household, not goods
            'Мебель МБП': 'fa-bed',                  # furniture, not low-value assets
            'Строительные материалы': 'fa-building',  # construction, not materials
            'Материалы СТО': 'fa-cube',              # materials, not workshop works
            'Подготовка MIX': 'fa-paint-brush',      # paint mix, not preparation
            'Розыгрыш авто': 'fa-trophy',            # prize, not vehicle
            'Знаки ПБ': 'fa-fire-extinguisher',      # fire safety, not signs
        }
        for name, icon in cases.items():
            with self.subTest(name=name):
                self.assertEqual(icon_for_name(name), icon)

    def test_every_icon_is_drawn_on_odoo_20(self):
        # Odoo 20 has no Font Awesome: a name missing from icons.js leaves an empty place, without any error.
        icons = open(file_path('adealer/static/src/js/icons.js'), encoding='utf-8').read()
        known = set(re.findall(r'"(fa-[a-z0-9-]+)": "[a-z0-9_]+"', icons))
        used = set()
        for path in ('models/product_category.py', 'models/dashboard.py', 'static/src/js/dashboard/dashboard.js',
                     'static/src/js/category_tree_list/category_tree_list.js'):
            used |= set(re.findall(r'''["'](fa-[a-z0-9-]+)["']''', open(file_path('adealer/' + path), encoding='utf-8').read()))
        self.assertGreater(len(used), 50)
        self.assertFalse(used - known, 'no Odoo 20 name in icons.js')

    def test_latin_lookalikes_and_spaces(self):
        # Latin "i" inside a Cyrillic word, and a double space between words.
        self.assertEqual(icon_for_name('Аксесуари оригiнал Бутiк'), 'fa-shopping-bag')
        self.assertEqual(icon_for_name('Запчасти  НЕ оригинал'), 'fa-puzzle-piece')
        self.assertEqual(icon_for_name('ОС c 2016'), 'fa-briefcase')

    def test_vehicle_model_and_brand(self):
        self.assertEqual(icon_for_name('MODEL-X 1.6 бензин'), 'fa-car')
        self.assertEqual(icon_for_name('MODEL-X 2.0 2010 -'), 'fa-car')
        self.assertEqual(icon_for_name('Zetamobile', brands={'zetamobile'}), 'fa-car')
        self.assertEqual(icon_for_name('Zetamobile'), '')

    def test_icon_on_create_and_inherited(self):
        Category = self.env['product.category']
        parent = Category.create({'name': 'Ходова частина'})
        child = Category.create({'name': 'Задня частина', 'parent_id': parent.id})
        self.assertEqual(parent.adealer_icon, 'fa-road')
        self.assertEqual(child.adealer_icon, 'fa-road', "a name that says nothing takes the parent's icon")
        lonely = Category.create({'name': 'Qwerty'})
        self.assertFalse(lonely.adealer_icon, "no match and no parent: the list shows a folder")

    def test_brand_from_fleet(self):
        self.env['fleet.vehicle.model.brand'].create({'name': 'Zetamobile'})
        category = self.env['product.category'].create({'name': 'Zetamobile'})
        self.assertEqual(category.adealer_icon, 'fa-car')

    def test_manual_icon_kept_and_cleared_icon_repicked(self):
        category = self.env['product.category'].create({'name': 'Шини', 'adealer_icon': 'fa-star'})
        self.assertEqual(category.adealer_icon, 'fa-star', "an icon given on create is kept")
        category.name = 'Масла'
        self.assertEqual(category.adealer_icon, 'fa-star', "renaming does not overwrite a chosen icon")
        category.adealer_icon = False
        self.assertEqual(category.adealer_icon, 'fa-tint', "clearing the icon picks it from the name again")
        category.action_adealer_pick_icons()
        self.assertEqual(category.adealer_icon, 'fa-tint')


@tagged('post_install', '-at_install')
class TestProductListByGroup(TransactionCase):

    def test_products_open_as_list_first(self):
        for xmlid in ('adealer.action_window_products', 'adealer.action_window_products_by_group'):
            action = self.env.ref(xmlid)
            with self.subTest(action=xmlid):
                self.assertEqual(action.view_mode.split(',')[0], 'list')
                first = action.view_ids.sorted('sequence')[:1]
                self.assertEqual(first.view_mode, 'list')
                self.assertEqual(first.view_id, self.env.ref('adealer.view_product_list_groups'))

    def test_by_group_action_groups_by_category(self):
        action = self.env.ref('adealer.action_window_products_by_group')
        self.assertIn("'search_default_group_by_categ_id': 1", action.context)
        search = self.env['product.product'].get_views([(False, 'search')])['views']['search']['arch']
        # Exactly one in every series: Odoo 19/20 ship it, on Odoo 18 the module adds it.
        found = etree.fromstring(search).xpath("//filter[@name='group_by_categ_id']")
        self.assertEqual(len(found), 1, "the search view must keep the filter the action turns on")
        context = found[0].get('context').replace('"', "'").replace(' ', '')
        self.assertIn("'group_by':'categ_id'", context)

    def test_upgrade_frees_a_slot_taken_by_hand(self):
        # A database where someone had bound the products action to another
        # list view could not be upgraded to 19.0.1.16.0 at all: one view per
        # type per action, and the slot was taken. The pre-migration frees it.
        action = self.env.ref('adealer.action_window_products')
        ours = self.env.ref('adealer.action_window_products_list')
        other = self.env.ref('product.product_product_tree_view')
        ours.unlink()
        self.env.cr.execute(
            "INSERT INTO ir_act_window_view (act_window_id, view_mode, view_id, sequence) "
            "VALUES (%s, 'list', %s, 0) RETURNING id", (action.id, other.id))
        stray = self.env.cr.fetchone()[0]
        path = file_path('adealer/migrations/1.16.0/pre-migrate.py')
        spec = importlib.util.spec_from_file_location('adealer_pre_migrate_1_16_0', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, '19.0.1.15.5')
        self.env.cr.execute("SELECT id FROM ir_act_window_view WHERE id = %s", (stray,))
        self.assertFalse(self.env.cr.fetchall(), "the hand-made list binding must be gone")
        kanban = self.env.ref('adealer.action_window_products_kanban')
        self.assertTrue(kanban.exists(), "the module's own bindings stay")
        # the slot is free again: the module's list binding fits back in
        self.env['ir.actions.act_window.view'].create({
            'act_window_id': action.id, 'view_mode': 'list', 'sequence': 1,
            'view_id': self.env.ref('adealer.view_product_list_groups').id})

    def test_tree_list_gets_every_group(self):
        # Without groups_limit Odoo sends the first 80 groups and the tree
        # silently loses branches.
        arch = etree.fromstring(self.env.ref('adealer.view_product_list_groups').arch)
        self.assertEqual(arch.get('js_class'), 'adealer_category_tree_list')
        self.assertGreaterEqual(int(arch.get('groups_limit')), 1000)
