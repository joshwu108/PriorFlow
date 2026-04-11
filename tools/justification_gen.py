"""
Clinical justification narrative generator.

Builds a medical necessity justification from patient chart data.
Used by Agent 2 (PA Form Filler) to populate the justification
field on CoverMyMeds PA forms.

This is a deterministic template-based generator. For LLM-enhanced
narratives, the PA agent can augment this with Supermemory context.
"""

from shared.models import PatientChart


def generate_justification(chart: PatientChart) -> str:
    """Generate a medical necessity justification narrative from chart data.

    Includes patient demographics, diagnosis, prior therapies, lab results,
    imaging findings, and provider attestation.
    """
    sections = []

    # Patient identification and diagnosis
    sections.append(
        f"Patient {chart.patient.name} (MRN: {chart.patient.mrn}, DOB: {chart.patient.dob}) "
        f"presents with {chart.diagnosis.description} (ICD-10: {chart.diagnosis.icd10})."
    )

    # Requested medication
    if chart.medication:
        sections.append(
            f"Requesting authorization for {chart.medication.name} "
            f"{chart.medication.dose} {chart.medication.frequency}. "
            f"This medication is medically necessary for the management of the patient's condition."
        )

    # Prior therapies (step therapy documentation)
    if chart.prior_therapies:
        therapies_text = "; ".join(chart.prior_therapies)
        sections.append(
            f"The patient has previously trialed the following therapies with inadequate response or intolerance: "
            f"{therapies_text}. "
            f"These prior therapy failures establish medical necessity for the requested medication."
        )

    # Lab results
    if chart.labs:
        lab_entries = []
        for lab_name, lab_value in chart.labs.items():
            lab_entries.append(f"{lab_name}: {lab_value}")
        labs_text = "; ".join(lab_entries)
        sections.append(
            f"Relevant laboratory findings: {labs_text}. "
            f"These results support the clinical diagnosis and treatment plan."
        )

    # Imaging
    if chart.imaging:
        imaging_entries = []
        for study_name, finding in chart.imaging.items():
            imaging_entries.append(f"{study_name}: {finding}")
        imaging_text = "; ".join(imaging_entries)
        sections.append(
            f"Imaging studies: {imaging_text}."
        )

    # Provider attestation
    sections.append(
        f"Prescribing provider: {chart.provider.name} (NPI: {chart.provider.npi}), "
        f"{chart.provider.practice}. "
        f"The above information is true and accurate. "
        f"The requested therapy is medically necessary and appropriate for this patient's condition."
    )

    return "\n\n".join(sections)
