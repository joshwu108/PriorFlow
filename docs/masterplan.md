# PriorFlow: AI-Powered Prior Authorization Agent Masterplan

## 1. Problem Definition
Prior authorization (PA) costs the US healthcare system approximately $35B/year in administrative overhead, burning the equivalent of 100K+ full-time nurses. 93% of physicians report that PA delays patient care, and the average PA request takes 3–5 business days to resolve manually. Existing solutions are manual, slow, error-prone, and require human operators navigating clunky web portals, fax machines, and phone calls. Providers desperately need an automated solution that directly interfaces with payer decision systems without requiring massive IT overhauls.

## 2. Vision Clarity
PriorFlow's vision is to eliminate administrative delays in patient care by acting as a highly autonomous, AI-driven digital worker. Our agent will seamlessly navigate real-world payer portals (like CoverMyMeds) and clearinghouses (like Claim.MD and Stedi), dynamically extract medical policy guidelines, read Electronic Medical Records (EMRs), parse complex forms, and intelligently submit prior authorizations—all faster and more accurately than a human biller. Our ultimate goal is **zero-touch prior authorizations**.

**Demo Success Metric:** A complete prior authorization submission — from EMR intake to confirmed payer submission — executed end-to-end in under 2 minutes on the CoverMyMeds test portal, with full audit trail captured in real time.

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

## 4. Innovation
Most healthcare AI startups focus solely on predictive analytics or document parsing (OCR). PriorFlow fundamentally shifts the paradigm by introducing **agentic RPA**. Instead of building fragile CSS-selector based web scrapers, we deploy vision-language models capable of visual semantic understanding, meaning the agent can adapt when CoverMyMeds updates its UI. We are bringing actual "actionable" AI into the healthcare revenue cycle.

### Semantic Disambiguation of Portal Fields
When portal form fields are ambiguous (e.g., a field labeled simply "Details" or "Additional Information"), the agent employs a multi-signal reasoning strategy:
1. **DOM Context:** Surrounding labels, placeholder text, section headers, and field ordering provide structural hints.
2. **Payer Policy Reasoning:** The agent retrieves the cached payer policy rules from Supermemory and reasons over the policy's documentation requirements to infer what information the field expects — for example, a "Details" field under a "Clinical Justification" section on a UnitedHealthcare form for a biologic medication would be filled with the specific clinical criteria (prior treatment failures, lab results) that UHC's policy requires.
3. **Historical Pattern Matching:** Supermemory maintains a learned mapping of `(payer, form_type, field_label) → field_intent` from previously completed PA workflows, allowing the agent to resolve ambiguity faster on subsequent submissions to the same payer.

## 5. Feasibility
Our application is designed for guaranteed execution during the hackathon:
- **Test Environments Secured:** We already have sandbox access to CoverMyMeds, Claim.MD, and Stedi.
- **Scope limitation:** Rather than integrating directly with a real EMR (like Epic/Cerner), we supply pre-configured standardized mock JSON patient data.
- **Componentized Agents:** The workload is broken into three asynchronous agents: (1) Eligibility Checker, (2) Form Filler, and (3) Status Monitor. This modular approach allows for partial functionality rendering even if one downstream system fails.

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
- **Browser Pool Sizing:** Each Daytona sandbox runs a single isolated Playwright browser instance. Under production load, a pool manager provisions up to N concurrent sandboxes (configurable; demo default = 3), with queued overflow. Each sandbox is single-tenant — one PA workflow per browser — ensuring complete session isolation between concurrent jobs.
- **Payer Portal Rate Limiting:** To avoid detection or throttling by payer portals, we enforce per-domain rate limits: max 1 request per 2 seconds per portal domain, with jittered delays between form interactions (1–3s randomized). If a portal returns a 429 or CAPTCHA challenge, the agent backs off exponentially and alerts the HITL queue.
- **Convex Data Model:** Each PA workflow is a top-level Convex document (schema above). Concurrent workflows are fully isolated documents; Convex's ACID transactions ensure no cross-workflow state corruption. The real-time subscription model means the frontend subscribes only to the specific workflow document it's displaying, avoiding fan-out scaling issues.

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

## 8. User Impact
For the **provider/clinic**: Massive reduction in staffing costs and administrative burnout.
For the **patient**: Drastically reduced wait times for life-saving medication or critical procedures, improving overall health outcomes.
For the **payer**: Submission of standardized, comprehensive clinical justification packets reducing the time their medical directors spend reviewing claims and requesting "additional information."

### Projected Impact Metrics
- **Throughput:** A single PriorFlow instance can process approximately **40–60 PA submissions per 8-hour workday** (assuming ~8–12 minutes per end-to-end workflow including HITL review), compared to a human biller's average of 8–12 per day.
- **Time Reduction:** Average PA resolution time reduced from **3–5 business days** (manual) to **under 2 minutes** for submission, with status monitoring automated thereafter.
- **First-Pass Approval Rate:** By pre-validating clinical documentation against cached payer policy rules before submission, PriorFlow targets a **>85% first-pass approval rate** vs. the industry average of ~60%, reducing costly resubmissions and appeals.

## 9. Market Awareness
The market for revenue cycle management and PA automation is massive, with incumbents like **Waystar** and **Change Healthcare** using legacy EDI technology or offshore labor. While newer startups exist, none dynamically navigate and reason over native web portals via multimodal web agents.

### Competitive Landscape
- **Legacy Incumbents (Waystar, Change Healthcare):** EDI-first, requiring complex integrations and long implementation timelines. They do not adapt to portal UI changes.
- **AI-Native Competitors:**
  - **Cohere Health:** Focuses on the payer side — building clinical intelligence for payers to auto-adjudicate PA requests. PriorFlow operates on the *provider* side, submitting PAs, making us complementary rather than directly competitive.
  - **Infinitus:** Uses voice AI to automate phone-based benefit verifications. PriorFlow addresses the *web portal* submission channel, which handles the majority of PA volume.
  - **Rhyme (formerly Olive AI's PA product):** API-based integration with specific EHRs. Requires enterprise contracts and EHR vendor cooperation — the exact bottleneck PriorFlow's BYOL model eliminates.

By focusing primarily on **CoverMyMeds** (used by 950K+ providers), we tap directly into an existing, well-established distribution channel where no behavior change is required from the payer. Our vision-language model approach is the only one that can adapt to portal UI changes without code updates — a critical durability advantage over all listed competitors.

## 10. Team Execution Plan

### Team Roles & Ownership
| Owner | Role | Primary Responsibility |
|-------|------|----------------------|
| **Abhi** | Agent Lead | Form Filler Agent (MVP core), Browser Use integration, Claude prompt engineering |
| **Teammate 2** | Backend Lead | Eligibility Agent, FastAPI orchestration, Convex schema & mutations |
| **Teammate 3** | Frontend + Integration | Next.js dashboard, Convex subscriptions, Agentmail integration, Status Monitor Agent |

### Timeline
- **Hours 0–4:** Setup API keys, repositories, and verify portal logins. Construct the mock EMR JSON data structures. Define Convex schema and deploy initial mutations.
- **Hours 4–10:** Develop the Eligibility Agent (Agent 1) to navigate Stedi and Claim.MD test modes and parse coverage variables. *Parallel:* Begin Form Filler Agent scaffolding.
- **Hours 10–18:** Implement the CoverMyMeds PA Form Filler Agent (Agent 2) — vision-based DOM interaction, LLM-driven clinical justification generation, and HITL checkpoint flow. *Parallel:* Frontend dashboard build.
- **Hours 18–20:** Establish the UI and real-time backend orchestration (Convex) connecting the user dashboard to the async agent loops. Begin Status Monitor Agent (stretch).
- **Hours 20–22:** **Integration checkpoint.** Full pipeline test: EMR JSON → Eligibility → Form Fill → Submit. If the three-agent pipeline is not stable, execute Tier 2 or Tier 3 fallback (see §5).
- **Hours 22–24:** End-to-end testing, error handling optimization, demo rehearsal, and preparation of the live demo flow.

### Buffer & Contingency
- 2-hour buffer built into hours 20–22 for integration debugging.
- If Status Monitor Agent is not complete by hour 20, it is cut — demo uses Tier 2 fallback with mock status polling.
- If Form Filler Agent encounters critical portal issues, we pivot to a screen-recorded demo with live narration of the architecture.

## 11. Risk Assessment
- **Risk:** Agent hallucinations during data entry.
  **Mitigation:** Human-in-the-loop (HITL) checkpoints. Agents pause and request confirmation before clicking "Submit to Payer," returning a snapshot of the filled form for clinic review.
- **Risk:** CoverMyMeds blocks automated browsers (Bot detection).
  **Mitigation:** Leverage cloud browser features with stealth plugins and humanized cursor movements built into Browser Use.
- **Risk:** Payer portal unresponsiveness.
  **Mitigation:** Implemented resilient retry logic, asynchronous status polling, and exponential backoff within the Status Monitor agent.
- **Risk:** LLM context window overflow on long payer policy documents.
  **Mitigation:** Chunked summarization pipeline — raw policy PDFs are split by heading, each section summarized to extract PA-relevant rules, and distilled results cached in Supermemory as structured JSON (<2K tokens). Clinical records exceeding token limits are similarly triaged: diagnosis codes and primary clinical notes are prioritized, with supplementary records available on-demand via a secondary retrieval call.
- **Risk:** Claude returns malformed or incomplete form-fill actions.
  **Mitigation:** Strict output schema validation on every agent action. On malformed output, the agent retries with re-injected field context and a tighter schema prompt. After 3 consecutive failures, the workflow escalates to HITL review with the partial form state preserved for manual completion.

## 12. Differentiation Strategy
Unlike traditional API-first approaches that require months of B2B negotiations and direct technical integrations with hospital EHRs and payer clearinghouses, PriorFlow uses a **"bring your own login" RPA model**. We act as an extension of the human worker rather than an enterprise integration. By demonstrating live, intelligent form-filling on the real CoverMyMeds test portal during our demo, we prove instantaneous time-to-value, entirely sidelining the typical multi-year healthcare sales cycle.

### Long-Term Defensibility
The obvious counter-argument to UI-based RPA is that CMS interoperability mandates (e.g., the CMS-0057-F rule requiring payers to implement Prior Auth APIs by 2027) could render portal navigation obsolete. We view this as an *accelerant*, not a threat:
1. **Regulatory timelines slip.** The 2027 mandate has already been delayed once; full payer API adoption will take 5–10 years given the fragmented US payer landscape.
2. **Portal navigation is our wedge, not our moat.** PriorFlow's core value is the *clinical reasoning engine* — the ability to read payer policy documents, understand clinical requirements, and generate compliant justifications. This intelligence layer transfers directly to API-based submission when payer APIs become available.
3. **Hybrid architecture.** PriorFlow's agent-first design allows us to route submissions through APIs where available and fall back to portal navigation where not — a capability no pure-API competitor can match during the multi-year transition period.
