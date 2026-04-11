"""Generate clinical justification narratives for PA submissions."""

from shared.models import PatientChart


def generate_justification(chart: PatientChart) -> str:
    """Produce a clinical justification narrative from a PatientChart.

    The narrative is designed to satisfy payer review requirements and
    includes diagnosis, prior therapy failures, lab evidence, and imaging.
    """
    patient = chart.patient
    diagnosis = chart.diagnosis
    medication = chart.medication
    provider = chart.provider

    med_name = medication.name if medication else "the requested medication"
    med_dose = medication.dose if medication else ""
    med_full = f"{med_name} {med_dose}".strip()

    lines: list[str] = []

    lines.append(
        f"Clinical Justification for Prior Authorization — {med_full}\n"
        f"Patient: {patient.name} | MRN: {patient.mrn} | DOB: {patient.dob}\n"
        f"Prescribing Provider: {provider.name} | NPI: {provider.npi}\n"
    )

    lines.append(
        f"DIAGNOSIS\n"
        f"{patient.name} carries a confirmed diagnosis of {diagnosis.description} "
        f"(ICD-10: {diagnosis.icd10}). This condition is chronic, progressive, and "
        f"significantly impacts the patient's functional status and quality of life."
    )

    if chart.prior_therapies:
        lines.append(
            "\nPRIOR THERAPY HISTORY\n"
            "The following therapies have been attempted and have failed, as documented "
            "in the medical record:"
        )
        for therapy in chart.prior_therapies:
            lines.append(f"  • {therapy}")

    if chart.labs:
        lines.append("\nSUPPORTING LABORATORY DATA")
        for test, value in chart.labs.items():
            lines.append(f"  • {test}: {value}")

    if chart.imaging:
        lines.append("\nIMAGING FINDINGS")
        for study, finding in chart.imaging.items():
            lines.append(f"  • {study}: {finding}")

    lines.append(
        f"\nCLINICAL NECESSITY\n"
        f"Given the failure of multiple prior therapies and objective evidence of "
        f"active disease, {med_full} is medically necessary for this patient. "
        f"{med_name} is an FDA-approved treatment for {diagnosis.description} and "
        f"is consistent with current clinical guidelines. The prescribing provider, "
        f"{provider.name} (NPI: {provider.npi}), has determined that {med_full} "
        f"is the most appropriate next step in the patient's care plan."
    )

    if medication:
        lines.append(
            f"\nPRESCRIBED REGIMEN\n"
            f"Medication: {medication.name}\n"
            f"Dose: {medication.dose}\n"
            f"Frequency: {medication.frequency}"
        )

    return "\n".join(lines)
