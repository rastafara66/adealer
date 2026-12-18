# -*- coding: utf-8 -*-
"""Quantity step of a unit of measure, the same way in Odoo 18, 19 and 20.

Odoo 18 keeps it on each unit (``uom.uom.rounding``), Odoo 19 computes it from
the 'Product Unit' decimal precision, Odoo 20 has no ``rounding`` field at all
and only the precision. Plain functions, no models: importing this file does
not change the order in which model classes are registered.
"""


def uom_rounding(uom):
    """Smallest quantity step of ``uom`` for float_compare / float_is_zero."""
    if 'rounding' in uom._fields:
        return uom.rounding or 0.01
    digits = uom.env['decimal.precision'].precision_get('Product Unit')
    return 10 ** -digits if digits else 0.01


def move_uom_key(env):
    """Name of the unit field of stock.move: 'product_uom' in Odoo 18-19, 'uom_id' in Odoo 20."""
    return 'product_uom' if 'product_uom' in env['stock.move']._fields else 'uom_id'
