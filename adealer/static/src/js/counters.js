/** @odoo-module **/
/*
 * Icons with counters in the top bar, to the left of the bell.
 *
 * The numbers come from `adealer.counters` (models/counters.py) in one request for all icons. They are
 * refreshed when another page is opened (at most once in 30 seconds) and every 5 minutes while the tab is visible.
 */
import { Component, onMounted, onPatched, onWillUnmount } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { declareProps, useReactive } from "./owl_compat";

const PAGE_PAUSE = 30 * 1000;
const PERIOD = 5 * 60 * 1000;

export class DealerCounters extends Component {
    static template = "adealer.Counters";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useReactive({ items: [] });
        this.loadedAt = 0;
        this.shown = "";
        const onPage = () => {
            if (Date.now() - this.loadedAt > PAGE_PAUSE) {
                this.load();
            }
        };
        let timer;
        onMounted(() => {
            this.load();
            this.env.bus.addEventListener("ACTION_MANAGER:UI-UPDATED", onPage);
            timer = browser.setInterval(() => {
                if (!document.hidden) {
                    this.load();
                }
            }, PERIOD);
        });
        onWillUnmount(() => {
            this.env.bus.removeEventListener("ACTION_MANAGER:UI-UPDATED", onPage);
            browser.clearInterval(timer);
        });
        // The icons come after the menu has measured its place (Odoo 18 and 19 measure it again only when the
        // window is resized): without this they would lie on top of the menu on a narrow screen.
        onPatched(() => {
            const shown = this.state.items.map((item) => item.key + (item.count ? "+" : "")).join();
            if (shown !== this.shown) {
                this.shown = shown;
                window.dispatchEvent(new Event("resize"));
            }
        });
    }

    async load() {
        this.loadedAt = Date.now();
        try {
            // No loading bar: the person has not pressed anything.
            this.state.items = await (this.orm.silent || this.orm).call("adealer.counters", "get_counters", []);
        } catch (error) {
            // The server has logged it. A window in the middle of other work is worse than an old number.
            console.warn("3A-dealer: the counters were not refreshed", error);
        }
    }

    async open(key) {
        const action = await this.orm.call("adealer.counters", "open_counter", [key]);
        if (action) {
            this.action.doAction(action, { clearBreadcrumbs: true });
        }
    }
}

declareProps(DealerCounters, {});

// A bigger sequence stands further left: the bell (25) and the activities (20) keep their places.
registry.category("systray").add("adealer.counters", { Component: DealerCounters }, { sequence: 31 });
