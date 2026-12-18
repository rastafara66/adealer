# -*- coding: utf-8 -*-
"""Units of measure and new stock moves, the same way in Odoo 18, 19 and 20.

Quantity step: Odoo 18 keeps it on each unit (``uom.uom.rounding``), Odoo 19
computes it from the 'Product Unit' decimal precision, Odoo 20 has no
``rounding`` field at all and only the precision.

New stock move: the unit field is ``product_uom`` in Odoo 18-19 and ``uom_id``
in Odoo 20; Odoo 18 also requires the description ``name``, which Odoo 19-20
no longer have (passing it there is an error).

Plain functions, no models: importing this file does not change the order in
which model classes are registered.
"""


def uom_rounding(uom):
    """Smallest quantity step of ``uom`` for float_compare / float_is_zero."""
    if 'rounding' in uom._fields:
        return uom.rounding or 0.01
    digits = uom.env['decimal.precision'].precision_get('Product Unit')
    return 10 ** -digits if digits else 0.01


def move_series_vals(env, product):
    """Values of a new stock.move of ``product`` that differ between series:
    the unit field ('product_uom' in Odoo 18-19, 'uom_id' in Odoo 20) and, where
    the field exists (Odoo 18), the required description 'name'."""
    move_fields = env['stock.move']._fields
    unit_key = 'product_uom' if 'product_uom' in move_fields else 'uom_id'
    vals = {unit_key: product.uom_id.id}
    if 'name' in move_fields:
        vals['name'] = product.display_name
    return vals


def sale_line_uom(line):
    """Unit of a sale.order.line: 'product_uom' in Odoo 18, 'product_uom_id' in Odoo 19-20."""
    return line.product_uom_id if 'product_uom_id' in line._fields else line.product_uom


def sale_line_taxes(line):
    """Taxes of a sale.order.line: 'tax_id' in Odoo 18, 'tax_ids' in Odoo 19-20."""
    return line.tax_ids if 'tax_ids' in line._fields else line.tax_id
