"""CoverMyMeds PA form field mappings and known data gaps."""

# Fields required on the CoverMyMeds new-request creation screen.
NEW_REQUEST_FIELDS: list[str] = [
    "medication.name",
    "patient.first_name",
    "patient.last_name",
    "patient.dob",
    "patient.gender",
    "patient.zip",
    "insurance.bin",
    "insurance.pcn",
    "insurance.rx_group",
    "diagnosis.icd10",
]

# Full set of PA form fields across all sections.
PA_FORM_FIELDS: list[str] = [
    # Patient demographics
    "patient.first_name",
    "patient.last_name",
    "patient.dob",
    "patient.gender",
    "patient.address.street",
    "patient.address.city",
    "patient.address.state",
    "patient.address.zip",
    "patient.member_id",
    # Provider info
    "provider.npi",
    "provider.first_name",
    "provider.last_name",
    "provider.address.street",
    "provider.address.city",
    "provider.address.state",
    "provider.address.zip",
    "provider.phone",
    "provider.fax",
    # Drug / therapy
    "medication.name",
    "medication.quantity",
    "medication.dosage_form",
    "medication.daw",
    "medication.days_supply",
    # Diagnosis
    "diagnosis.icd10",
    # Review type
    "review.urgent",
]

# Known fields missing from the MRN-00421 chart that must use placeholder values.
KNOWN_GAPS_MRN_00421: list[str] = [
    "patient.address — not present in chart data (placeholder used)",
    "patient.gender — not present in chart data (inferred from first name)",
    "provider.address — not present in chart data (placeholder used)",
]
