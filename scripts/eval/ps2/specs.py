"""Six original + four held-out synthetic specification cases for Spike PS2."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PS2SpecCase:
    case_id: str
    title: str
    difficulty: str
    domain_summary: str
    actors: tuple[str, ...]
    rows: tuple[dict[str, str], ...]
    sensitive_tokens: tuple[str, ...] = ()
    language: str = "en"


PS2_CASES: tuple[PS2SpecCase, ...] = (
    PS2SpecCase(
        case_id="ps2_01_order_checkout",
        title="Order Checkout Portal",
        difficulty="standard",
        domain_summary="B2C web checkout allowing shoppers to verify cart items, enter shipping details, handle synchronous card decline notices, and inspect past orders.",
        actors=("shopper", "payment_gateway"),
        rows=(
            {
                "id": "FR-001",
                "kind": "FR",
                "text": "Shopper reviews cart line items, shipping address, and delivery method before submitting payment.",
            },
            {
                "id": "FR-002",
                "kind": "FR",
                "text": "Shopper inspects order confirmation receipt and searchable historical order status (Confirmed/Declined).",
            },
            {
                "id": "FR-003",
                "kind": "FR",
                "text": "Declined payment triggers an inline error banner with retry guidance and preserves entered shipping fields.",
            },
            {
                "id": "INT-001",
                "kind": "INT",
                "text": "Synchronous REST payment gateway authorisation returning auth token or decline code (mocked in prototype).",
            },
            {
                "id": "KPI-001",
                "kind": "KPI",
                "text": "Payment gateway P95 authorisation latency below 1.8 seconds (backend SLA telemetry).",
            },
            {
                "id": "UC-001",
                "kind": "UC",
                "text": "Happy-path and declined-card checkout journey context for UX planner.",
            },
        ),
    ),
    PS2SpecCase(
        case_id="ps2_02_invoice_approval",
        title="Invoice Approval Workbench",
        difficulty="standard",
        domain_summary="Accounts payable workflow where vendors submit PDF invoices against PO numbers, invoices above $5,000 route to managers for sign-off/rejection modal, and AP staff track payout batches.",
        actors=("vendor", "ap_system", "manager"),
        rows=(
            {
                "id": "FR-001",
                "kind": "FR",
                "text": "Vendor uploads mock invoice PDF with purchase order number, total amount, and invoice date.",
            },
            {
                "id": "FR-002",
                "kind": "FR",
                "text": "AP queue filters invoices by PO match state and threshold (Over $5,000 vs Auto-Approve).",
            },
            {
                "id": "FR-003",
                "kind": "FR",
                "text": "Department manager reviews matched PO preview and approves or opens rejection confirmation modal.",
            },
            {
                "id": "FR-004",
                "kind": "FR",
                "text": "AP summary dashboard charts invoice volume buckets and lists recent batch outcomes.",
            },
            {
                "id": "INT-001",
                "kind": "INT",
                "text": "Asynchronous ERP purchase-order match job reconciled nightly (disclosed as non-simulated note).",
            },
            {
                "id": "KPI-001",
                "kind": "KPI",
                "text": "Average invoice turnaround under 24 business hours (operations BI report).",
            },
        ),
    ),
    PS2SpecCase(
        case_id="ps2_03_ticket_triage",
        title="Incident Triage Portal",
        difficulty="medium",
        domain_summary="Internal IT helpdesk portal with mock SSO role sign-in, 3-step incident wizard, L1/L2 queue routing table with pagination, and timeline resolution closeout.",
        actors=("requester", "service_desk"),
        rows=(
            {
                "id": "FR-001",
                "kind": "FR",
                "text": "Requester signs in with mock SSO persona selector before reporting incidents.",
            },
            {
                "id": "FR-002",
                "kind": "FR",
                "text": "Guided 3-step wizard captures incident summary, severity level, and critical on-call escalation toggle.",
            },
            {
                "id": "FR-003",
                "kind": "FR",
                "text": "Service desk filters L1/L2 ticket queue with severity badges and page controls.",
            },
            {
                "id": "FR-004",
                "kind": "FR",
                "text": "Engineer reviews chronological event timeline and confirms incident closure with notification toast.",
            },
            {"id": "NFR-001", "kind": "NFR", "text": "All audit logs immutable for 365 days."},
            {"id": "KPI-001", "kind": "KPI", "text": "First-contact resolution rate >= 72% reported monthly."},
        ),
    ),
    PS2SpecCase(
        case_id="ps2_04_claims_large_multirole",
        title="Multi-Role Insurance Claims Hub",
        difficulty="hard_large_multirole",
        domain_summary="Large 4-actor insurance claims lifecycle: policyholder submits claim wizard, claims adjuster filters/assigns claims and checks policy exclusions, medical reviewer leaves clinical evaluation notes, and finance ops executes settlement payouts while backend telemetry tracks SLA and fraud.",
        actors=("policyholder", "adjuster", "medical_reviewer", "finance_ops"),
        rows=(
            {
                "id": "US-001",
                "kind": "US",
                "text": "As a policyholder, I authenticate with policy ID mock SSO to view active claims or launch a new claim.",
            },
            {
                "id": "FR-001",
                "kind": "FR",
                "text": "Policyholder completes multi-step claim submission (incident date, category, loss description, mock document attach).",
            },
            {
                "id": "FR-002",
                "kind": "FR",
                "text": "Claims adjuster triages open claims table filtered by severity, status tabs, and SLA warning badges.",
            },
            {
                "id": "FR-003",
                "kind": "FR",
                "text": "Adjuster inspects claim detail side-by-side with policy coverage checklist and routes to medical review.",
            },
            {
                "id": "FR-004",
                "kind": "FR",
                "text": "Medical reviewer inspects clinical timeline, documents contraindications, and records medical necessity verdict.",
            },
            {
                "id": "FR-005",
                "kind": "FR",
                "text": "Medical reviewer can request additional records via modal confirmation dialog before holding a claim.",
            },
            {
                "id": "FR-006",
                "kind": "FR",
                "text": "Finance ops reviews approved settlement queue, payout summary metrics, and triggers batch disbursement toast.",
            },
            {
                "id": "INT-001",
                "kind": "INT",
                "text": "External automated ICD-10 medical coding & fraud-scoring engine invoked asynchronously (simulated only via note).",
            },
            {
                "id": "KPI-001",
                "kind": "KPI",
                "text": "Automated fraud false-positive rate <= 3.5% calculated in nightly data warehouse pipeline.",
            },
            {
                "id": "KPI-002",
                "kind": "KPI",
                "text": "End-to-end settlement SLA compliance displayed on finance operations summary KPI cards.",
            },
        ),
        sensitive_tokens=("ContosoSyntheticSecret",),
    ),
    PS2SpecCase(
        case_id="ps2_05_compliance_ambiguous_longlabels",
        title="Cross-Border Regulatory Disclosure & Exception Workbench",
        difficulty="hard_ambiguous_longlabels",
        domain_summary="Regulatory compliance review workbench with very long compliance rule names, intentionally ambiguous exception thresholds ('reasonable commercial basis' / 'material discrepancy escalation'), and mandatory non-simulated policy disclosures via note elements.",
        actors=("submitter", "compliance_officer", "legal_counsel"),
        rows=(
            {
                "id": "FR-001",
                "kind": "FR",
                "text": "Submitter initiates Annual Cross-Border Beneficial Ownership & Beneficial Control Attestation Packet form with jurisdictional radio options and sanction-check mock validator.",
            },
            {
                "id": "FR-002",
                "kind": "FR",
                "text": "Compliance officer filters Pending Enhanced Due Diligence Verification & Beneficial Ownership Exception Dossiers by statutory jurisdiction and risk tier.",
            },
            {
                "id": "FR-003",
                "kind": "FR",
                "text": "Workbench displays explicit disclosure note explaining that 'reasonable commercial basis' exception eligibility is not algorithmically decided by the prototype and requires officer judgment.",
            },
            {
                "id": "FR-004",
                "kind": "FR",
                "text": "Legal counsel opens formal Written Exemption Determination modal to record binding legal rationale before countersigning or rejecting.",
            },
            {
                "id": "FR-005",
                "kind": "FR",
                "text": "Audit summary dashboard tracks open exception filings across Q1-Q4 in static chart and milestone timeline.",
            },
            {
                "id": "US-001",
                "kind": "US",
                "text": "As a compliance officer, I preview empty and error states cleanly when external sanctions feed returns ambiguous partial matches.",
            },
            {
                "id": "NFR-001",
                "kind": "NFR",
                "text": "Cryptographic signature chaining of immutable PDF filings in HSM (non-UI backend control).",
            },
            {
                "id": "KPI-001",
                "kind": "KPI",
                "text": "Statutory 48-hour regulator filing SLA breach count monitored via SIEM alerting (non-UI telemetry).",
            },
        ),
    ),
    PS2SpecCase(
        case_id="ps2_06_payments_error_heavy",
        title="Real-Time Wire Settlement & Exception Recovery Console",
        difficulty="hard_error_heavy",
        domain_summary="Error-heavy treasury wire transfer portal focusing on validation failures, duplicate wire prevention warnings, clearinghouse timeouts, empty/loading/error states, retry confirmation dialogs, and dead-letter recovery queues.",
        actors=("treasury_analyst", "risk_approver", "clearing_ops"),
        rows=(
            {
                "id": "FR-001",
                "kind": "FR",
                "text": "Treasury analyst submits high-value wire initiation form with IBAN/BIC mock validator and duplicate-payment acknowledgement checkbox.",
            },
            {
                "id": "FR-002",
                "kind": "FR",
                "text": "Risk approver reviews dual-control hold detail and opens confirmation modal before releasing or blocking flagged wires.",
            },
            {
                "id": "FR-003",
                "kind": "FR",
                "text": "Clearing ops monitors failed/timed-out settlement queue with error-code filter bar, loading skeleton state, and empty recovery state.",
            },
            {
                "id": "FR-004",
                "kind": "FR",
                "text": "Clearing ops inspects dead-letter retry timeline and error diagnostic alert before triggering manual replay toast.",
            },
            {
                "id": "FR-005",
                "kind": "FR",
                "text": "Error-state recovery guide explains SWIFT/ISO-20022 timeout handling via explicit note banner and recovery action.",
            },
            {
                "id": "US-001",
                "kind": "US",
                "text": "As a treasury analyst, I switch any queue or transfer screen into error or loading states during review.",
            },
            {
                "id": "KPI-001",
                "kind": "KPI",
                "text": "Zero unacknowledged settlement timeouts visible on ops summary stats card.",
            },
            {
                "id": "KPI-002",
                "kind": "KPI",
                "text": "SWIFT ISO-20022 network ACK round-trip p99 latency under 900ms (network probe metric).",
            },
        ),
    ),
)


# Four NEW harder held-out specs (never used for tuning); T1 verdict applies to this set.
PS2_HELDOUT_CASES: tuple[PS2SpecCase, ...] = (
    PS2SpecCase(
        case_id="ps2_07_clinical_trial_enrollment",
        title="Multi-Site Clinical Trial Enrollment & Safety Portal",
        difficulty="hard_large_multirole",
        domain_summary="4-actor clinical trial onboarding and safety monitoring lifecycle: study coordinator verifies participant eligibility and informed consent wizard, principal investigator reviews lab criteria and protocol deviations timeline, safety monitor opens serious adverse-event escalation modal, and sponsor ops audits enrollment dashboards and non-simulated EDC sync.",
        actors=("study_coordinator", "principal_investigator", "safety_monitor", "sponsor_ops"),
        rows=(
            {
                "id": "US-001",
                "kind": "US",
                "text": "As a study coordinator, I sign in with site badge mock SSO to open active screening cohorts or start enrollment.",
            },
            {
                "id": "FR-001",
                "kind": "FR",
                "text": "Coordinator completes 4-step eligibility & eConsent wizard (demographics, inclusion criteria checkboxes, consent upload, screening lock).",
            },
            {
                "id": "FR-002",
                "kind": "FR",
                "text": "Principal investigator filters cohort screening table by site status tabs, randomization cohort, and protocol-waiver badges.",
            },
            {
                "id": "FR-003",
                "kind": "FR",
                "text": "Investigator reviews participant dossier side-by-side with clinical lab threshold validator before clearing enrollment.",
            },
            {
                "id": "FR-004",
                "kind": "FR",
                "text": "Safety monitor inspects chronological adverse-event & protocol-deviation timeline before issuing safety hold verdict.",
            },
            {
                "id": "FR-005",
                "kind": "FR",
                "text": "Safety monitor triggers Serious Adverse Event Regulatory Escalation modal to document causality before freezing dosing.",
            },
            {
                "id": "FR-006",
                "kind": "FR",
                "text": "Sponsor ops monitors site enrollment quota progress, randomization chart, and exports final screening confirmation toast.",
            },
            {
                "id": "INT-001",
                "kind": "INT",
                "text": "External HL7 FHIR & central eCRF Electronic Data Capture sync runs asynchronously nightly (disclosed via note element only).",
            },
            {
                "id": "KPI-001",
                "kind": "KPI",
                "text": "Central biostatistics query-resolution turnaround under 48 hours in warehouse analytics (non-UI backend telemetry).",
            },
            {
                "id": "KPI-002",
                "kind": "KPI",
                "text": "Active screening cohort accrual and safety hold counts displayed on sponsor ops summary KPI bar.",
            },
        ),
        sensitive_tokens=("NorthstarClinicalSecret",),
    ),
    PS2SpecCase(
        case_id="ps2_08_customs_tariff_dispute",
        title="Cross-Border Customs Tariff Classification & Appeal Workbench",
        difficulty="hard_ambiguous_longlabels",
        domain_summary="Import tariff classification & binding-ruling appeal portal with long statutory nomenclature titles, intentionally ambiguous origin-determination phrases ('substantial transformation', 'de minimis regional value variance') disclosed via note banners, formal Ruling Appeal modal, and quarterly dispute volume chart.",
        actors=("importer_broker", "customs_specialist", "trade_counsel"),
        rows=(
            {
                "id": "FR-001",
                "kind": "FR",
                "text": "Importer broker submits Harmonized System Chapter 85 Multi-Component Assembly Reclassification Request form with origin-certificate radio choices and mock HS-code validator.",
            },
            {
                "id": "FR-002",
                "kind": "FR",
                "text": "Customs specialist filters Contested Preferential Origin & Anti-Dumping Duty Assessment Dossiers by tariff treaty corridor and exposure band.",
            },
            {
                "id": "FR-003",
                "kind": "FR",
                "text": "Workbench displays explicit disclosure note stating that 'substantial transformation' and 'de minimis regional value variance' determinations are advisory only and require officer review.",
            },
            {
                "id": "FR-004",
                "kind": "FR",
                "text": "Trade counsel opens Formal Binding Tariff Ruling Appeal Determination modal to record legal citation before approving protest or remanding.",
            },
            {
                "id": "FR-005",
                "kind": "FR",
                "text": "Trade disputes executive view charts Q1-Q4 duty adjustment exposure alongside statutory protest milestone timeline.",
            },
            {
                "id": "US-001",
                "kind": "US",
                "text": "As a customs specialist, I switch dossier queues between empty, loading, and tariff-feed error states cleanly.",
            },
            {
                "id": "NFR-001",
                "kind": "NFR",
                "text": "WORM cryptographic archival of signed customs protests in regional vault (non-UI storage guarantee).",
            },
            {
                "id": "KPI-001",
                "kind": "KPI",
                "text": "90-day statutory protest adjudication SLA breach alerts emitted to trade-compliance SIEM (non-UI backend metric).",
            },
        ),
    ),
    PS2SpecCase(
        case_id="ps2_09_grid_outage_dispatch",
        title="Substation Outage & Telemetry Interlock Recovery Console",
        difficulty="hard_error_heavy",
        domain_summary="Error-heavy regional electric grid outage dispatch and SCADA telemetry interlock console emphasizing SCADA timeout alerts, feeder isolation interlock confirmation modal, dead-letter telemetry recovery queue, empty/loading/error state switching, and restoration SLA KPI stats.",
        actors=("grid_dispatcher", "field_supervisor", "control_room_lead"),
        rows=(
            {
                "id": "FR-001",
                "kind": "FR",
                "text": "Grid dispatcher issues Emergency Feeder Re-Route Work Order with substation breaker validator and grounding-interlock safety acknowledgement checkbox.",
            },
            {
                "id": "FR-002",
                "kind": "FR",
                "text": "Control room lead inspects locked feeder interlock detail and opens Dual-Sign-Off Switching Authorization modal before overriding telemetry hold.",
            },
            {
                "id": "FR-003",
                "kind": "FR",
                "text": "Field supervisor monitors SCADA Timeout & Dead-Letter Telemetry Fault Queue with error-code filters, loading state, and empty recovery state.",
            },
            {
                "id": "FR-004",
                "kind": "FR",
                "text": "Dispatcher reviews protection-relay fault timeline and diagnostic error alert before triggering manual SCADA resync replay toast.",
            },
            {
                "id": "FR-005",
                "kind": "FR",
                "text": "Recovery guide note banner explains why breaker interlock delays and DNP3 polling fallbacks are mocked and not live telemetry.",
            },
            {
                "id": "US-001",
                "kind": "US",
                "text": "As a grid dispatcher, I toggle any substation queue or switching screen into error, loading, or empty states during review.",
            },
            {
                "id": "KPI-001",
                "kind": "KPI",
                "text": "Unacknowledged critical feeder timeouts, crew dispatch count, SCADA ACK health, and affected customers shown on ops summary 4-KPI bar.",
            },
            {
                "id": "KPI-002",
                "kind": "KPI",
                "text": "Outage restoration SAIDI/SAIFI feeder recovery latency chart compared across regional zones.",
            },
        ),
    ),
    PS2SpecCase(
        case_id="ps2_10_licencias_ambientales_es",
        title="Portal Municipal de Licencias Ambientales e Inspecciones",
        difficulty="hard_spanish_multirole",
        domain_summary="Flujo municipal completo en español para solicitud guiada de licencias ambientales, triaje de expedientes con filtros de riesgo y estados vacío/cargando/error, inspección técnica en campo con cronología y modal de suspensión cautelar, y notas de integraciones externas no simuladas.",
        actors=("solicitante", "inspector_ambiental", "director_normativo"),
        language="es",
        rows=(
            {
                "id": "US-001",
                "kind": "US",
                "text": "Como solicitante, accedo mediante selector de perfil simulado para consultar expedientes o iniciar una nueva licencia ambiental.",
            },
            {
                "id": "FR-001",
                "kind": "FR",
                "text": "El solicitante completa el asistente de 3 pasos con parcela catastral, tipo de actividad, declaración responsable y carga simulada de memoria técnica.",
            },
            {
                "id": "FR-002",
                "kind": "FR",
                "text": "El inspector ambiental filtra la bandeja de expedientes por nivel de impacto, pestañas de estado y controles de paginación.",
            },
            {
                "id": "FR-003",
                "kind": "FR",
                "text": "El inspector revisa la cronología de mediciones de campo y valida mediciones antes de emitir informe técnico.",
            },
            {
                "id": "FR-004",
                "kind": "FR",
                "text": "El director normativo abre el modal de confirmación de suspensión cautelar o aprueba la resolución definitiva con notificación.",
            },
            {
                "id": "FR-005",
                "kind": "FR",
                "text": "El panel resumen muestra métricas clave de expedientes resueltos, gráfico trimestral y notas de reglas no simuladas.",
            },
            {
                "id": "INT-001",
                "kind": "INT",
                "text": "Consulta asíncrona al registro GIS autonómico de zonas protegidas (comportamiento externo divulgado mediante nota).",
            },
            {
                "id": "KPI-001",
                "kind": "KPI",
                "text": "Plazo medio de resolución administrativa inferior a 15 días hábiles medido en almacén analítico interno (telemetría no UI).",
            },
            {
                "id": "NFR-001",
                "kind": "NFR",
                "text": "Sellado criptográfico de resoluciones administrativas durante 10 años (control de archivo no UI).",
            },
        ),
    ),
)
