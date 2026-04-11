"""Tenant isolation enforcement for Convex queries.

Per masterplan §10 Level 1:
  Multi-tenant queries must include a clinic_id filter. Queries against
  tenant-scoped tables without clinic_id are rejected at the application
  layer to prevent data leakage across clinics.
"""

from typing import Any

# Tables that require clinic_id filtering for all read operations.
TENANT_SCOPED_TABLES = frozenset({
    "patients",
    "eligibilityChecks",
    "paRequests",
    "agentRuns",
    "alerts",
})

# Query function names that are explicitly exempt from clinic_id filtering
# (e.g., system-level health checks or admin tools with separate auth).
EXEMPT_FUNCTIONS = frozenset({
    "system:health",
    "admin:metrics",
})


class TenantIsolationError(Exception):
    """Raised when a query is missing the required clinic_id filter."""


def validate_tenant_filter(
    function_name: str,
    args: dict[str, Any] | None,
) -> None:
    """Ensure queries to tenant-scoped tables include clinic_id.

    Raises TenantIsolationError if the function targets a tenant-scoped
    table and the args do not include a non-empty clinic_id.
    """
    if function_name in EXEMPT_FUNCTIONS:
        return

    table_name = function_name.split(":")[0] if ":" in function_name else ""
    if table_name not in TENANT_SCOPED_TABLES:
        return

    args = args or {}
    clinic_id = args.get("clinicId") or args.get("clinic_id")
    if not clinic_id:
        raise TenantIsolationError(
            f"Query '{function_name}' targets tenant-scoped table '{table_name}' "
            f"but is missing required 'clinicId' filter. All queries to "
            f"tenant-scoped tables must include a clinic_id to prevent "
            f"cross-tenant data access."
        )
