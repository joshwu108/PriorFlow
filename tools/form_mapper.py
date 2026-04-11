"""
CoverMyMeds form field mappings.

Defines the fields expected on PA forms and new request creation,
plus known data gaps for reference patients.

Used by Agent 2 (PA Form Filler) to map chart data to form fields
and report which fields could not be filled.
"""

# Fields required to create a new PA request on CoverMyMeds.
# These map to the "Start a New Request" form fields.
NEW_REQUEST_FIELDS: dict[str, str] = {
    "medication.name": "Drug name / generic name",
    "patient.first_name": "Patient first name",
    "patient.last_name": "Patient last name",
    "patient.dob": "Patient date of birth",
    "insurance.bin": "Pharmacy BIN number",
    "insurance.pcn": "Processor Control Number",
    "insurance.rx_group": "Rx Group number",
    "insurance.member_id": "Insurance member ID",
    "insurance.payer": "Insurance payer name",
}

# Full PA form fields on CoverMyMeds (after request is created).
# Maps dotted path to human-readable field description.
PA_FORM_FIELDS: dict[str, str] = {
    # Patient demographics
    "patient.first_name": "Patient first name",
    "patient.last_name": "Patient last name",
    "patient.dob": "Patient date of birth",
    "patient.gender": "Patient gender",
    "patient.phone": "Patient phone number",
    "patient.address.street": "Patient street address",
    "patient.address.city": "Patient city",
    "patient.address.state": "Patient state",
    "patient.address.zip": "Patient ZIP code",
    # Insurance
    "insurance.payer": "Insurance payer name",
    "insurance.member_id": "Insurance member ID",
    "insurance.bin": "Pharmacy BIN",
    "insurance.pcn": "Processor Control Number",
    "insurance.rx_group": "Rx Group number",
    "insurance.plan_name": "Plan name",
    # Provider
    "provider.npi": "Prescriber NPI",
    "provider.first_name": "Prescriber first name",
    "provider.last_name": "Prescriber last name",
    "provider.phone": "Prescriber phone",
    "provider.fax": "Prescriber fax",
    "provider.practice": "Practice name",
    "provider.address.street": "Practice street address",
    "provider.address.city": "Practice city",
    "provider.address.state": "Practice state",
    "provider.address.zip": "Practice ZIP code",
    # Medication
    "medication.name": "Drug name",
    "medication.dose": "Dosage / strength",
    "medication.frequency": "Frequency / directions",
    "medication.quantity": "Quantity",
    "medication.dosage_form": "Dosage form (tablet, injection, etc.)",
    "medication.days_supply": "Days supply",
    "medication.ndc": "NDC number",
    # Diagnosis
    "diagnosis.icd10": "ICD-10 diagnosis code",
    "diagnosis.description": "Diagnosis description",
    # Clinical
    "clinical.justification": "Medical necessity justification narrative",
    "clinical.prior_therapies": "Prior therapies tried and failed",
    "clinical.labs": "Relevant lab results",
}

# Known data gaps for MRN-00421 (Jane Doe / Humira).
# These fields are required by CoverMyMeds but not present in the chart data.
KNOWN_GAPS_MRN_00421: list[str] = [
    "GAP: patient.address — not in chart data (street, city, state, zip)",
    "GAP: patient.gender — not in chart data",
    "GAP: patient.phone — not in chart data",
    "GAP: provider.address — not in chart data (street, city, state, zip)",
    "GAP: medication.quantity — not specified in chart",
    "GAP: medication.dosage_form — not specified in chart",
    "GAP: medication.days_supply — not specified in chart",
]
