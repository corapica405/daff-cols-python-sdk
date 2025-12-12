"""
main.py
DAFF COLS SDK Demonstration

This script simulates a real-world B2G integration scenario using the
'daff_cols' package. It demonstrates strict validation, error handling
(Payment/Virus), and the transactional file upload workflow.

Usage:
    export DAFF_SUBSCRIPTION_KEY="your_api_key_here"
    python main.py
"""

import os
import sys
from pathlib import Path
from typing import List

# --- Package Imports ---
from daff_cols.client import DaffColsClient
from daff_cols.models import LodgementRequest, DocumentType
from daff_cols.exceptions import (
    PaymentRequiredError,
    IcsValidationError,
    VirusScanError,
    ColsApiError
)

# --- Configuration ---
ENV = "vnd"  # Vendor/Test Environment

def create_dummy_files() -> List[Path]:
    """Helper to create dummy PDF files for the upload demonstration."""
    files = [Path("invoice_sample.pdf"), Path("packing_list.pdf")]
    for f in files:
        # Create a dummy file with 1KB of data
        with open(f, "wb") as pdf:
            pdf.write(b"%PDF-1.4 dummy content" * 50)
    return files

def cleanup_files(files: List[Path]):
    """Clean up dummy files."""
    for f in files:
        if f.exists():
            f.unlink()

def main():
    print(f"\n🇦🇺  DAFF COLS API Client Demo ({ENV.upper()})")
    print("==========================================")

    # 1. Security & Configuration
    api_key = os.getenv("DAFF_SUBSCRIPTION_KEY", "PLACEHOLDER_KEY")

    if api_key == "PLACEHOLDER_KEY":
        print("⚠️  WARNING: 'DAFF_SUBSCRIPTION_KEY' environment variable not set.")
        print("   Using a placeholder key. API calls will fail authentication.")
        print("   (Script will proceed using MOCK data to demonstrate logic)\n")

    # Initialize Client
    client = DaffColsClient(subscription_key=api_key, environment=ENV)

    # 2. Prepare Lodgement Request
    # Note: We use 'AEPF09999' to satisfy the ^[A-Z0-9]{9}$ regex
    # and '0400123456' to satisfy the Australian phone regex.
    req = LodgementRequest(
        entry_number="AEPF09999",
        branch_id="BR0001",
        contact_phone="0400123456",
        contact_email="broker@example.com",
        contact_name="John Doe",
        general_declaration=True
    )

    print(f"📝 Prepared Lodgement: FID={req.entry_number} | Branch={req.branch_id}")

    lrn = None

    # 3. Submit Lodgement (with Business Logic Error Handling)
    try:
        print("🚀 Submitting Lodgement Request...")
        response = client.create_lodgement(req)

        if response.success:
            lrn = response.lrn
            print(f"✅ Success! LRN Generated: {lrn}")
        else:
            print(f"❌ Failed without exception: {response.message}")

    except PaymentRequiredError as e:
        # --- CRITICAL REQUIREMENT: Handle EM.44 ---
        print("\n💰 PAYMENT REQUIRED (EM.44)")
        print(f"   Reason: {e.message}")
        print(f"   👉 ACTION: Redirect user to: {e.payment_url}")
        print("   (Stopping demo here as payment is required to proceed)")
        return

    except IcsValidationError as e:
        print(f"\n🚫 Validation Error (EM.01): {e.message}")
        print("   👉 ACTION: Check FID format or Branch ID permissions.")
        return

    except ColsApiError as e:
        print(f"\n💥 API Error: {e.message}")
        print("   (⚠️ API Call failed. Proceeding with MOCK LRN to demonstrate file upload logic...)")
        lrn = "MOCK-LRN-DEMO"

    # 4. Upload Documents (The "LastDoc" Logic)
    if lrn:
        print(f"\n📂 Starting Batch Upload for LRN: {lrn}")

        # Create dummy files on disk
        files_to_upload = create_dummy_files()
        doc_types = [DocumentType.COMMERCIAL_INVOICE, DocumentType.PACKING_LIST]

        try:
            # This method handles the lastDoc=True logic internally
            # If we are in Mock mode, this will likely fail with 404 or 401,
            # but we wrap it to show the flow.
            upload_responses = client.upload_documents(
                lrn=lrn,
                files=files_to_upload,
                doc_types=doc_types
            )

            for i, resp in enumerate(upload_responses):
                print(f"   ⬆️  File {i+1} Uploaded: {'Success' if resp.success else 'Failed'}")

            print("\n✅ Transaction Complete. Assessment Engine Triggered.")

        except VirusScanError as e:
            print(f"\n☣️  VIRUS DETECTED (EM.24)!")
            print(f"   Message: {e.message}")
            print("   👉 ACTION: Quarantine file and notify security.")

        except ColsApiError as e:
            print(f"   ❌ Upload failed (Expected in Mock Mode): {e.message}")

        except Exception as e:
            print(f"   ❌ Unexpected error: {e}")

        finally:
            print("\n🧹 Cleaning up temporary files...")
            cleanup_files(files_to_upload)
            print("👋 Demo Finished.")

if __name__ == "__main__":
    main()