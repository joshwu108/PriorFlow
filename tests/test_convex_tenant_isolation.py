"""
Convex tenant isolation lint rule tests.

Per masterplan §10 Level 1 testing strategy:
  Mock tests asserting that queries without a clinic_id filter throw an
  error via the lint rule. Every tenant-scoped table (patients,
  eligibilityChecks, paRequests, agentRuns, alerts) must require
  clinic_id in query args to prevent cross-tenant data leakage.

Coverage:
  • Queries without clinic_id are rejected for every tenant-scoped table
  • Queries WITH clinic_id pass validation
  • Non-tenant-scoped (exempt) functions bypass the check
  • Empty/None clinic_id values are rejected
  • Both camelCase and snake_case clinic_id keys accepted
"""

import pytest

from tools.tenant_isolation import (
    TENANT_SCOPED_TABLES,
    EXEMPT_FUNCTIONS,
    TenantIsolationError,
    validate_tenant_filter,
)


# ──────────────────────────────────────────────────────────────────────────────
# Queries WITHOUT clinic_id — must raise TenantIsolationError
# ────────────────────────────────────────────────────────────────��─────────────


class TestMissingClinicId:
    def test_patients_query_without_clinic_id_raises(self):
        with pytest.raises(TenantIsolationError, match="clinic_id"):
            validate_tenant_filter("patients:list", {})

    def test_patients_query_with_none_args_raises(self):
        with pytest.raises(TenantIsolationError, match="clinic_id"):
            validate_tenant_filter("patients:getByMrn", None)

    def test_eligibility_query_without_clinic_id_raises(self):
        with pytest.raises(TenantIsolationError, match="clinic_id"):
            validate_tenant_filter("eligibilityChecks:list", {"mrn": "MRN-00421"})

    def test_pa_requests_query_without_clinic_id_raises(self):
        with pytest.raises(TenantIsolationError, match="clinic_id"):
            validate_tenant_filter("paRequests:getByMrn", {"mrn": "MRN-00421"})

    def test_agent_runs_query_without_clinic_id_raises(self):
        with pytest.raises(TenantIsolationError, match="clinic_id"):
            validate_tenant_filter("agentRuns:list", {})

    def test_alerts_query_without_clinic_id_raises(self):
        with pytest.raises(TenantIsolationError, match="clinic_id"):
            validate_tenant_filter("alerts:list", {})


# ──────────────────────────────────────────────────────────────────────────────
# Queries WITH clinic_id — must pass
# ──────────────────────────────────────────────────────────────────────────────


class TestValidClinicId:
    def test_patients_query_with_camel_case_clinic_id_passes(self):
        validate_tenant_filter("patients:list", {"clinicId": "clinic_abc"})

    def test_patients_query_with_snake_case_clinic_id_passes(self):
        validate_tenant_filter("patients:list", {"clinic_id": "clinic_abc"})

    def test_pa_requests_query_with_clinic_id_passes(self):
        validate_tenant_filter(
            "paRequests:getByMrn",
            {"mrn": "MRN-00421", "clinicId": "clinic_xyz"},
        )

    def test_eligibility_query_with_clinic_id_passes(self):
        validate_tenant_filter(
            "eligibilityChecks:list",
            {"clinicId": "clinic_123"},
        )

    def test_agent_runs_query_with_clinic_id_passes(self):
        validate_tenant_filter(
            "agentRuns:list",
            {"clinicId": "clinic_456"},
        )

    def test_alerts_query_with_clinic_id_passes(self):
        validate_tenant_filter(
            "alerts:list",
            {"clinicId": "clinic_789"},
        )


# ──────────────────────────────────────────────────────────────────────────────
# Empty/None clinic_id values — must be rejected
# ──────────────────────────────────────────────────────────────────────────────


class TestEmptyClinicId:
    def test_empty_string_clinic_id_raises(self):
        with pytest.raises(TenantIsolationError):
            validate_tenant_filter("patients:list", {"clinicId": ""})

    def test_none_clinic_id_raises(self):
        with pytest.raises(TenantIsolationError):
            validate_tenant_filter("patients:list", {"clinicId": None})

    def test_zero_clinic_id_raises(self):
        with pytest.raises(TenantIsolationError):
            validate_tenant_filter("patients:list", {"clinicId": 0})


# ──────────────────────────────────────────────────────────────────────────────
# Exempt functions — bypass clinic_id check
# ──────────────────────────────────────────────────────────────────────────────


class TestExemptFunctions:
    def test_system_health_bypasses_check(self):
        validate_tenant_filter("system:health", {})

    def test_admin_metrics_bypasses_check(self):
        validate_tenant_filter("admin:metrics", {})

    def test_non_tenant_table_bypasses_check(self):
        validate_tenant_filter("settings:get", {})


# ──────────────────────────────────────────────────────────────────────────────
# All tenant-scoped tables are covered
# ──────────────────────────────────────────────────────────��───────────────────


class TestAllTablesEnforced:
    @pytest.mark.parametrize("table", sorted(TENANT_SCOPED_TABLES))
    def test_each_tenant_table_rejects_missing_clinic_id(self, table):
        with pytest.raises(TenantIsolationError):
            validate_tenant_filter(f"{table}:list", {})

    @pytest.mark.parametrize("table", sorted(TENANT_SCOPED_TABLES))
    def test_each_tenant_table_accepts_valid_clinic_id(self, table):
        validate_tenant_filter(f"{table}:list", {"clinicId": "clinic_test"})


# ──────────────────────────────────────────────────────────────────────────────
# Error message quality
# ──────────────────────────────────────────────────────────────────────────────


class TestErrorMessages:
    def test_error_includes_function_name(self):
        with pytest.raises(TenantIsolationError, match="patients:getByMrn"):
            validate_tenant_filter("patients:getByMrn", {})

    def test_error_includes_table_name(self):
        with pytest.raises(TenantIsolationError, match="patients"):
            validate_tenant_filter("patients:list", {})

    def test_error_mentions_cross_tenant(self):
        with pytest.raises(TenantIsolationError, match="cross-tenant"):
            validate_tenant_filter("patients:list", {})
