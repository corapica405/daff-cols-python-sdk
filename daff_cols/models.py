"""
models.py
DAFF COLS API v1.5 Data Models

This module defines the Pydantic models for the Cargo Online Lodgement System (COLS).
It enforces strict validation rules based on the Official Guide and real-world
integration requirements (specifically correcting the FID/Entry Number documentation error).

References:
- DAFF COLS API Guide v1.5
- Business Rules (BR)
"""

from enum import Enum
from typing import Optional, Any
from pydantic import (
    BaseModel,
    Field,
    field_validator,
    ConfigDict,
    EmailStr,
    AliasGenerator
)
from pydantic.alias_generators import to_camel


class DocumentType(str, Enum):
    """
    Supported Document Types for COLS.

    Ref: Guide Page 19 (JSON Example) & Industry Standards.
    Note: This list represents common types. The API accepts specific codes.
    """
    AIRWAY_BILL = "AWB"
    BILL_OF_LADING = "BOL"
    COMMERCIAL_INVOICE = "INV"
    PACKING_LIST = "PAK"
    PACKING_DECLARATION = "DEC"
    TREATMENT_CERTIFICATE = "TRT"
    MANUFACTURER_DECLARATION = "MDF"
    PERMIT = "PRM"
    OTHER = "OTH"


class ColsBaseModel(BaseModel):
    """
    Base model configuration for all COLS models.

    - Converts Python snake_case to API camelCase automatically.
    - Strips whitespace from strings.
    """
    model_config = ConfigDict(
        alias_generator=AliasGenerator(serialization_alias=to_camel),
        populate_by_name=True,
        str_strip_whitespace=True,
        validate_assignment=True
    )


class LodgementRequest(ColsBaseModel):
    """
    Payload for initializing a new Lodgement.

    Ref: Guide Page 15 (Make Enquiry / Add Lodgement Schema).
    """

    # DOC CORRECTION: Guide p.15 says '9 n' (numeric), but real-world usage
    # and p.19 example ("AEPF09999") confirm this is Alphanumeric.
    entry_number: str = Field(
        ...,
        pattern=r"^[A-Z0-9]{9}$",
        description="Full Import Declaration (FID) / Entry Number. Exactly 9 Alphanumeric characters."
    )

    # Ref: Guide p.15 - Branch ID
    branch_id: str = Field(
        ...,
        pattern=r"^[A-Z0-9]{6}$",
        description="Customs Broker Branch ID. Exactly 6 Alphanumeric characters."
    )

    # Ref: Guide p.10 & Make Enquiry Schema
    # Strict Australian phone validation: 10 digits, starts with 02, 03, 04, 07, 08.
    contact_phone: str = Field(
        ...,
        pattern=r"^0[23478]\d{8}$",
        description="Australian contact number. Must be 10 digits starting with 02, 03, 04, 07, or 08."
    )

    contact_email: EmailStr = Field(
        ...,
        description="Email address for status notifications."
    )

    contact_name: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description="Name of the lodging broker/clerk."
    )

    # Ref: Guide p.15 - Mandatory declaration
    general_declaration: bool = Field(
        default=True,
        description="Acknowledgement of truth and accuracy of information."
    )

    @field_validator('entry_number', 'branch_id', mode='before')
    @classmethod
    def to_uppercase(cls, v: Any) -> Any:
        """Ensure FID and Branch ID are always uppercase before validation."""
        if isinstance(v, str):
            return v.upper()
        return v

    @field_validator('contact_phone', mode='before')
    @classmethod
    def sanitize_phone(cls, v: Any) -> Any:
        """Remove spaces, dashes, or brackets before regex validation."""
        if isinstance(v, str):
            return ''.join(filter(str.isdigit, v))
        return v


class AttachmentMetadata(ColsBaseModel):
    """
    Metadata sent alongside file uploads.

    Ref: Guide Page 27 (BR.301 - LastDoc Logic).
    """

    document_type: DocumentType = Field(
        ...,
        description="The classification code of the document."
    )

    document_reference: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Reference number for the doc (e.g., Invoice Number)."
    )

    # CRITICAL: BR.301
    # If True, this triggers the DAFF assessment engine.
    last_doc: bool = Field(
        default=False,
        description="Flag indicating if this is the final document in the transaction."
    )


class LodgementResponse(ColsBaseModel):
    """
    Standard response wrapper for Lodgement actions.

    Handles parsing of LRN and specific error codes for business logic.
    """

    success: bool = Field(
        ...,
        description="High-level success status of the HTTP request."
    )

    lrn: Optional[str] = Field(
        default=None,
        alias="lodgementReferenceNumber",
        description="The DAFF generated Lodgement Reference Number."
    )

    message: Optional[str] = Field(
        default=None,
        description="Human-readable status message."
    )

    # Used for handling EM.44 (Payment) and EM.24 (Virus)
    error_code: Optional[str] = Field(
        default=None,
        alias="errorCode",
        description="Specific DAFF error code (e.g., EM.44, EM.24)."
    )

    payment_url: Optional[str] = Field(
        default=None,
        description="Extracted URL if error_code is EM.44 (Payment Required)."
    )

    @property
    def is_payment_required(self) -> bool:
        """Helper to check if the response indicates outstanding fees (BR.213)."""
        return self.error_code == "EM.44"

    @property
    def is_security_violation(self) -> bool:
        """Helper to check if a virus was detected (BR.302)."""
        return self.error_code == "EM.24"