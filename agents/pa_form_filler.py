"""
Agent 2: PA Form Filler (CoverMyMeds).

Logs into the real CoverMyMeds portal, starts a new PA request,
fills the form with chart data, writes clinical justification, and submits.

This is the CORE DEMO FEATURE — the "money" agent.

Uses Browser Use Cloud SDK for stealth browser automation.

Owned by Dev 3.
"""

import json
import logging
from pathlib import Path
from typing import Any

from agents.base import (
    load_chart,
    get_sensitive_data,
    get_env_value,
    get_prescriber_email,
)
from agents.browser_use_client import AsyncBrowserUse
from server.observability import initialize_laminar, set_redacted_previews, set_trace_metadata
from tools.hpse_flat_pipeline import (
    build_policy_context_for_prompt,
    format_policy_block_for_pa_prompt,
)
from shared.constants import (
    COVERMYMEDS_URL,
    COVERMYMEDS_KEY_URL,
    DEFAULT_MAX_STEPS_PA_FILLER,
    DEFAULT_MAX_ACTIONS_PER_STEP,
)

try:
    from lmnr import Laminar, observe
except Exception:  # noqa: BLE001
    Laminar = None  # type: ignore[assignment]

    def observe(**_kwargs):  # type: ignore[no-redef]
        def _decorator(fn):
            return fn

        return _decorator

# Browser Use Cloud profile ID
CLOUD_PROFILE_ID = get_env_value(
    "BROWSER_USE_PROFILE_ID", "bcf273d4-abc4-40c4-b506-8ad330d4c678"
)
CLOUD_MODEL = (
    get_env_value("BROWSER_USE_MODEL")
    or get_env_value("BROWSER_USE_LLM")
    or "claude-sonnet-4.6"
)
EXTRACTION_DIR = Path("output") / "minimax"
logger = logging.getLogger(__name__)


def _load_chart_for_key_flow(mrn: str) -> dict:
    """Load chart for key flow; empty dict when unknown MRN or load failure (with warnings)."""
    if mrn == "UNKNOWN":
        logger.warning(
            "key flow chart fallback: MRN is UNKNOWN; proceeding without chart JSON — "
            "post-processing will skip chart-based finalization"
        )
        return {}
    try:
        return load_chart(mrn)
    except FileNotFoundError:
        logger.warning(
            "key flow chart fallback: no chart file for MRN %s — post-processing will skip "
            "chart-based finalization",
            mrn,
        )
        return {}
    except Exception:
        logger.warning(
            "key flow chart fallback: failed to load chart for MRN %s",
            mrn,
            exc_info=True,
        )
        return {}


def _format_phone(raw: str) -> str:
    """Normalize phone to XXX-XXX-XXXX format for CoverMyMeds."""
    digits = "".join(c for c in raw if c.isdigit())
    if len(digits) == 7:
        digits = "555" + digits  # prefix area code for short numbers
    if len(digits) == 10:
        return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"
    logger.warning(
        "phone format fallback: could not normalize to 10 digits (digit_count=%s, raw_len=%s); "
        "returning raw input for CoverMyMeds",
        len(digits),
        len(raw),
    )
    return raw


def _infer_gender(first_name: str) -> str:
    """Simple heuristic for demo purposes — infer gender from first name."""
    female_names = {"jane", "sarah", "lisa", "mary", "emily", "anna", "emma", "jessica", "ashley"}
    male_names = {"david", "john", "james", "robert", "michael", "william", "daniel", "mark", "tom"}
    lower = first_name.lower()
    if lower in female_names:
        return "Female"
    if lower in male_names:
        return "Male"
    logger.warning(
        "gender inference fallback: first name not in demo heuristic lists; defaulting to Female "
        "(verify patient gender in portal if needed)"
    )
    return "Female"


def _load_minimax_extraction(mrn: str) -> dict[str, Any] | None:
    path = EXTRACTION_DIR / f"{mrn}_extraction.json"
    if not path.exists():
        return None
    try:
        with path.open() as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _pick(extracted: dict[str, Any] | None, section: str, field: str, fallback: str) -> str:
    if extracted:
        value = extracted.get(section, {}).get(field)
        if value is not None and str(value).strip():
            return str(value).strip()
    return fallback


def _trace_demographics(chart: dict[str, Any]) -> dict[str, str]:
    patient = chart.get("patient", {})
    insurance = chart.get("insurance", {})
    return {
        "name": str(patient.get("name", "")),
        "first_name": str(patient.get("first_name", "")),
        "last_name": str(patient.get("last_name", "")),
        "dob": str(patient.get("dob", "")),
        "mrn": str(patient.get("mrn", "")),
        "member_id": str(insurance.get("member_id", "")),
        "group_number": str(insurance.get("rx_group", "")),
    }


def _build_task_prompt(
    mrn: str,
    chart: dict,
    prescriber_email: str,
    extracted: dict[str, Any] | None = None,
) -> str:
    """Build the agent task prompt from chart data."""
    patient = chart["patient"]
    insurance = chart["insurance"]
    medication = chart.get("medication") or {}
    diagnosis = chart["diagnosis"]
    provider = chart["provider"]

    # Prefer MiniMax extraction values for prompt fields.
    first_name = _pick(extracted, "patient", "first_name", patient["first_name"])
    last_name = _pick(extracted, "patient", "last_name", patient["last_name"])
    payer = _pick(extracted, "insurance", "payer", insurance.get("payer", ""))
    member_id = _pick(extracted, "insurance", "member_id", insurance["member_id"])
    bin_value = _pick(extracted, "insurance", "bin", insurance["bin"])
    pcn_value = _pick(extracted, "insurance", "pcn", insurance["pcn"])
    rx_group = _pick(extracted, "insurance", "rx_group", insurance["rx_group"])
    diagnosis_code = _pick(extracted, "diagnosis", "icd10", diagnosis["icd10"])
    diagnosis_desc = _pick(extracted, "diagnosis", "description", diagnosis["description"])
    med_name = _pick(extracted, "medication", "name", medication.get("name", "Humira"))
    med_dose = _pick(extracted, "medication", "dose", medication.get("dose", ""))
    med_quantity = _pick(extracted, "medication", "quantity", "1")
    med_days_supply = _pick(extracted, "medication", "days_supply", "30")
    med_dosage_form = _pick(extracted, "medication", "dosage_form", "Kit")

    provider_name = _pick(extracted, "provider", "name", provider["name"])
    provider_name_parts = provider_name.replace("Dr. ", "").strip().split(" ", 1)
    provider_first = provider_name_parts[0] if provider_name_parts else ""
    provider_last = provider_name_parts[1] if len(provider_name_parts) > 1 else ""

    # Format DOB from YYYY-MM-DD to MM/DD/YYYY
    dob_raw = _pick(extracted, "patient", "dob", patient["dob"])
    dob_parts = dob_raw.split("-")
    dob_formatted = f"{dob_parts[1]}/{dob_parts[2]}/{dob_parts[0]}" if len(dob_parts) == 3 else dob_raw

    # Format phone numbers
    provider_phone = _format_phone(_pick(extracted, "provider", "phone", provider.get("phone", "")))
    provider_fax = _format_phone(_pick(extracted, "provider", "fax", provider.get("fax", "")))

    # Infer gender
    extracted_gender = _pick(extracted, "patient", "gender", "")
    patient_gender = extracted_gender or _infer_gender(first_name)
    missing_fields = extracted.get("missing_fields", []) if extracted else []

    policy_ctx = build_policy_context_for_prompt(chart)
    policy_section = (
        format_policy_block_for_pa_prompt(policy_ctx) if policy_ctx else ""
    )

    return f"""
You are a prior authorization specialist. Submit a PA request on CoverMyMeds.
IMPORTANT: Be efficient — combine actions, avoid unnecessary scrolling/searching.

═══ STEP 1: LOGIN ═══
Log in if needed (skip if already on dashboard):
    Click on the username text box and enter the username `cmm_username`
    Click on the password text box and enter the password `cmm_password`
    Click on the login button

2FA HANDLING (only if prompted):
  a) Click "Send me an email" to trigger the code.
  b) Open a NEW TAB  do not make any chnages to the current tab → https://mail.google.com
  c) Click the VERY TOP/NEWEST email from Okta (subject: "One-time verification code").
     CRITICAL: Always pick the newest email at the top, NEVER an older one.
  d) Copy the 6-digit code from the email body.
  e) Switch back to CoverMyMeds tab.
  f) Click "Enter a verification code instead" if you see that option.
  g) Type the code into the input field and click Verify.
  If it says failed to fetch click the verify button again

═══ STEP 2: NEW REQUEST ═══
Click "New Request" on the dashboard. Fill the request creation form:
  - Medication: "{med_name}" → select from autocomplete dropdown
  - Primary Diagnosis: "{diagnosis_code}" → select "{diagnosis_code} - {diagnosis_desc}" from autocomplete, then click "Continue"
  - Patient: First="{first_name}", Last="{last_name}", Gender="{patient_gender}", DOB="{dob_formatted}", Zip="75001"
  - Click "Continue" to advance past patient demographics
  - Insurance: BIN="{bin_value}", PCN="{pcn_value}", Group="{rx_group}"

Wait for forms list. Select the VERY FIRST form in the list by clicking its "Start Request" button.
DO NOT click "Show More Forms" — just pick the first available form.
If an interstitial "medications may be covered" page appears, click "Continue Prior Auth".

═══ STEP 3: FILL PA FORM — PATIENT SECTION ═══
  - Member ID: "{member_id}"
  - Street: "123 Main St" (placeholder — data gap)
  - City: "Dallas" (placeholder)
  - State: select "Texas"
  - Zip: "75001"

═══ STEP 4: FILL PA FORM — DRUG SECTION ═══
  - Quantity: "{med_quantity}"
  - Dosage Form: select "{med_dosage_form}" from dropdown (use closest available option if exact text missing)
  - DAW: select "No"
  - Days Supply: "{med_days_supply}"

═══ STEP 5: FILL PA FORM — PROVIDER SECTION ═══
  - NPI: "{provider['npi']}"
  - First: "{provider_first}", Last: "{provider_last}"
  - Street: "456 Medical Dr" (placeholder — data gap)
  - City: "Dallas" (placeholder)
  - State: select "Texas"
  - Zip: "75001"
  - Phone: "{provider_phone}" (format XXX-XXX-XXXX)
  - Fax: "{provider_fax}"

═══ STEP 6: TYPE OF REVIEW ═══
  - Urgent review: select "No"

═══ STEP 7: SUBMIT ═══
Click "Send To Prescriber" (NOT "Send To Plan").
  - Select "Email" method → "Continue"
  - Enter prescriber email: {prescriber_email} → "Send email"
  - Confirm the email was sent successfully.
{policy_section}
Data provenance:
  - Prefer extracted chart fields from PDF ingestion when available.
  - Payer hint: "{payer}"
  - Missing fields from extraction: {", ".join(missing_fields) if missing_fields else "none"}
"""


def _build_key_task_prompt(
    access_key: str,
    patient_last: str,
    dob_formatted: str,
    prescriber_email: str,
) -> str:
    return f"""
You are a prior authorization specialist. A pharmacy has initiated a PA request
and sent a fax with an access key. Complete the PA using the key.

If login is required first, use username `cmm_username` and password `cmm_password`.

═══ STEP 1: ENTER ACCESS KEY ═══
You are on the CoverMyMeds key lookup page.
Enter the following information:
  - Access Key: {access_key}
  - Patient Last Name: {patient_last}
  - Date of Birth: {dob_formatted} (format MM/DD/YYYY)

Click "Find Request" or the submit button. Wait for the form to load.

═══ STEP 2: REVIEW & FILL ═══
Review what's been pre-filled by the pharmacy.
Fill in any missing required fields using placeholder values if needed.

═══ STEP 3: SUBMIT ═══
Click "Send To Prescriber" and enter: {prescriber_email}
Select "Email" method, confirm and send.
"""


@observe(
    name="agent.pa_form_filler.run",
    span_type="TOOL",
    tags=["component:agent", "agent:pa_form_filler", "portal:covermymeds"],
    ignore_input=True,
    ignore_output=True,
)
async def fill_covermymeds_pa(mrn: str):
    """Drive the CoverMyMeds portal to submit a prior authorization.

    Flow: Login → New Request → Enter med + demographics → Select form →
    Fill Caremark ePA fields → Send To Prescriber.
    """
    initialize_laminar()
    set_trace_metadata(
        {
            "component": "agent",
            "agent_type": "pa_form_filler",
            "portal": "covermymeds",
        }
    )

    # Pre-load chart data
    chart = load_chart(mrn)
    demographics = _trace_demographics(chart)
    extracted = _load_minimax_extraction(mrn)
    sensitive = get_sensitive_data()
    if not sensitive.get("cmm_username") or not sensitive.get("cmm_password"):
        raise RuntimeError("CMM_USERNAME/CMM_PASSWORD are not configured")
    prescriber_email = get_prescriber_email()
    if not prescriber_email:
        raise RuntimeError("PRESCRIBER_EMAIL is not configured")
    task_prompt = _build_task_prompt(
        mrn,
        chart,
        prescriber_email=prescriber_email,
        extracted=extracted,
    )
    set_redacted_previews(input_text=task_prompt, demographics=demographics)

    # Create cloud client
    client = AsyncBrowserUse(
        api_key=get_env_value("BROWSER_USE_API_KEY"),
    )

    # Create session with synced profile (CoverMyMeds auth cookies)
    session = await client.sessions.create_session(
        profile_id=CLOUD_PROFILE_ID,
        start_url=COVERMYMEDS_URL,
    )
    print(f"🌐 Cloud session: {session.id}")
    if hasattr(session, "live_url"):
        print(f"👁️  Live view: {session.live_url}")

    try:
        # Run the browser automation task
        task = await client.tasks.create_task(
            session_id=session.id,
            llm=CLOUD_MODEL,
            task=task_prompt,
            start_url=COVERMYMEDS_URL,
            allowed_domains=["*.covermymeds.com", "*.covermymeds.health"],
            sensitive_data={
                "cmm_username": sensitive["cmm_username"],
                "cmm_password": sensitive["cmm_password"],
            },
            system_prompt_extension=(
                "EFFICIENCY RULES:\n"
                "- Combine multiple input actions per step. Fill adjacent fields together.\n"
                "- NEVER click 'Show More Forms' — always select the first matching form.\n"
                "- For dropdowns, use select_dropdown action directly.\n"
                "- If a field is not visible, scroll to find it — don't navigate away.\n"
                "- If input shows 'Invalid', clear the field first then re-enter.\n"
                "- Do NOT create files, write notes, or make todo lists — just fill the form.\n"
            ),
            thinking=True,
            flash_mode=True,
        )

        # Stream progress — brief delay to let task register
        import asyncio as _asyncio
        await _asyncio.sleep(2)
        print(f"🤖 Task started (flash mode): {task.id}")
        async for step in task.stream(interval=2):
            step_num = getattr(step, "number", "?")
            goal = getattr(step, "next_goal", getattr(step, "status", ""))
            url = getattr(step, "url", "")
            print(f"   📍 Step {step_num}: {goal} ({url})")

        # Get final result via direct API call (more reliable than complete() after stream)
        result = await client.tasks.get_task(task.id)
        print(f"✅ Task completed: {getattr(result, 'status', 'done')}")
        set_redacted_previews(
            input_text=task_prompt,
            output_text=getattr(result, "output", "") or str(result),
            demographics=demographics,
        )

        # Post-process: generate justification and record submission
        submission = await _post_process(mrn, chart, result)
        return submission

    except Exception as e:
        print(f"❌ Agent failed for {mrn}: {e}")
        logger.warning("PA form filler failed for %s", mrn, exc_info=True)
        # Try to salvage result if task actually completed
        try:
            task_result = await client.tasks.get_task(task.id)
            if task_result.is_success:
                print(f"⚠️  Task actually succeeded despite error. Output: {task_result.output}")
                submission = await _post_process(mrn, chart, task_result)
                return submission
        except Exception:
            logger.warning("Failed to salvage PA task result for %s", mrn, exc_info=True)
        raise RuntimeError(f"PA form filler failed for {mrn}: {e}") from e
    finally:
        try:
            await client.sessions.update_session(
                session.id,
                action="stop",
            )
        except Exception:
            logger.warning("Failed to stop PA form filler session for %s", mrn, exc_info=True)
        try:
            await client.close()
        except Exception:
            logger.warning("Failed to close PA form filler client for %s", mrn, exc_info=True)


async def _post_process(mrn: str, chart: dict, cloud_result) -> dict:
    """Delegate PA submission finalization to the dedicated service layer."""
    from server.services.pa_finalization import finalize_pa_submission

    return await finalize_pa_submission(mrn, chart, cloud_result, logger=logger)


@observe(
    name="agent.pa_form_filler.key_flow",
    span_type="TOOL",
    tags=[
        "component:agent",
        "agent:pa_form_filler",
        "portal:covermymeds",
        "flow:key_lookup",
    ],
    ignore_input=True,
    ignore_output=True,
)
async def fill_covermymeds_from_key(
    access_key: str, patient_last: str, patient_dob: str, mrn: str = "UNKNOWN"
):
    """Handle pharmacy-initiated PA: enter an access key from a fax.

    Flow: Navigate to key.covermymeds.com → Enter key + patient info →
    Review pre-populated form → Fill missing clinical info → Submit.
    """
    # Format DOB for the form
    dob_parts = patient_dob.split("-")
    dob_formatted = (
        f"{dob_parts[1]}/{dob_parts[2]}/{dob_parts[0]}"
        if len(dob_parts) == 3
        else patient_dob
    )
    initialize_laminar()
    set_trace_metadata(
        {
            "component": "agent",
            "agent_type": "pa_form_filler",
            "portal": "covermymeds",
            "flow": "key_lookup",
        }
    )

    client = AsyncBrowserUse(
        api_key=get_env_value("BROWSER_USE_API_KEY"),
    )
    sensitive = get_sensitive_data()
    if not sensitive.get("cmm_username") or not sensitive.get("cmm_password"):
        raise RuntimeError("CMM_USERNAME/CMM_PASSWORD are not configured")
    prescriber_email = get_prescriber_email()
    if not prescriber_email:
        raise RuntimeError("PRESCRIBER_EMAIL is not configured")
    chart = load_chart(mrn) if mrn != "UNKNOWN" else {}
    demographics = _trace_demographics(chart) if chart else {
        "last_name": patient_last,
        "dob": patient_dob,
        "mrn": mrn,
    }
    task_prompt = _build_key_task_prompt(
        access_key=access_key,
        patient_last=patient_last,
        dob_formatted=dob_formatted,
        prescriber_email=prescriber_email,
    )
    set_redacted_previews(input_text=task_prompt, demographics=demographics)

    session = await client.sessions.create_session(
        profile_id=CLOUD_PROFILE_ID,
        start_url=COVERMYMEDS_KEY_URL,
    )
    print(f"🌐 Cloud session (key flow): {session.id}")

    try:
        task = await client.tasks.create_task(
            session_id=session.id,
            llm=CLOUD_MODEL,
            task=task_prompt,
            start_url=COVERMYMEDS_KEY_URL,
            allowed_domains=["*.covermymeds.com", "*.covermymeds.health"],
            sensitive_data={
                "cmm_username": sensitive["cmm_username"],
                "cmm_password": sensitive["cmm_password"],
            },
            thinking=True,
            system_prompt_extension=(
                "Be efficient. Fill adjacent fields together. "
                "Do NOT create files or notes — just fill the form."
            ),
        )

        print(f"🤖 Key flow task started: {task.id}")
        async for step in task.stream():
            step_num = getattr(step, "number", "?")
            goal = getattr(step, "next_goal", getattr(step, "status", ""))
            print(f"   📍 Step {step_num}: {goal}")

        result = await client.tasks.get_task(task.id)
        print(f"✅ Key flow completed")
        set_redacted_previews(
            input_text=task_prompt,
            output_text=getattr(result, "output", "") or str(result),
            demographics=demographics,
        )

        # Post-process
        chart = _load_chart_for_key_flow(mrn)
        if chart:
            submission = await _post_process(mrn, chart, result)
            return submission
        return {
            "status": "submitted",
            "access_key": access_key,
            "output": getattr(result, "output", str(result)),
        }

    except Exception as e:
        print(f"❌ Key flow agent failed: {e}")
        logger.warning("PA key flow failed for %s", mrn, exc_info=True)
        return None
    finally:
        try:
            await client.sessions.update_session(
                session.id,
                action="stop",
            )
        except Exception:
            logger.warning("Failed to stop PA key flow session for %s", mrn, exc_info=True)
        try:
            await client.close()
        except Exception:
            logger.warning("Failed to close PA key flow client for %s", mrn, exc_info=True)
