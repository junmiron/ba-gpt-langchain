"""Synthetic golden Prototype IR fixtures (list-with-id wire schema) for Q2 and Q3."""

from __future__ import annotations

from typing import Any

from ba_agent.prototype_ir import Prototype, PrototypeWire, wire_to_prototype

ORDER_CHECKOUT_SPEC_ROWS: list[dict[str, str]] = [
    {"id": "FR-001", "text": "Shoppers review cart items and submit shipping/payment checkout."},
    {"id": "FR-002", "text": "Shoppers view order receipt and historical confirmed/declined orders."},
    {"id": "INT-001", "text": "Synchronous REST payment gateway authorisation."},
    {"id": "KPI-001", "text": "Checkout authorisation latency under 2 seconds."},
    {"id": "UC-001", "text": "End-to-end shopper checkout flow (planner context only)."},
]

ORDER_CHECKOUT_WIRE: dict[str, Any] = {
    "prototype_id": "order-checkout-01",
    "title": "Order Checkout Portal",
    "skin": "wireframe",
    "actors": ["shopper", "payment_gateway"],
    "start_screen": "checkout_form",
    "datasets": [
        {
            "id": "cart_items",
            "columns": ["Item", "Qty", "Subtotal"],
            "rows": [
                ["Synthetic Widget A", "2", "$48.00"],
                ["Synthetic Cable B", "1", "$12.00"],
            ],
        },
        {
            "id": "recent_orders",
            "columns": ["Order", "Status", "Total"],
            "rows": [
                ["ORD-1041", "Confirmed", "$60.00"],
                ["ORD-1040", "Declined", "$95.00"],
            ],
        },
    ],
    "flows": [
        {"src": "checkout_form", "dst": "order_receipt", "label": "Authorised"},
        {"src": "order_receipt", "dst": "order_list", "label": "View history"},
        {"src": "order_list", "dst": "checkout_form", "label": "New order"},
    ],
    "row_classifications": [
        {"req_id": "FR-001", "disposition": "ui", "reason": "Cart and checkout form controls"},
        {"req_id": "FR-002", "disposition": "ui", "reason": "Order receipt and order history list"},
        {"req_id": "KPI-001", "disposition": "non-ui", "reason": "Backend gateway SLA metric measured in telemetry"},
    ],
    "screens": [
        {
            "id": "checkout_form",
            "title": "Cart and Shipping Checkout",
            "actor": "shopper",
            "archetype": "form",
            "states": ["default", "error", "empty"],
            "req_refs": ["FR-001", "INT-001", "FR-002"],
            "slots": [
                {"slot": "header", "element_ids": ["chk_hdr"]},
                {"slot": "main", "element_ids": ["chk_cart", "chk_form", "chk_auth_note"]},
                {"slot": "actions", "element_ids": ["btn_pay", "btn_history"]},
            ],
            "elements": [
                {
                    "id": "chk_hdr",
                    "type": "heading",
                    "props": {
                        "text": "Checkout: Cart & Shipping Address",
                        "subtitle": "Step 1 of 2 - Synthetic data only",
                    },
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "chk_cart",
                    "type": "table",
                    "props": {"caption": "Cart Summary", "dataset": "cart_items"},
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "chk_form",
                    "type": "form",
                    "props": {"title": "Shipping & Card Token (Simulated)"},
                    "children": ["fld_addr", "fld_city", "fld_postal", "fld_save"],
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "fld_addr",
                    "type": "field",
                    "props": {
                        "kind": "text",
                        "label": "Street Address",
                        "placeholder": "123 Example Street",
                        "required": True,
                    },
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "fld_city",
                    "type": "field",
                    "props": {
                        "kind": "select",
                        "label": "Delivery Method",
                        "options": ["Standard (3-5 days)", "Express (Next day)"],
                    },
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "fld_postal",
                    "type": "field",
                    "props": {
                        "kind": "validator",
                        "label": "Card Decline Mock Rule",
                        "hint": "Test invalid card triggers FR-002 error banner.",
                    },
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "fld_save",
                    "type": "field",
                    "props": {
                        "kind": "checkbox",
                        "label": "Email receipt after synchronous authorisation",
                        "checked": True,
                    },
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "chk_auth_note",
                    "type": "note",
                    "props": {
                        "text": "Behaviour in INT-001 (synchronous REST card authorisation) is mocked locally; use State switcher 'error' to preview declined payment notice."
                    },
                    "req_refs": ["INT-001"],
                },
                {
                    "id": "btn_pay",
                    "type": "button",
                    "props": {"label": "Submit & Authorise Payment", "variant": "primary"},
                    "on": [{"event": "click", "kind": "goto", "target": "order_receipt"}],
                    "req_refs": ["FR-001", "INT-001"],
                },
                {
                    "id": "btn_history",
                    "type": "button",
                    "props": {"label": "Order History", "variant": "ghost"},
                    "on": [{"event": "click", "kind": "goto", "target": "order_list"}],
                    "req_refs": ["FR-002"],
                },
            ],
        },
        {
            "id": "order_receipt",
            "title": "Order Confirmation and Receipt",
            "actor": "payment_gateway",
            "archetype": "detail",
            "states": ["default", "error"],
            "req_refs": ["INT-001", "FR-002"],
            "slots": [
                {"slot": "header", "element_ids": ["rcpt_hdr", "rcpt_badge"]},
                {"slot": "main", "element_ids": ["rcpt_alert", "rcpt_card"]},
                {"slot": "side", "element_ids": ["rcpt_side_card"]},
                {"slot": "actions", "element_ids": ["btn_orders", "btn_back_chk"]},
            ],
            "elements": [
                {
                    "id": "rcpt_hdr",
                    "type": "heading",
                    "props": {"text": "Order #ORD-1042 Receipt", "subtitle": "Synchronous gateway response captured"},
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "rcpt_badge",
                    "type": "badge",
                    "props": {"label": "Authorised", "variant": "success"},
                    "req_refs": ["INT-001"],
                },
                {
                    "id": "rcpt_alert",
                    "type": "alert",
                    "props": {
                        "level": "info",
                        "title": "Receipt dispatched",
                        "message": "Receipt sent to shopper@example.com for $60.00.",
                    },
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "rcpt_card",
                    "type": "card",
                    "props": {
                        "title": "Authorisation Reference",
                        "body": "Transaction auth code AUTH-00192 recorded synchronously against INT-001.",
                    },
                    "req_refs": ["INT-001"],
                },
                {
                    "id": "rcpt_side_card",
                    "type": "card",
                    "props": {"title": "Next Step", "body": "View order history or start a new synthetic order."},
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "btn_orders",
                    "type": "button",
                    "props": {"label": "View Recent Orders", "variant": "primary"},
                    "on": [{"event": "click", "kind": "goto", "target": "order_list"}],
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "btn_back_chk",
                    "type": "button",
                    "props": {"label": "Back to Checkout", "variant": "outline"},
                    "on": [{"event": "click", "kind": "goto", "target": "checkout_form"}],
                    "req_refs": ["FR-001"],
                },
            ],
        },
        {
            "id": "order_list",
            "title": "Shopper Order History",
            "actor": "shopper",
            "archetype": "list",
            "states": ["default", "empty"],
            "req_refs": ["FR-002"],
            "slots": [
                {"slot": "header", "element_ids": ["ord_hdr"]},
                {"slot": "filters", "element_ids": ["ord_filter"]},
                {"slot": "main", "element_ids": ["ord_table"]},
                {"slot": "actions", "element_ids": ["btn_new_order"]},
            ],
            "elements": [
                {"id": "ord_hdr", "type": "heading", "props": {"text": "Past Orders"}, "req_refs": ["FR-002"]},
                {
                    "id": "ord_filter",
                    "type": "filter_bar",
                    "props": {"placeholder": "Filter order ID...", "options": ["All", "Confirmed", "Declined"]},
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "ord_table",
                    "type": "table",
                    "props": {"caption": "Submitted Orders", "dataset": "recent_orders"},
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "btn_new_order",
                    "type": "button",
                    "props": {"label": "New Checkout", "variant": "primary"},
                    "on": [{"event": "click", "kind": "goto", "target": "checkout_form"}],
                    "req_refs": ["FR-001"],
                },
            ],
        },
    ],
}


INVOICE_APPROVAL_SPEC_ROWS: list[dict[str, str]] = [
    {"id": "FR-001", "text": "Vendors submit PDF invoices and purchase order references."},
    {"id": "FR-002", "text": "Invoices above $5,000 route to manager approval queue."},
    {"id": "FR-003", "text": "Managers approve or reject invoices with an audit note."},
    {"id": "FR-004", "text": "Approved invoices queue for ERP payout and summary metrics."},
    {"id": "INT-001", "text": "Asynchronous ERP purchase order match."},
]

INVOICE_APPROVAL_WIRE: dict[str, Any] = {
    "prototype_id": "invoice-approval-02",
    "title": "Invoice Approval Workbench",
    "skin": "wireframe",
    "actors": ["vendor", "ap_system", "manager"],
    "start_screen": "invoice_queue",
    "datasets": [
        {
            "id": "invoice_rows",
            "columns": ["Invoice", "PO Ref", "Amount", "Route"],
            "rows": [
                ["INV-881", "PO-4002", "$7,400", "Manager Review"],
                ["INV-880", "PO-3998", "$1,250", "Auto-Approve"],
                ["INV-879", "PO-3971", "$9,900", "Pending PO Match"],
            ],
        },
        {
            "id": "spend_chart",
            "columns": ["Bucket", "Count"],
            "rows": [["Under 5k", "14"], ["Over 5k", "6"], ["Mismatch", "2"]],
        },
    ],
    "flows": [
        {"src": "invoice_queue", "dst": "vendor_upload", "label": "Upload PDF"},
        {"src": "vendor_upload", "dst": "invoice_detail", "label": "Above 5000"},
        {"src": "invoice_queue", "dst": "invoice_detail", "label": "Review >5000"},
        {"src": "invoice_detail", "dst": "ap_dashboard", "label": "Decision logged"},
        {"src": "ap_dashboard", "dst": "invoice_queue", "label": "Return to queue"},
    ],
    "screens": [
        {
            "id": "invoice_queue",
            "title": "AP Invoice Queue",
            "actor": "ap_system",
            "archetype": "list",
            "states": ["default", "empty", "loading", "error"],
            "req_refs": ["FR-001", "INT-001", "FR-002", "FR-004"],
            "slots": [
                {"slot": "header", "element_ids": ["inq_hdr", "inq_stats"]},
                {"slot": "filters", "element_ids": ["inq_filter", "inq_tabs"]},
                {"slot": "main", "element_ids": ["inq_tbl", "inq_note"]},
                {"slot": "actions", "element_ids": ["btn_upload_nav", "btn_review_nav", "btn_dash_nav"]},
            ],
            "elements": [
                {
                    "id": "inq_hdr",
                    "type": "heading",
                    "props": {"text": "Incoming Vendor Invoices", "subtitle": "PO match & 5,000 threshold routing"},
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "inq_stats",
                    "type": "stats",
                    "props": {"items": ["Queued|8", "Over $5k|3", "Payout Ready|5"]},
                    "req_refs": ["FR-002", "FR-004"],
                },
                {
                    "id": "inq_filter",
                    "type": "filter_bar",
                    "props": {
                        "placeholder": "Search PO or vendor...",
                        "options": ["All", "Above 5000", "ERP Mismatch"],
                    },
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "inq_tabs",
                    "type": "tabs",
                    "props": {"tabs": ["All", "Manager Approval", "Payout Queue"], "active": "All"},
                    "req_refs": ["FR-002", "FR-004"],
                },
                {
                    "id": "inq_tbl",
                    "type": "table",
                    "props": {"caption": "Invoice Routing Ledger", "dataset": "invoice_rows"},
                    "req_refs": ["INT-001", "FR-002"],
                },
                {
                    "id": "inq_note",
                    "type": "note",
                    "props": {
                        "text": "ERP PO match (INT-001) runs asynchronously; table shows synthetic fixture rows."
                    },
                    "req_refs": ["INT-001"],
                },
                {
                    "id": "btn_upload_nav",
                    "type": "button",
                    "props": {"label": "Upload Vendor Invoice", "variant": "primary"},
                    "on": [{"event": "click", "kind": "goto", "target": "vendor_upload"}],
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "btn_review_nav",
                    "type": "button",
                    "props": {"label": "Open INV-881 Detail", "variant": "outline"},
                    "on": [{"event": "click", "kind": "goto", "target": "invoice_detail"}],
                    "req_refs": ["FR-003"],
                },
                {
                    "id": "btn_dash_nav",
                    "type": "button",
                    "props": {"label": "AP Summary Dashboard", "variant": "ghost"},
                    "on": [{"event": "click", "kind": "goto", "target": "ap_dashboard"}],
                    "req_refs": ["FR-004"],
                },
            ],
        },
        {
            "id": "vendor_upload",
            "title": "Vendor PDF Upload",
            "actor": "vendor",
            "archetype": "form",
            "states": ["default", "error", "loading"],
            "req_refs": ["FR-001", "INT-001"],
            "slots": [
                {"slot": "header", "element_ids": ["vup_hdr"]},
                {"slot": "main", "element_ids": ["vup_form"]},
                {"slot": "actions", "element_ids": ["btn_submit_inv", "btn_back_q1"]},
            ],
            "elements": [
                {
                    "id": "vup_hdr",
                    "type": "heading",
                    "props": {"text": "Submit PDF Invoice & PO Reference"},
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "vup_form",
                    "type": "form",
                    "props": {"title": "Invoice Intake Fields"},
                    "children": ["fld_po", "fld_amt", "fld_pdf", "fld_dt"],
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "fld_po",
                    "type": "field",
                    "props": {
                        "kind": "text",
                        "label": "Purchase Order Reference",
                        "placeholder": "PO-4002",
                        "required": True,
                    },
                    "req_refs": ["FR-001", "INT-001"],
                },
                {
                    "id": "fld_amt",
                    "type": "field",
                    "props": {"kind": "text", "label": "Invoice Total (USD)", "placeholder": "7400.00"},
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "fld_pdf",
                    "type": "field",
                    "props": {
                        "kind": "file",
                        "label": "Invoice PDF Attachment (Mock)",
                        "hint": "No file actually uploaded.",
                    },
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "fld_dt",
                    "type": "field",
                    "props": {"kind": "date", "label": "Invoice Date"},
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "btn_submit_inv",
                    "type": "button",
                    "props": {"label": "Validate PO & Route", "variant": "primary"},
                    "on": [{"event": "click", "kind": "goto", "target": "invoice_detail"}],
                    "req_refs": ["INT-001", "FR-002"],
                },
                {
                    "id": "btn_back_q1",
                    "type": "button",
                    "props": {"label": "Cancel", "variant": "ghost"},
                    "on": [{"event": "click", "kind": "goto", "target": "invoice_queue"}],
                    "req_refs": ["FR-001"],
                },
            ],
        },
        {
            "id": "invoice_detail",
            "title": "Manager Approval Review",
            "actor": "manager",
            "archetype": "detail",
            "states": ["default", "error"],
            "req_refs": ["FR-002", "FR-003", "FR-004"],
            "slots": [
                {"slot": "header", "element_ids": ["ind_hdr", "ind_badge"]},
                {"slot": "main", "element_ids": ["ind_steps", "ind_card", "ind_img", "ind_reason", "mdl_reject"]},
                {"slot": "side", "element_ids": ["ind_side_meta"]},
                {"slot": "actions", "element_ids": ["btn_approve_inv", "btn_open_reject", "btn_back_q2"]},
            ],
            "elements": [
                {
                    "id": "ind_hdr",
                    "type": "heading",
                    "props": {
                        "text": "INV-881 - Manager Sign-off ($7,400)",
                        "subtitle": "Routed above $5,000 threshold (FR-002)",
                    },
                    "req_refs": ["FR-002", "FR-003"],
                },
                {
                    "id": "ind_badge",
                    "type": "badge",
                    "props": {"label": "Awaiting Manager", "variant": "warning"},
                    "req_refs": ["FR-003"],
                },
                {
                    "id": "ind_steps",
                    "type": "steps",
                    "props": {"steps": ["Uploaded", "PO Matched", "Manager Approval", "Payout Queue"], "current": 2},
                    "req_refs": ["FR-001", "INT-001", "FR-003", "FR-004"],
                },
                {
                    "id": "ind_card",
                    "type": "card",
                    "props": {
                        "title": "ERP PO Verification Result",
                        "body": "PO-4002 matched in ERP (vendor Verified Supplies Inc.). Amount exceeds $5,000 threshold.",
                    },
                    "req_refs": ["INT-001", "FR-002"],
                },
                {
                    "id": "ind_img",
                    "type": "image_placeholder",
                    "props": {"label": "Scanned Invoice PDF Preview (INV-881, 2 pages)", "height": 110},
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "ind_reason",
                    "type": "field",
                    "props": {
                        "kind": "textarea",
                        "label": "Approval / Rejection Note",
                        "placeholder": "Optional comment for audit log",
                    },
                    "req_refs": ["FR-003"],
                },
                {
                    "id": "ind_side_meta",
                    "type": "list",
                    "props": {
                        "title": "Policy Checks",
                        "items": ["PO Match: Verified", "Threshold: > $5,000", "Signer: Department Manager"],
                    },
                    "req_refs": ["FR-002", "FR-003"],
                },
                {
                    "id": "mdl_reject",
                    "type": "modal",
                    "props": {
                        "title": "Confirm Invoice Rejection",
                        "body": "Rejecting INV-881 triggers an email notice to the vendor (FR-004).",
                    },
                    "children": ["btn_confirm_reject", "btn_close_modal"],
                    "req_refs": ["FR-003", "FR-004"],
                },
                {
                    "id": "btn_confirm_reject",
                    "type": "button",
                    "props": {"label": "Send Rejection Notice", "variant": "error"},
                    "on": [{"event": "click", "kind": "goto", "target": "ap_dashboard"}],
                    "req_refs": ["FR-004"],
                },
                {
                    "id": "btn_close_modal",
                    "type": "button",
                    "props": {"label": "Keep Editing", "variant": "ghost"},
                    "on": [{"event": "click", "kind": "close_modal", "target": "mdl_reject"}],
                    "req_refs": ["FR-003"],
                },
                {
                    "id": "btn_approve_inv",
                    "type": "button",
                    "props": {"label": "Approve for Payout", "variant": "primary"},
                    "on": [{"event": "click", "kind": "goto", "target": "ap_dashboard"}],
                    "req_refs": ["FR-003", "FR-004"],
                },
                {
                    "id": "btn_open_reject",
                    "type": "button",
                    "props": {"label": "Reject Invoice...", "variant": "outline"},
                    "on": [{"event": "click", "kind": "open_modal", "target": "mdl_reject"}],
                    "req_refs": ["FR-003"],
                },
                {
                    "id": "btn_back_q2",
                    "type": "button",
                    "props": {"label": "Queue", "variant": "ghost"},
                    "on": [{"event": "click", "kind": "goto", "target": "invoice_queue"}],
                    "req_refs": ["FR-002"],
                },
            ],
        },
        {
            "id": "ap_dashboard",
            "title": "AP Payout and Audit Summary",
            "actor": "ap_system",
            "archetype": "dashboard",
            "states": ["default", "empty"],
            "req_refs": ["FR-004"],
            "slots": [
                {"slot": "header", "element_ids": ["apd_hdr"]},
                {"slot": "main", "element_ids": ["apd_alert", "apd_chart"]},
                {"slot": "side", "element_ids": ["apd_list"]},
                {"slot": "actions", "element_ids": ["btn_dash_queue", "btn_toast_payout"]},
            ],
            "elements": [
                {
                    "id": "apd_hdr",
                    "type": "heading",
                    "props": {"text": "Payout Queue & Processing Metrics"},
                    "req_refs": ["FR-004"],
                },
                {
                    "id": "apd_alert",
                    "type": "alert",
                    "props": {
                        "level": "success",
                        "title": "Payout queued",
                        "message": "Approved invoices queued for next ERP batch; rejected vendor notified.",
                    },
                    "req_refs": ["FR-004"],
                },
                {
                    "id": "apd_chart",
                    "type": "chart",
                    "props": {"title": "Invoice Volume by Routing Rule", "dataset": "spend_chart"},
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "apd_list",
                    "type": "list",
                    "props": {
                        "title": "Recent Outcomes",
                        "items": ["INV-881: Approved -> Payout batch #12", "INV-875: Rejected -> Vendor emailed"],
                    },
                    "req_refs": ["FR-004"],
                },
                {
                    "id": "btn_dash_queue",
                    "type": "button",
                    "props": {"label": "Return to Invoice Queue", "variant": "primary"},
                    "on": [{"event": "click", "kind": "goto", "target": "invoice_queue"}],
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "btn_toast_payout",
                    "type": "button",
                    "props": {"label": "Simulate Batch Trigger", "variant": "outline"},
                    "on": [{"event": "click", "kind": "toast", "text": "Mock payout batch dispatched (FR-004)"}],
                    "req_refs": ["FR-004"],
                },
            ],
        },
    ],
}


TICKET_TRIAGE_SPEC_ROWS: list[dict[str, str]] = [
    {"id": "FR-001", "text": "Requesters authenticate via mock SSO and log support incidents."},
    {"id": "FR-002", "text": "Critical incidents route to L2 queue; routine incidents route to L1."},
    {"id": "FR-003", "text": "Service desk resolves incidents with timeline log and closure notice."},
]

TICKET_TRIAGE_WIRE: dict[str, Any] = {
    "prototype_id": "ticket-triage-05",
    "title": "Incident Triage Portal",
    "skin": "wireframe",
    "actors": ["requester", "service_desk"],
    "start_screen": "auth_login",
    "datasets": [
        {
            "id": "triage_board",
            "columns": ["Ticket", "Severity", "Queue", "Status"],
            "rows": [
                ["INC-201", "Critical", "L2 Engineering", "Assigned"],
                ["INC-202", "Routine", "L1 Helpdesk", "Triage"],
            ],
        }
    ],
    "flows": [
        {"src": "auth_login", "dst": "log_incident", "label": "Signed in"},
        {"src": "log_incident", "dst": "triage_queue", "label": "Route L1/L2"},
        {"src": "triage_queue", "dst": "ticket_close", "label": "Assign & resolve"},
        {"src": "ticket_close", "dst": "triage_queue", "label": "Next ticket"},
    ],
    "screens": [
        {
            "id": "auth_login",
            "title": "Portal Sign-In",
            "actor": "requester",
            "archetype": "auth",
            "states": ["default", "error"],
            "req_refs": ["FR-001"],
            "slots": [
                {"slot": "header", "element_ids": ["auth_hdr"]},
                {"slot": "main", "element_ids": ["auth_form", "auth_note"]},
                {"slot": "actions", "element_ids": ["btn_signin"]},
            ],
            "elements": [
                {
                    "id": "auth_hdr",
                    "type": "heading",
                    "props": {"text": "Support Portal Access (Mock SSO)"},
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "auth_form",
                    "type": "form",
                    "props": {"title": "Role Switcher (Prototype Only)"},
                    "children": ["fld_user", "fld_role"],
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "fld_user",
                    "type": "field",
                    "props": {"kind": "text", "label": "Work Email", "placeholder": "requester@example.org"},
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "fld_role",
                    "type": "field",
                    "props": {"kind": "radio", "label": "Sign-in Persona", "options": ["Requester", "Service Desk L2"]},
                    "req_refs": ["FR-001", "FR-002"],
                },
                {
                    "id": "auth_note",
                    "type": "note",
                    "props": {"text": "Auth is mocked; selecting 'Sign In' proceeds directly to incident intake."},
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "btn_signin",
                    "type": "button",
                    "props": {"label": "Sign In to Support Portal", "variant": "primary"},
                    "on": [{"event": "click", "kind": "goto", "target": "log_incident"}],
                    "req_refs": ["FR-001"],
                },
            ],
        },
        {
            "id": "log_incident",
            "title": "Log Support Incident",
            "actor": "requester",
            "archetype": "wizard",
            "states": ["default", "error"],
            "req_refs": ["FR-001", "FR-002"],
            "slots": [
                {"slot": "header", "element_ids": ["wiz_hdr", "wiz_steps"]},
                {"slot": "main", "element_ids": ["wiz_form"]},
                {"slot": "actions", "element_ids": ["btn_submit_inc", "btn_view_triage", "btn_back_auth"]},
            ],
            "elements": [
                {"id": "wiz_hdr", "type": "heading", "props": {"text": "New Incident Report"}, "req_refs": ["FR-001"]},
                {
                    "id": "wiz_steps",
                    "type": "steps",
                    "props": {"steps": ["Describe", "Severity", "L1/L2 Route"], "current": 1},
                    "req_refs": ["FR-001", "FR-002"],
                },
                {
                    "id": "wiz_form",
                    "type": "form",
                    "props": {"title": "Impact Severity & Symptoms"},
                    "children": ["fld_title", "fld_sev", "fld_esc"],
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "fld_title",
                    "type": "field",
                    "props": {"kind": "text", "label": "Incident Summary", "placeholder": "VPN gateway unresponsive"},
                    "req_refs": ["FR-001"],
                },
                {
                    "id": "fld_sev",
                    "type": "field",
                    "props": {
                        "kind": "select",
                        "label": "Impact Severity",
                        "options": ["Critical -> L2 Queue", "Routine -> L1 Queue"],
                    },
                    "req_refs": ["FR-001", "FR-002"],
                },
                {
                    "id": "fld_esc",
                    "type": "field",
                    "props": {
                        "kind": "toggle",
                        "label": "Page on-call engineer immediately (Critical)",
                        "checked": False,
                    },
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "btn_submit_inc",
                    "type": "button",
                    "props": {"label": "Submit & Route Ticket", "variant": "primary"},
                    "on": [{"event": "click", "kind": "goto", "target": "triage_queue"}],
                    "req_refs": ["FR-001", "FR-002"],
                },
                {
                    "id": "btn_view_triage",
                    "type": "button",
                    "props": {"label": "Open Triage Queue", "variant": "ghost"},
                    "on": [{"event": "click", "kind": "goto", "target": "triage_queue"}],
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "btn_back_auth",
                    "type": "button",
                    "props": {"label": "Switch Account", "variant": "outline"},
                    "on": [{"event": "click", "kind": "goto", "target": "auth_login"}],
                    "req_refs": ["FR-001"],
                },
            ],
        },
        {
            "id": "triage_queue",
            "title": "Service Desk Routing Queue",
            "actor": "service_desk",
            "archetype": "list",
            "states": ["default", "empty", "loading"],
            "req_refs": ["FR-002", "FR-003"],
            "slots": [
                {"slot": "header", "element_ids": ["trq_hdr", "trq_badge"]},
                {"slot": "filters", "element_ids": ["trq_filter"]},
                {"slot": "main", "element_ids": ["trq_tbl", "trq_pager"]},
                {"slot": "actions", "element_ids": ["btn_open_res", "btn_log_another"]},
            ],
            "elements": [
                {
                    "id": "trq_hdr",
                    "type": "heading",
                    "props": {"text": "Active L1 / L2 Triage Queue"},
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "trq_badge",
                    "type": "badge",
                    "props": {"label": "L1 / L2 Split Active", "variant": "neutral"},
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "trq_filter",
                    "type": "filter_bar",
                    "props": {"placeholder": "Filter tickets...", "options": ["All", "L2 Critical", "L1 Routine"]},
                    "req_refs": ["FR-002"],
                },
                {
                    "id": "trq_tbl",
                    "type": "table",
                    "props": {"caption": "Routed Incidents", "dataset": "triage_board"},
                    "req_refs": ["FR-002"],
                },
                {"id": "trq_pager", "type": "pagination", "props": {"current": 1, "total": 3}, "req_refs": ["FR-002"]},
                {
                    "id": "btn_open_res",
                    "type": "button",
                    "props": {"label": "Resolve INC-201", "variant": "primary"},
                    "on": [{"event": "click", "kind": "goto", "target": "ticket_close"}],
                    "req_refs": ["FR-003"],
                },
                {
                    "id": "btn_log_another",
                    "type": "button",
                    "props": {"label": "New Incident", "variant": "outline"},
                    "on": [{"event": "click", "kind": "goto", "target": "log_incident"}],
                    "req_refs": ["FR-001"],
                },
            ],
        },
        {
            "id": "ticket_close",
            "title": "Resolve and Close Incident",
            "actor": "service_desk",
            "archetype": "detail",
            "states": ["default", "error"],
            "req_refs": ["FR-003"],
            "slots": [
                {"slot": "header", "element_ids": ["tic_hdr", "tic_badge"]},
                {"slot": "main", "element_ids": ["tic_timeline", "tic_card"]},
                {"slot": "side", "element_ids": ["tic_side"]},
                {"slot": "actions", "element_ids": ["btn_close_inc", "btn_back_trq"]},
            ],
            "elements": [
                {
                    "id": "tic_hdr",
                    "type": "heading",
                    "props": {"text": "INC-201 Resolution Record"},
                    "req_refs": ["FR-003"],
                },
                {
                    "id": "tic_badge",
                    "type": "badge",
                    "props": {"label": "Resolved & Closed", "variant": "success"},
                    "req_refs": ["FR-003"],
                },
                {
                    "id": "tic_timeline",
                    "type": "timeline",
                    "props": {
                        "events": ["09:00 Logged (Critical)", "09:02 Routed to L2", "09:45 Fix verified & closed"]
                    },
                    "req_refs": ["FR-001", "FR-002", "FR-003"],
                },
                {
                    "id": "tic_card",
                    "type": "card",
                    "props": {
                        "title": "Engineering Summary",
                        "body": "Restarted BGP tunnel daemon and verified connectivity across primary nodes.",
                    },
                    "req_refs": ["FR-003"],
                },
                {
                    "id": "tic_side",
                    "type": "empty_state",
                    "props": {"title": "No Remaining Blockers", "message": "Service health nominal."},
                    "req_refs": ["FR-003"],
                },
                {
                    "id": "btn_close_inc",
                    "type": "button",
                    "props": {"label": "Confirm Closure & Notify", "variant": "primary"},
                    "on": [{"event": "click", "kind": "toast", "text": "INC-201 closed (FR-003)"}],
                    "req_refs": ["FR-003"],
                },
                {
                    "id": "btn_back_trq",
                    "type": "button",
                    "props": {"label": "Return to Triage Queue", "variant": "ghost"},
                    "on": [{"event": "click", "kind": "goto", "target": "triage_queue"}],
                    "req_refs": ["FR-002"],
                },
            ],
        },
    ],
}

GOLDEN_PROTOTYPE_CASES: dict[str, tuple[dict[str, Any], list[dict[str, str]]]] = {
    "order_checkout_01": (ORDER_CHECKOUT_WIRE, ORDER_CHECKOUT_SPEC_ROWS),
    "invoice_approval_02": (INVOICE_APPROVAL_WIRE, INVOICE_APPROVAL_SPEC_ROWS),
    "ticket_triage_05": (TICKET_TRIAGE_WIRE, TICKET_TRIAGE_SPEC_ROWS),
}


def load_golden_prototype(name: str) -> Prototype:
    wire_dict, _rows = GOLDEN_PROTOTYPE_CASES[name]
    wire = PrototypeWire.model_validate(wire_dict)
    return wire_to_prototype(wire)
