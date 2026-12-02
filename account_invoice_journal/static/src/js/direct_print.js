/** Copyright 2026 Biricon IT Services GmbH. License LGPL-3.0 or later. */
import { registry } from "@web/core/registry";

/**
 * "Direct print" of the invoice journal. When a print bridge service ("hardware_bridge", Biricon Print & Scan) is
 * available, the journal goes straight to the paired printer; without it the normal PDF is opened.
 */
async function directPrint(env, action) {
    const { resModel, resId, reportId } = action.params;
    const bridge = env.services.hardware_bridge;
    if (bridge && bridge.print) {
        await bridge.print({ resModel, resId, reportId, fallback: true });
        return;
    }
    await env.services.action.doAction(reportId, {
        additionalContext: { active_ids: [resId], active_id: resId, active_model: resModel },
    });
}

registry.category("actions").add("account_invoice_journal.direct_print", directPrint);
