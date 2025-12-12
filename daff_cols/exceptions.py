"""
exceptions.py
DAFF COLS API v1.5 Custom Exceptions

This module defines the exception hierarchy for the COLS SDK.
It maps specific DAFF Error Codes (e.g., EM.44, EM.24) to Python exceptions,
allowing the consuming application to handle business flows (like payments)
programmatically rather than parsing raw error strings.
"""

from typing import Optional


class ColsApiError(Exception):
    """
    Base exception for all DAFF COLS API related errors.

    Attributes:
        message (str): Human-readable error description.
        error_code (str, optional): The specific DAFF error code (e.g., "EM.01").
        status_code (int, optional): The HTTP status code returned by the API.
    """

    def __init__(
            self,
            message: str,
            error_code: Optional[str] = None,
            status_code: Optional[int] = None
    ):
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        super().__init__(f"[{error_code or 'UNKNOWN'}] {message}")


class IcsValidationError(ColsApiError):
    """
    Raised when the provided metadata fails validation against the
    Integrated Cargo System (ICS) format rules.

    Common Triggers:
    - Invalid FID / Entry Number format (must be 9 Alphanumeric).
    - Invalid Branch ID (must be 6 Alphanumeric).
    - Mismatch between Branch ID and Entry Number owner.
    """
    pass


class PaymentRequiredError(ColsApiError):
    """
    Raised when the API rejects a lodgement due to outstanding fees.

    Ref: Business Rule BR.213
    Trigger: Error Code 'EM.44'

    Attributes:
        payment_url (str): The URL to the payment portal extracted from the error response.
    """

    def __init__(
            self,
            message: str,
            payment_url: str,
            error_code: str = "EM.44",
            status_code: Optional[int] = 402
    ):
        self.payment_url = payment_url
        super().__init__(message, error_code, status_code)

    def __str__(self):
        return f"[{self.error_code}] {self.message} | Payment URL: {self.payment_url}"


class SecurityError(ColsApiError):
    """
    Base class for security-related rejections.

    Common Triggers:
    - File size exceeds 20MB limit (Guide p.25).
    - Unauthorized file extension/MIME type.
    """
    pass


class VirusScanError(SecurityError):
    """
    Raised when the DAFF gateway detects a virus in the uploaded attachment.

    Ref: Business Rule BR.302
    Trigger: Error Code 'EM.24'
    """

    def __init__(
            self,
            message: str,
            error_code: str = "EM.24",
            status_code: Optional[int] = 400
    ):
        super().__init__(message, error_code, status_code)