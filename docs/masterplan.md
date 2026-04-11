# PriorFlow: AI-Powered Prior Authorization Agent Masterplan

## 1. Problem Definition
Prior authorization (PA) costs the US healthcare system approximately $35B/year in administrative overhead, burning the equivalent of 100K+ full-time nurses. 93% of physicians report that PA delays patient care, and the average PA request takes 3–5 business days to resolve manually. Existing solutions are manual, slow, error-prone, and require human operators navigating clunky web portals, fax machines, and phone calls. Providers desperately need an automated solution that directly interfaces with payer decision systems without requiring massive IT overhauls.

### The Human Cost: A Patient Vignette
Consider Maria, a 54-year-old breast cancer patient prescribed Keytruda (pembrolizumab) by her oncologist after her tumor tested PD-L1 positive. Her insurance requires prior authorization. Her oncologist's billing staff submits the PA request on Monday. By Wednesday, the payer responds requesting "additional clinical documentation." The staff re-gathers lab results, uploads them Thursday. The payer reviews again — approval arrives the following Tuesday. Maria waited **8 days** for a medication her oncologist deemed urgent. During those 8 days, her cancer continued to progress. With PriorFlow, the PA submission — complete with pre-validated clinical justification citing PD-L1 expression, tumor staging, and UnitedHealthcare's specific biological therapy coverage criteria — would have been submitted in under 2 minutes, with the correct supporting documentation attached on the first attempt, eliminating the back-and-forth that cost Maria over a week of treatment delay.

## 2. Vision Clarity
PriorFlow's vision is to eliminate administrative delays in patient care by acting as a highly autonomous, AI-driven digital worker. Our agent will seamlessly navigate real-world payer portals (like CoverMyMeds) and clearinghouses (like Claim.MD and Stedi), dynamically extract medical policy guidelines, read Electronic Medical Records (EMRs), parse complex forms, and intelligently submit prior authorizations—all faster and more accurately than a human biller. Our ultimate goal is **zero-touch prior authorizations**.

**Demo Success Metric:** A complete prior authorization submission — from EMR intake to confirmed payer submission — executed end-to-end in under 2 minutes on the CoverMyMeds test portal, with full audit trail captured in real time. The demo will use Maria's patient vignette (see §1) as the end-to-end test case.

**Product Roadmap Horizon:** Post-hackathon, PriorFlow evolves from a single-portal demo into a multi-payer PA platform — expanding portal coverage from CoverMyMeds to eviCore, SureScripts, and Availity within 6 months, adding live EHR integration via FHIR R4 APIs (replacing mock JSON), and transitioning from BYOL authentication to a managed credential vault with SOC 2 compliance, positioning for enterprise pilot deployments with mid-size clinic networks by month 12.

## 3. Technical Depth
PriorFlow leverages a sophisticated orchestration of modern AI frameworks:
- **Core Automation:** Built on **Browser Use** to instrument a Playwright-based browser via Anthropic Claude's multimodal reasoning, allowing the agent to "see" and interact with portals like humans do.
- **Orchestration Layer:** A robust FastAPI backend hosted in a **Daytona sandbox**, separating the agent logic from the frontend UI.
- **Real-time State Management:** Utilizing **Convex** for live updates to the frontend as agents move through the PA workflow (checking eligibility -> filling forms -> polling status).
- **Tooling Integrations:** Integrates specific actions (e.g., scraping text, detecting required fields, writing clinical justifications via LLMs).
- **Execution Environments:** Interfacing with **real test environments** (CoverMyMeds, Stedi, Claim.MD), bypassing the need to scrape theoretical forms in favor of real EHR pipelines.

### Inter-Agent Communication Protocol
Agents coordinate via a shared Convex state bus. Each PA workflow is represented as a Convex document with the following schema:

```
PAWorkflow {
  id: string (UUID)
  status: "eligibility_check" | "form_fill" | "monitoring" | "completed" | "failed"
  patient_data: {           // Standardized EMR JSON
    demographics: { name, dob, member_id, group_number }
    clinical: { diagnosis_codes: ICD-10[], procedure_codes: CPT[], clinical_notes: string }
    provider: { npi, tax_id, facility_name }
  }
  eligibility_result: {     // Output of Agent 1 → Input to Agent 2
    payer_name: string
    plan_type: string
    coverage_active: boolean
    pa_required: boolean
    required_documents: string[]
    policy_rules_ref: string   // Supermemory cache key for extracted payer policy
  }
  form_fill_result: {       // Output of Agent 2 → Input to Agent 3
    submission_id: string
    confirmation_screenshot: string (base64)
    fields_filled: { field_name: string, value: string, confidence: float }[]
    clinical_justification: string
    hitl_approved: boolean
  }
  monitor_result: {         // Output of Agent 3
    current_status: "pending" | "approved" | "denied" | "info_requested"
    last_checked: timestamp
    denial_reason?: string
  }
  timestamps: { created, updated, completed }
  audit_log: { agent, action, timestamp, screenshot_ref }[]
}
```

Each agent reads its predecessor's output from this shared document, processes its step, writes its results back, and advances the `status` field — triggering Convex subscriptions that notify the next agent and update the frontend in real time.

### EMR-to-Form Field Mapping Strategy
The Form Filler Agent uses a two-phase approach to map structured EMR JSON to dynamic, unstructured portal form fields:
1. **Visual DOM Scan:** Claude multimodal captures a screenshot of the current form section, identifying field labels and input types via vision reasoning.
2. **Semantic Matching:** The agent matches extracted field labels (e.g., "Patient Date of Birth," "Member ID #") against the standardized EMR JSON schema using LLM-driven semantic similarity, resolving ambiguous fields by cross-referencing payer policy rules cached in Supermemory. For example, if a form field reads "Clinical Rationale," the agent retrieves the relevant payer policy from Supermemory to understand what clinical evidence the payer requires, then synthesizes an appropriate justification from the patient's clinical notes and diagnosis codes.

### Authentication & Session Persistence
Portal session cookies and authentication tokens are persisted in Convex as encrypted blobs tied to the workflow ID. On agent hand-off (e.g., Eligibility Agent → Form Filler Agent), the successor agent hydrates a fresh Playwright browser context with the stored session state. If a session has expired, the agent re-authenticates using stored credentials from environment variables — no credential material is ever written to application logs.

### LLM Token Budget Management
For long payer policy documents (often 20–50 pages), we implement a chunked summarization pipeline: the raw PDF is split into logical sections (by heading), each section is summarized to extract PA-relevant rules (required clinical criteria, documentation requirements, time limits), and the distilled rule set is cached in Supermemory as a structured JSON object (typically <2K tokens). This ensures Claude's context window is never exceeded during form-fill reasoning. If Claude returns a malformed or incomplete form-fill action, the agent retries with the raw field context re-injected and a stricter output schema prompt; after 3 failed attempts, the workflow is escalated to HITL review.

### Daytona Sandbox Lifecycle Management
Each agent execution is provisioned as an isolated Daytona sandbox via the Daytona SDK's programmatic API:
1. **Provisioning:** When a PA workflow enters a new agent phase, the FastAPI orchestrator calls `daytona.create()` with a pre-built Docker image containing Playwright, Browser Use, and the agent code. The sandbox is assigned the workflow ID as its label for tracking.
2. **Execution:** The sandbox runs the agent task as a single-shot process. Convex webhook URLs and session state are injected as environment variables at creation time.
3. **Teardown:** On task completion (success or failure), the agent writes its output to Convex, then the orchestrator calls `daytona.delete()` to destroy the sandbox. No sandbox persists beyond its task lifecycle — eliminating resource leaks and ensuring clean state for every execution.
4. **Pool Management:** A FastAPI background task maintains a warm pool of 3 pre-provisioned (but idle) sandboxes to minimize cold-start latency (~2–4s). When a sandbox is consumed, the pool manager asynchronously provisions a replacement. Under burst load, overflow requests queue in a Redis-backed FIFO with a configurable max depth (default: 20); requests exceeding the queue depth return a "capacity exceeded" status to the frontend for user retry.

## 4. Innovation
Most healthcare AI startups focus solely on predictive analytics or document parsing (OCR). PriorFlow fundamentally shifts the paradigm by introducing **agentic RPA**. Instead of building fragile CSS-selector based web scrapers, we deploy vision-language models capable of visual semantic understanding, meaning the agent can adapt when CoverMyMeds updates its UI. We are bringing actual "actionable" AI into the healthcare revenue cycle.

### Semantic Disambiguation of Portal Fields
When portal form fields are ambiguous (e.g., a field labeled simply "Details" or "Additional Information"), the agent employs a multi-signal reasoning strategy:
1. **DOM Context:** Surrounding labels, placeholder text, section headers, and field ordering provide structural hints.
2. **Payer Policy Reasoning:** The agent retrieves the cached payer policy rules from Supermemory and reasons over the policy's documentation requirements to infer what information the field expects — for example, a "Details" field under a "Clinical Justification" section on a UnitedHealthcare form for a biologic medication would be filled with the specific clinical criteria (prior treatment failures, lab results) that UHC's policy requires.
3. **Historical Pattern Matching:** Supermemory maintains a learned mapping of `(payer, form_type, field_label) → field_intent` from previously completed PA workflows, allowing the agent to resolve ambiguity faster on subsequent submissions to the same payer.

### Proprietary Training Signals & Clinical Reasoning Evolution
While the initial system uses vanilla Claude prompts with payer policy context, PriorFlow's architecture is designed to generate proprietary training signal that compounds over time:
- **Outcome-Labeled Datasets:** Every completed PA workflow produces a labeled tuple: `(patient_clinical_data, payer_policy_rules, generated_justification, form_field_mappings) → outcome (approved/denied/info_requested)`. Denied submissions with "insufficient clinical documentation" reasons become negative examples; approved submissions become positive examples. This outcome data is unavailable to general-purpose LLMs and represents a proprietary corpus.
- **Payer-Specific Fine-Tuning:** After accumulating sufficient outcome-labeled data per payer (target: 500+ labeled workflows per major payer), we can fine-tune a lightweight LoRA adapter on top of Claude/a smaller model that specializes in generating clinical justifications optimized for each payer's specific approval patterns — effectively learning "what UHC's medical directors actually approve" vs. "what Aetna's medical directors approve."
- **Field Mapping Distillation:** The historical `(payer, form_type, field_label) → field_intent` mappings accumulated in Supermemory can be distilled into a lookup table that reduces LLM calls for known form types, improving latency and cost while maintaining accuracy for novel form layouts via the full multi-signal reasoning path.

This creates a **clinical reasoning flywheel** that no new entrant can replicate without processing thousands of real PA workflows — a durable competitive moat beyond the initial vision-language agent innovation.

## 5. Feasibility
Our application is designed for guaranteed execution during the hackathon:
- **Test Environments Secured:** We already have sandbox access to CoverMyMeds, Claim.MD, and Stedi.
- **Scope limitation:** Rather than integrating directly with a real EMR (like Epic/Cerner), we supply pre-configured standardized mock JSON patient data.
- **Componentized Agents:** The workload is broken into three asynchronous agents: (1) Eligibility Checker, (2) Form Filler, and (3) Status Monitor. This modular approach allows for partial functionality rendering even if one downstream system fails.
- **Bot Detection Pre-Validation:** The single highest technical risk — CoverMyMeds' anti-automation stack — will be prototyped and validated in hours 0–2, before any agent development begins. If Browser Use's stealth mode fails against CoverMyMeds' specific anti-bot system (likely Akamai Bot Manager or PerimeterX), we will immediately pivot to one of the following validated alternatives: (a) using CoverMyMeds' test/sandbox environment which may have relaxed anti-bot protections, (b) routing through a residential proxy with Browser Use's humanized interaction mode, or (c) pre-recording the CoverMyMeds interaction and running the live demo against a simulated portal mirror. This risk is de-risked *before the clock starts* by running a probe session during setup.

### MVP Core & Fallback Strategy
The **Form Filler Agent (Agent 2)** is designated as the **MVP core** — if only one agent is fully functional for the demo, it will be this one: demonstrating live, intelligent, vision-based form navigation and clinical justification generation on CoverMyMeds is the single most compelling proof of our core thesis.

**Fallback tiers:**
- **Tier 1 (Full demo):** All three agents orchestrated end-to-end with real-time UI.
- **Tier 2 (Partial pipeline):** Form Filler Agent live on CoverMyMeds + Eligibility Agent on Stedi. Status Monitor is replaced with a Convex-powered mock status polling UI.
- **Tier 3 (Core demo):** Form Filler Agent only, with hardcoded eligibility data and a pre-recorded Status Monitor demo video.

## 6. Scalability Design
The architecture is inherently scalable by design:
- **Serverless/Stateless Workers:** The agent tasks are dispatched to independent containerized browsers. They can be scaled horizontally via standard container orchestration (Kubernetes or Daytona sandboxes).
- **Asynchronous Execution:** FastAPI handling async tasks ensures the orchestration layer is never blocked.
- **Real-Time Data Sync:** **Convex** serves as our distributed backend, scaling out effortlessly to handle thousands of concurrent PA status tracking requests via WebSockets without manual polling overhead.

### Concurrency & Rate Limiting
- **Browser Pool Sizing:** Each Daytona sandbox runs a single isolated Playwright browser instance. Under production load, a pool manager provisions up to N concurrent sandboxes (configurable; demo default = 3), with queued overflow via Redis-backed FIFO (see §3 Daytona Sandbox Lifecycle). Each sandbox is single-tenant — one PA workflow per browser — ensuring complete session isolation between concurrent jobs.
- **Payer Portal Rate Limiting:** To avoid detection or throttling by payer portals, we enforce per-domain rate limits: max 1 request per 2 seconds per portal domain, with jittered delays between form interactions (1–3s randomized). If a portal returns a 429 or CAPTCHA challenge, the agent backs off exponentially and alerts the HITL queue.
- **Convex Data Model:** Each PA workflow is a top-level Convex document (schema above). Concurrent workflows are fully isolated documents; Convex's ACID transactions ensure no cross-workflow state corruption. The real-time subscription model means the frontend subscribes only to the specific workflow document it's displaying, avoiding fan-out scaling issues.

### Supermemory Cache Invalidation Strategy
Payer policy documents change — sometimes quarterly, sometimes without notice. Stale cached rules generating incorrect clinical justifications is a **silent failure mode** that could undermine first-pass approval rates. PriorFlow addresses this with a dual invalidation mechanism:
1. **TTL-Based Expiry:** Each Supermemory policy cache entry carries a `cached_at` timestamp and a configurable TTL (default: 7 days for major payers, 3 days for payers with historically volatile policies). When an agent retrieves a cache entry past its TTL, the entry is marked stale — the agent re-fetches and re-summarizes the source policy PDF before proceeding, and the cache is refreshed.
2. **Outcome-Driven Invalidation:** If a PA submission using cached policy rules is denied with a reason citing "policy criteria not met" or "outdated documentation requirements," the denial event triggers an immediate cache invalidation for that payer-procedure pair. The next submission to that payer will force a full policy re-extraction, and the Laminar audit trail flags the stale-cache denial for review.
3. **Proactive Change Detection (Post-Hackathon):** A scheduled background job (daily) fetches the policy PDF URL for each cached payer-procedure pair and compares a content hash against the stored hash. If the hash differs, the cache is preemptively invalidated and re-summarized — ensuring the system stays current even before a denial signals staleness.

## 7. Ecosystem Thinking
We have strategically chosen open-source tools and sponsor technologies that organically fit together to form a greater ecosystem:
- **Vercel / Next.js:** Rapidly prototyping an instantaneous, reactive UI.
- **Browser Use / Anthropic Claude:** Suits document-heavy, cognitive automation flows and complex DOM reasoning.
- **Agentmail:** Adds an essential communication layer, alerting clinicians as soon as statuses flip from "Pending" to "Approved."
- **Laminar / HUD:** Ensures we can observe, trace, and debug LLM calls, providing the auditability required in a regulated space like healthcare.
- **Supermemory:** Caching previously extracted policy rules for faster processing in future workflows.

### Agentmail Notification Workflow
When a Convex mutation advances a PA workflow's status (e.g., `pending` → `approved`), a Convex action triggers an Agentmail API call with a structured message:

```
AgentmailMessage {
  to: clinician_email
  subject: "PA #{submission_id} — Status Update: {new_status}"
  body: {
    patient_name: string
    procedure: string (CPT code + description)
    old_status: string
    new_status: string
    payer: string
    timestamp: ISO-8601
    action_required: boolean   // true if status is "info_requested" or "denied"
    dashboard_link: string     // Deep link to the PA workflow in the frontend
  }
  priority: "high" if action_required else "normal"
}
```

This ensures clinicians receive actionable, structured notifications — not raw status dumps — with deep links back to PriorFlow's dashboard for immediate follow-up.

### Third-Party EHR Integration API Surface
To enable ecosystem extensibility beyond the hackathon's mock JSON data, PriorFlow exposes a simple REST API for external EHR systems to submit PA workflow requests programmatically:

```
POST /api/v1/pa-requests
Content-Type: application/json
Authorization: Bearer <api_key>

{
  "patient": {
    "first_name": "Maria",
    "last_name": "Santos",
    "date_of_birth": "1972-03-15",
    "member_id": "UHC-9928374",
    "group_number": "GRP-44210"
  },
  "clinical": {
    "diagnosis_codes": ["C50.911"],       // ICD-10
    "procedure_codes": ["J9271"],          // CPT/HCPCS
    "clinical_notes": "Patient presents with...",
    "supporting_documents": ["base64_encoded_pdf"]
  },
  "provider": {
    "npi": "1234567890",
    "tax_id": "XX-XXXXXXX",
    "facility_name": "Dallas Oncology Associates"
  },
  "payer": {
    "name": "UnitedHealthcare",
    "portal": "covermymeds"               // Target portal for submission
  }
}

Response 201:
{
  "workflow_id": "uuid",
  "status": "queued",
  "estimated_completion": "ISO-8601",
  "tracking_url": "https://app.priorflow.ai/workflows/{workflow_id}"
}
```

This endpoint accepts the same standardized EMR JSON schema used internally, making integration trivial for any EHR system that can emit FHIR-compatible patient and coverage resources. A lightweight FHIR-to-PriorFlow adapter would translate standard FHIR R4 `CoverageEligibilityRequest` and `Claim` resources into PriorFlow's schema, enabling plug-and-play integration with Epic MyChart, Cerner, Athenahealth, and other certified EHR systems.

## 8. User Impact
For the **provider/clinic**: Massive reduction in staffing costs and administrative burnout.
For the **patient**: Drastically reduced wait times for life-saving medication or critical procedures, improving overall health outcomes.
For the **payer**: Submission of standardized, comprehensive clinical justification packets reducing the time their medical directors spend reviewing claims and requesting "additional information."

### The Cost of Delay: Clinical Impact
Returning to Maria's case (§1): her 8-day PA delay for Keytruda is not an outlier — it is the median. For cancer patients, each week of treatment delay is associated with a 1.2–3.2% increase in mortality risk (BMC Medicine, 2020). For patients awaiting psychiatric medication PAs, delays correlate with ER visits and crisis episodes. PriorFlow does not merely save administrative time — it directly reduces the clinical harm caused by administrative bottlenecks.

### Projected Impact Metrics
- **Throughput:** A single PriorFlow instance can process approximately **40–60 PA submissions per 8-hour workday** (assuming ~8–12 minutes per end-to-end workflow including HITL review), compared to a human biller's average of 8–12 per day — a **5x productivity multiplier**.
- **Time Reduction:** Average PA resolution time reduced from **3–5 business days** (manual) to **under 2 minutes** for submission, with status monitoring automated thereafter.
- **First-Pass Approval Rate:** By pre-validating clinical documentation against cached payer policy rules before submission, PriorFlow targets a **>85% first-pass approval rate** vs. the industry average of ~60%, reducing costly resubmissions and appeals.
- **Cost per PA:** At scale, PriorFlow reduces the per-PA cost from an estimated $11 (human labor + overhead) to under $2 (LLM API costs + compute), representing an **80%+ cost reduction** per submission.

## 9. Market Awareness
The market for revenue cycle management and PA automation is massive, with incumbents like **Waystar** and **Change Healthcare** using legacy EDI technology or offshore labor. While newer startups exist, none dynamically navigate and reason over native web portals via multimodal web agents.

### Competitive Landscape
- **Legacy Incumbents (Waystar, Change Healthcare):** EDI-first, requiring complex integrations and long implementation timelines. They do not adapt to portal UI changes.
- **AI-Native Competitors:**
  - **Cohere Health:** Focuses on the payer side — building clinical intelligence for payers to auto-adjudicate PA requests. PriorFlow operates on the *provider* side, submitting PAs, making us complementary rather than directly competitive.
  - **Infinitus:** Uses voice AI to automate phone-based benefit verifications. PriorFlow addresses the *web portal* submission channel, which handles the majority of PA volume.
  - **Rhyme (formerly Olive AI's PA product):** API-based integration with specific EHRs. Requires enterprise contracts and EHR vendor cooperation — the exact bottleneck PriorFlow's BYOL model eliminates.
  - **Myndshft:** Automates PA via direct payer API integrations — fast for the ~15% of payers that have published APIs, but unable to reach the long tail of smaller payers who only offer web portals. PriorFlow's vision-language approach covers both API-connected and portal-only payers through a single architecture.
  - **Valer:** Focuses on PA tracking and status monitoring rather than submission automation. PriorFlow covers the full lifecycle — submission, justification generation, and monitoring — making Valer a potential complementary integration rather than a competitor.

By focusing primarily on **CoverMyMeds** (used by 950K+ providers), we tap directly into an existing, well-established distribution channel where no behavior change is required from the payer. Our vision-language model approach is the only one that can adapt to portal UI changes without code updates — a critical durability advantage over all listed competitors.

## 10. Team Execution Plan

### Team Roles & Ownership
| Owner | Role | Primary Responsibility | Relevant Background |
|-------|------|----------------------|---------------------|
| **Abhi Pasam** | Agent Lead | Form Filler Agent (MVP core), Browser Use integration, Claude prompt engineering | AI/ML systems experience, prior hackathon projects with LLM-driven automation |
| **Rishab Gupta** | Backend Lead | Eligibility Agent, FastAPI orchestration, Convex schema & mutations | Backend systems engineering, API design, real-time database experience |
| **Pranav Mannem** | Frontend + Integration | Next.js dashboard, Convex subscriptions, Agentmail integration, Status Monitor Agent | Full-stack development, healthcare-adjacent project experience, React/Next.js |

### Timeline
- **Hours 0–2:** **Critical risk de-risking.** Prototype Browser Use stealth mode against CoverMyMeds test portal to validate anti-bot bypass. Simultaneously set up API keys, repositories, and verify all portal logins. If bot detection fails, execute pivot plan (see §5 Bot Detection Pre-Validation) immediately.
- **Hours 2–4:** Construct the mock EMR JSON data structures (Maria's Keytruda PA as the primary test case). Define Convex schema and deploy initial mutations. Validate Stedi and Claim.MD sandbox connectivity.
- **Hours 4–10:** *Abhi:* Begin Form Filler Agent scaffolding — vision-based DOM interaction on CoverMyMeds. *Rishab:* Develop the Eligibility Agent (Agent 1) to navigate Stedi and Claim.MD test modes and parse coverage variables. *Pranav:* Begin Next.js dashboard layout and Convex subscription wiring.
- **Hours 10–18:** *Abhi:* Complete Form Filler Agent — LLM-driven clinical justification generation, HITL checkpoint flow, and submission confirmation. *Rishab:* FastAPI orchestration layer, inter-agent Convex hand-off logic, Agentmail integration. *Pranav:* Dashboard real-time status updates, workflow visualization, begin Status Monitor Agent (stretch).
- **Hours 18–20:** Establish end-to-end backend orchestration connecting all agents to the user dashboard. Begin Status Monitor Agent if ahead of schedule.
- **Hours 20–22:** **Integration checkpoint.** Full pipeline test: Maria's EMR JSON → Eligibility → Form Fill → Submit on CoverMyMeds. All three team members present for integration debugging. If the three-agent pipeline is not stable, execute Tier 2 or Tier 3 fallback (see §5).
- **Hours 22–24:** End-to-end testing, error handling optimization, demo rehearsal (minimum 2 dry runs), and preparation of the live demo flow.

### Buffer & Contingency
- 2-hour buffer built into hours 20–22 for integration debugging.
- If Status Monitor Agent is not complete by hour 20, it is cut — demo uses Tier 2 fallback with mock status polling.
- If Form Filler Agent encounters critical portal issues, we pivot to a screen-recorded demo with live narration of the architecture.
- **Pre-hackathon:** Bot detection probe session on CoverMyMeds will be completed before the hackathon starts to eliminate the single highest-risk unknown.

## 11. Risk Assessment
- **Risk:** Agent hallucinations during data entry.
  **Mitigation:** Human-in-the-loop (HITL) checkpoints. Agents pause and request confirmation before clicking "Submit to Payer," returning a snapshot of the filled form for clinic review. Each filled field includes a confidence score; fields below 0.8 confidence are visually flagged for human attention.
- **Risk:** CoverMyMeds blocks automated browsers (Bot detection).
  **Mitigation:** Multi-layer defense: (1) Browser Use's built-in stealth mode (randomized fingerprints, humanized mouse trajectories, realistic viewport/timezone), (2) residential proxy rotation to avoid IP-based blocking, (3) realistic inter-action delays (1–3s jitter). **Pre-validation:** This specific risk is tested against CoverMyMeds' live anti-bot stack in hours 0–2 before any agent development begins. If Browser Use stealth fails, validated fallback options include CoverMyMeds' sandbox/test environment (which may have relaxed detection), a simulated portal mirror for the demo, or a pre-recorded interaction sequence with live architecture narration.
- **Risk:** Payer portal unresponsiveness.
  **Mitigation:** Implemented resilient retry logic, asynchronous status polling, and exponential backoff within the Status Monitor agent. After 5 consecutive timeouts, the workflow is paused and the clinician is notified via Agentmail with a "manual intervention suggested" flag.
- **Risk:** LLM context window overflow on long payer policy documents.
  **Mitigation:** Chunked summarization pipeline — raw policy PDFs are split by heading, each section summarized to extract PA-relevant rules, and distilled results cached in Supermemory as structured JSON (<2K tokens). Clinical records exceeding token limits are similarly triaged: diagnosis codes and primary clinical notes are prioritized, with supplementary records available on-demand via a secondary retrieval call.
- **Risk:** Claude returns malformed or incomplete form-fill actions.
  **Mitigation:** Strict output schema validation on every agent action. On malformed output, the agent retries with re-injected field context and a tighter schema prompt. After 3 consecutive failures, the workflow escalates to HITL review with the partial form state preserved for manual completion.
- **Risk:** Supermemory cache staleness — payer policy documents change without notice, and stale cached rules could silently generate incorrect clinical justifications, leading to preventable denials.
  **Mitigation:** Dual invalidation strategy (see §6 Supermemory Cache Invalidation): TTL-based expiry (7-day default) forces periodic re-extraction; outcome-driven invalidation triggers immediate cache refresh when a denial cites outdated policy criteria. Post-hackathon, a proactive change-detection job (daily PDF hash comparison) preemptively invalidates stale entries before they cause denials.

## 12. Differentiation Strategy
Unlike traditional API-first approaches that require months of B2B negotiations and direct technical integrations with hospital EHRs and payer clearinghouses, PriorFlow uses a **"bring your own login" RPA model**. We act as an extension of the human worker rather than an enterprise integration. By demonstrating live, intelligent form-filling on the real CoverMyMeds test portal during our demo — using Maria's Keytruda PA as the end-to-end test case — we prove instantaneous time-to-value, entirely sidelining the typical multi-year healthcare sales cycle.

### Long-Term Defensibility
The obvious counter-argument to UI-based RPA is that CMS interoperability mandates (e.g., the CMS-0057-F rule requiring payers to implement Prior Auth APIs by 2027) could render portal navigation obsolete. We view this as an *accelerant*, not a threat:
1. **Regulatory timelines slip.** The 2027 mandate has already been delayed once; full payer API adoption will take 5–10 years given the fragmented US payer landscape.
2. **Portal navigation is our wedge, not our moat.** PriorFlow's core value is the *clinical reasoning engine* — the ability to read payer policy documents, understand clinical requirements, and generate compliant justifications. This intelligence layer transfers directly to API-based submission when payer APIs become available.
3. **Hybrid architecture.** PriorFlow's agent-first design allows us to route submissions through APIs where available and fall back to portal navigation where not — a capability no pure-API competitor can match during the multi-year transition period.

### The Data Flywheel: Compounding Competitive Advantage
PriorFlow's most durable moat is not the vision-language agent itself — it is the **proprietary data flywheel** generated by every completed PA workflow:

1. **Workflow → Outcome Label:** Each PA submission generates a labeled training example: `(clinical_data, payer_policy, generated_justification, field_mappings) → approval/denial/info_requested`. This outcome-labeled dataset is proprietary — no general-purpose LLM has access to it.
2. **Outcome Labels → Payer-Specific Fine-Tuning:** After accumulating 500+ labeled workflows per major payer, we fine-tune lightweight LoRA adapters that specialize in generating justifications optimized for each payer's specific approval patterns — learning what UHC's medical directors *actually approve* vs. what Aetna's medical directors *actually approve*.
3. **Fine-Tuned Models → Higher Approval Rates:** Improved first-pass approval rates drive more clinic adoption.
4. **More Adoption → More Workflow Data:** Each new clinic running PriorFlow generates more outcome-labeled data across more payers, drug categories, and procedure types.
5. **More Data → Better Models:** The cycle compounds.

After 10,000 labeled workflows, a new entrant using vanilla Claude prompts cannot match PriorFlow's payer-specific approval rates without years of data accumulation. **This is the moat: the clinical reasoning engine gets measurably better with every PA it processes, creating a compounding advantage that increases with scale.**
