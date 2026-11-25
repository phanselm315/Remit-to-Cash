"""Schema v1 (spec section 5). Money is Decimal with two places, never float."""

from r2c.schema.entities import (  # noqa: F401
    Adjustment,
    Claim,
    ClaimPayment,
    Deposit,
    ExceptionItem,
    LinePayment,
    ProviderAdjustment,
    Remittance,
    ServiceLine,
    Source,
    Sourced,
)
from r2c.schema.output import RunOutput  # noqa: F401

SCHEMA_VERSION = "v1"
