```markdown
# DAFF COLS API Python SDK

![Python Version](https://img.shields.io/badge/python-3.9%2B-blue)
![Pydantic](https://img.shields.io/badge/pydantic-v2-green)
![Status](https://img.shields.io/badge/status-production--ready-success)

A robust, enterprise-grade Python client for the **Australian Department of Agriculture, Fisheries and Forestry (DAFF) Cargo Online Lodgement System (COLS) API v1.5**.

This SDK is designed for **B2G (Business-to-Government)** integrations, encapsulating complex business rules, strict validation logic, and transactional workflows required by the Integrated Cargo System (ICS).

---

## 🚀 Key Features

### 1. Strict & Corrected Data Validation
- **FID / Entry Number:** Corrects the Official Guide's documentation error. Enforces **9-character Alphanumeric** validation (Regex: `^[A-Z0-9]{9}$`) instead of numeric-only.
- **Australian Phone Numbers:** Enforces strict regex patterns (`^0[23478]\d{8}$`) required by the "Make Enquiry" schema.
- **Pydantic v2 Models:** All requests and responses are strongly typed, ensuring data integrity before it leaves your system.

### 2. Automated Transactional Logic
- **"LastDoc" Management (BR.301):** The COLS API requires a specific boolean flag sequence for file uploads to trigger the assessment engine.
- **The Solution:** The `upload_documents` method automatically handles this logic. It flags the final file in a batch as `lastDoc=True` and all preceding files as `False`, preventing stuck transactions.

### 3. Actionable Business Error Handling
Instead of generic HTTP errors, this SDK parses DAFF-specific error codes into Python exceptions:
- **Payment Required (EM.44):** Automatically extracts the Payment Portal URL from the error message and raises a `PaymentRequiredError`, allowing you to redirect users immediately.
- **Virus Detected (EM.24):** Raises a `VirusScanError` if the DAFF gateway rejects a file due to malware (BR.302).
- **ICS Validation (EM.01):** Traps specific format violations.

---

## 📂 Project Structure

```text
.
├── main.py                 # CLI Demo Script (Entry Point)
├── requirements.txt        # Project dependencies
├── README.md               # Documentation
└── daff_cols/              # The SDK Package
    ├── __init__.py
    ├── client.py           # Main DaffColsClient class
    ├── models.py           # Pydantic Request/Response models
    └── exceptions.py       # Custom Business Logic Exceptions
```

---

## 🛠️ Installation & Setup

### 1. Install Dependencies
This project requires Python 3.9+ and relies on `requests` and `pydantic`.

```bash
pip install -r requirements.txt
```

*(Or manually: `pip install requests pydantic`)*

### 2. Configuration (Security)
**Never hardcode your API keys.** This SDK is designed to read credentials from environment variables or secure injection.

To run the demo, export your DAFF Subscription Key:

```bash
# Linux / macOS
export DAFF_SUBSCRIPTION_KEY="your_actual_api_key_here"

# Windows (PowerShell)
$env:DAFF_SUBSCRIPTION_KEY="your_actual_api_key_here"
```

---

## 💻 Usage Example

Here is how to initialize the client and handle the specific **Payment Required** workflow:

```python
import os
from daff_cols.client import DaffColsClient
from daff_cols.models import LodgementRequest
from daff_cols.exceptions import PaymentRequiredError

# 1. Initialize Client
client = DaffColsClient(
    subscription_key=os.getenv("DAFF_SUBSCRIPTION_KEY"),
    environment="vnd"  # 'vnd' for Test, 'prod' for Live
)

# 2. Create a Valid Request
req = LodgementRequest(
    entry_number="AEPF09999",  # Valid 9-char Alphanumeric
    branch_id="BR0001",
    contact_phone="0400123456",
    contact_email="broker@example.com",
    contact_name="Jane Doe"
)

# 3. Submit with Business Logic Handling
try:
    response = client.create_lodgement(req)
    print(f"Success! LRN: {response.lrn}")

except PaymentRequiredError as e:
    # The SDK has already parsed the error and extracted the URL
    print(f"⚠️ Payment Required!")
    print(f"Please redirect the user to: {e.payment_url}")

except Exception as e:
    print(f"An error occurred: {e}")
```

---

## 🧪 Running the Demo

The included `main.py` script demonstrates the full lifecycle:
1.  Authenticates (or warns if key is missing).
2.  Submits a Lodgement.
3.  **Mock Fallback:** If authentication fails (e.g., no key provided), it switches to a "Mock LRN" mode to demonstrate the file upload logic without crashing.
4.  Uploads dummy PDF files using the correct `lastDoc` sequence.

```bash
python main.py
```

**Sample Output:**
```text
🇦🇺  DAFF COLS API Client Demo (VND)
==========================================
📝 Prepared Lodgement: FID=AEPF09999 | Branch=BR0001
🚀 Submitting Lodgement Request...

💰 PAYMENT REQUIRED (EM.44)
   Reason: Lodgement rejected due to outstanding fees.
   👉 ACTION: Redirect user to: https://www.daff.gov.au/payments/...
```

---

## 📜 License

This project is provided as open-source software. Please ensure you comply with the DAFF Terms of Service when connecting to the live COLS environment.
```