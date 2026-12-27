/** @odoo-module **/
/*
 * Icons whose name comes from data ("fa-car" of a dashboard tile, "fa-tint" of a product
 * category) — the same names on Odoo 18, 19 and 20.
 *
 * Odoo 18 and 19 draw them with Font Awesome. Odoo 20 has no Font Awesome in the backend:
 * it draws `<i class="oi" data-icon="…">` with its own font, a subset of Material Symbols.
 * An unknown name leaves an empty place and no error, so every name on the right was looked
 * at in Odoo 20 — a neighbouring name may be missing ("bolt") or drawn as another icon.
 *
 * Icons written in the markup itself are converted when the 20.0 branch is built.
 */
import * as owl from "@odoo/owl";

const ODOO_20_NAMES = {
    "fa-balance-scale": "balance",
    "fa-ban": "block",
    "fa-bed": "bed",
    "fa-bolt": "flash_on",
    "fa-book": "book",
    "fa-briefcase": "work",
    "fa-building": "business",
    "fa-building-o": "business",
    "fa-bullhorn": "campaign",
    "fa-calculator": "calculate",
    "fa-calendar-check-o": "event_available",
    "fa-car": "directions_car",
    "fa-caret-down": "arrow_drop_down",
    "fa-caret-right": "arrow_right",
    "fa-certificate": "verified",
    "fa-check": "check",
    "fa-check-square-o": "check_box",
    "fa-circle-o": "radio_button_unchecked",
    "fa-circle-o-notch": "progress_activity",
    "fa-cloud": "cloud",
    "fa-cog": "settings",
    "fa-cogs": "settings",
    "fa-copyright": "copyright",
    "fa-crosshairs": "my_location",
    "fa-cube": "deployed_code",
    "fa-cubes": "package_2",
    "fa-database": "database",
    "fa-dot-circle-o": "radio_button_checked",
    "fa-ellipsis-h": "more_horiz",
    "fa-exchange": "swap_horiz",
    "fa-exclamation-triangle": "warning",
    "fa-file-text-o": "description",
    "fa-filter": "filter_alt",
    "fa-fire": "speed",
    "fa-fire-extinguisher": "fire_extinguisher",
    "fa-flask": "science",
    "fa-folder-o": "folder",
    "fa-folder-open-o": "folder_open",
    "fa-gift": "card_giftcard",
    "fa-handshake-o": "handshake",
    "fa-home": "home",
    "fa-industry": "factory",
    "fa-key": "key",
    "fa-life-ring": "support",
    "fa-lightbulb-o": "lightbulb",
    "fa-magic": "wand_stars",
    "fa-map-signs": "signpost",
    "fa-medkit": "medical_services",
    "fa-money": "payments",
    "fa-paint-brush": "brush",
    "fa-pencil": "edit",
    "fa-percent": "percent",
    "fa-puzzle-piece": "extension",
    "fa-road": "road",
    "fa-shield": "security",
    "fa-shirtsinbulk": "badge",
    "fa-shopping-bag": "shopping_bag",
    "fa-shower": "shower",
    "fa-sign-out": "logout",
    "fa-snowflake-o": "ac_unit",
    "fa-stethoscope": "stethoscope",
    "fa-stop-circle-o": "stop_circle",
    "fa-th-large": "grid_view",
    "fa-thermometer-half": "device_thermostat",
    "fa-thumb-tack": "push_pin",
    "fa-tint": "water_drop",
    "fa-tree": "park",
    "fa-trophy": "trophy",
    "fa-truck": "local_shipping",
    "fa-wrench": "build",
};

/**
 * Attributes of an icon for `<i t-att="this.iconAttrs(name, 'fa-fw me-2')"/>`.
 *
 * `useProps` exists only in OWL 3, that is, in Odoo 20 — the same sign as in `owl_compat.js`.
 * A Font Awesome name we do not know becomes a folder; any other name is taken as Odoo 20's own.
 */
export function iconAttrs(name, classes = "") {
    if (!owl.useProps) {
        return { class: `fa ${name} ${classes}`.trim() };
    }
    const own = ODOO_20_NAMES[name] || (name.startsWith("fa-") ? "folder" : name);
    return { class: `oi ${classes.replace(/\bfa-/g, "oi-")}`.trim(), "data-icon": own };
}
