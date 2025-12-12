"""
client.py
DAFF COLS API v1.5 Client

This module contains the main client class for interacting with the Cargo Online
Lodgement System. It encapsulates authentication, HTTP transport, and critical
business logic workflows (such as the 'LastDoc' transactional rule).

References:
- DAFF COLS API Guide v1.5
- Business Rules: BR.213 (Payment), BR.301 (LastDoc), BR.302 (Virus Scan)
"""

import re
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
import requests

from .models import (
    LodgementRequest,
    LodgementResponse,
    AttachmentMetadata,
    DocumentType
)
from .exceptions import (
    ColsApiError,
    PaymentRequiredError,
    IcsValidationError,
    VirusScanError,
    SecurityError
)


class DaffColsClient:
    """
    Main entry point for the DAFF COLS API.

    Handles:
    - Authentication (Ocp-Apim-Subscription-Key)
    - Environment switching (Vendor vs Prod)
    - Transactional logic (LastDoc flag management)
    - specialized Error parsing (Payment redirects, Virus alerts)
    """

    ENVIRONMENTS = {
        "vnd": "https://cols-vnd.daff.gov.au/api/v1",
        "prod": "https://cols.daff.gov.au/api/v1"
    }

    def __init__(self, subscription_key: str, environment: str = "vnd"):
        """
        Initialize the COLS Client.

        Args:
            subscription_key (str): The API key provided by DAFF.
            environment (str): 'vnd' for testing, 'prod' for live. Defaults to 'vnd'.
        """
        if environment not in self.ENVIRONMENTS:
            raise ValueError(f"Invalid environment. Must be one of: {list(self.ENVIRONMENTS.keys())}")

        self.base_url = self.ENVIRONMENTS[environment]
        self.session = requests.Session()

        # Default headers required for all requests
        self.session.headers.update({
            "Ocp-Apim-Subscription-Key": subscription_key,
            "Accept": "application/json",
            # Content-Type is set automatically by requests depending on payload (JSON vs Multipart)
        })

    def _handle_error(self, response: requests.Response, payload_context: str = ""):
        """
        Parses error responses to raise specific business exceptions.

        Logic:
        1. Checks for HTTP 402 or Error Code EM.44 -> PaymentRequiredError
        2. Checks for Error Code EM.24 -> VirusScanError
        3. Checks for Error Code EM.01 -> IcsValidationError
        """
        try:
            data = response.json()
            error_code = data.get("errorCode", "")
            message = data.get("message", response.text)
        except json.JSONDecodeError:
            # Fallback if response isn't JSON (e.g., 500 Gateway Error)
            data = {}
            error_code = ""
            message = response.text

        # --- Business Rule BR.213: Payment Required ---
        # Triggered by HTTP 402 OR explicit EM.44 code
        if response.status_code == 402 or error_code == "EM.44" or "EM.44" in message:
            # Regex to extract the payment URL from the message
            # Pattern looks for http/https followed by non-whitespace characters
            url_match = re.search(r'(https?://[^\s"]+)', message)
            payment_url = url_match.group(0) if url_match else "UNKNOWN_URL"

            raise PaymentRequiredError(
                message=f"Lodgement rejected due to outstanding fees. {message}",
                payment_url=payment_url,
                error_code="EM.44",
                status_code=response.status_code
            )

        # --- Business Rule BR.302: Virus Detected ---
        if error_code == "EM.24":
            raise VirusScanError(
                message=f"Security Alert: Virus detected in attachment. {message}",
                error_code="EM.24",
                status_code=response.status_code
            )

        # --- Validation Errors (ICS Format) ---
        if error_code == "EM.01" or response.status_code == 400:
            raise IcsValidationError(
                message=f"Validation Failed: {message}",
                error_code=error_code,
                status_code=response.status_code
            )

        # --- Generic API Failure ---
        if not response.ok:
            raise ColsApiError(
                message=f"API Request Failed: {message}",
                error_code=error_code,
                status_code=response.status_code
            )

    def create_lodgement(self, request_data: LodgementRequest) -> LodgementResponse:
        """
        Initializes a new lodgement transaction.

        Endpoint: POST /lodgements/addNewLodgement

        Args:
            request_data (LodgementRequest): The validated Pydantic model.

        Returns:
            LodgementResponse: Contains the LRN (Lodgement Reference Number).

        Raises:
            PaymentRequiredError: If account has outstanding debt (EM.44).
            IcsValidationError: If FID/Branch format is invalid.
        """
        url = f"{self.base_url}/lodgements/addNewLodgement"

        # Serialize using alias (camelCase) for the API
        payload = request_data.model_dump(by_alias=True, mode='json')

        try:
            response = self.session.post(url, json=payload, timeout=30)
        except requests.RequestException as e:
            raise ColsApiError(f"Network error during lodgement creation: {str(e)}")

        # Check for business logic errors (Payment, Validation)
        if not response.ok:
            self._handle_error(response, payload_context="create_lodgement")

        return LodgementResponse(**response.json())

    def upload_documents(
            self,
            lrn: str,
            files: List[Path],
            doc_types: List[DocumentType]
    ) -> List[LodgementResponse]:
        """
        Uploads a batch of documents sequentially, enforcing the 'LastDoc' rule.

        Endpoint: POST /lodgements/{lrn}/addAttachment

        Business Logic (BR.301):
        - Iterates through the file list.
        - Sets 'lastDoc=False' for items 0 to N-1.
        - Sets 'lastDoc=True' for item N (triggers assessment).

        Args:
            lrn (str): The Lodgement Reference Number from create_lodgement.
            files (List[Path]): List of file paths to upload.
            doc_types (List[DocumentType]): Corresponding document types.

        Returns:
            List[LodgementResponse]: The response for each uploaded file.

        Raises:
            VirusScanError: If a file is rejected by the gateway (EM.24).
            SecurityError: If file size > 20MB.
        """
        if len(files) != len(doc_types):
            raise ValueError("The number of files must match the number of document types.")

        url = f"{self.base_url}/lodgements/{lrn}/addAttachment"
        responses = []
        total_files = len(files)

        for index, (file_path, doc_type) in enumerate(zip(files, doc_types)):
            # BR.301: Determine if this is the final document to trigger assessment
            is_last_doc = (index == total_files - 1)

            # Validate file existence and size (Client-side check)
            if not file_path.exists():
                raise FileNotFoundError(f"File not found: {file_path}")

            if file_path.stat().st_size > 20 * 1024 * 1024:  # 20MB limit
                raise SecurityError(f"File {file_path.name} exceeds the 20MB limit.")

            # Construct Metadata
            metadata = AttachmentMetadata(
                document_type=doc_type,
                document_reference=file_path.stem[:50],  # Truncate to 50 chars per schema
                last_doc=is_last_doc
            )

            # Prepare Multipart Upload
            # Note: 'data' contains form fields, 'files' contains the binary
            form_data = metadata.model_dump(by_alias=True)

            # Convert boolean to string 'true'/'false' for multipart/form-data compatibility
            form_data['lastDoc'] = str(form_data['lastDoc']).lower()

            try:
                with open(file_path, 'rb') as f:
                    files_payload = {'file': (file_path.name, f, 'application/octet-stream')}

                    response = self.session.post(
                        url,
                        data=form_data,
                        files=files_payload,
                        timeout=60  # Higher timeout for file uploads
                    )

                    # Check for Virus (EM.24) or other errors
                    if not response.ok:
                        self._handle_error(response, payload_context=f"upload: {file_path.name}")

                    responses.append(LodgementResponse(**response.json()))

            except requests.RequestException as e:
                raise ColsApiError(f"Network error uploading {file_path.name}: {str(e)}")

        return responses