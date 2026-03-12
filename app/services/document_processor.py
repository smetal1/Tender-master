"""Auto-sign, stamp, and prepare tender response documents."""

import io
import logging
import os
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.document import Document, DocumentType
from app.models.tender import Tender
from app.models.user import User

logger = logging.getLogger(__name__)

UPLOAD_DIR = "uploads"
SIGNED_DIR = "uploads/signed"


def ensure_dirs():
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    os.makedirs(SIGNED_DIR, exist_ok=True)


class DocumentProcessor:
    """Handles document signing, stamping, and auto-response generation."""

    def __init__(self, db: Session):
        self.db = db
        ensure_dirs()

    def sign_and_stamp_pdf(self, doc: Document, user: User) -> str | None:
        """Apply digital signature and company stamp to a PDF document."""
        try:
            from PyPDF2 import PdfReader, PdfWriter
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas

            if not os.path.exists(doc.file_path):
                logger.error(f"Document not found: {doc.file_path}")
                return None

            reader = PdfReader(doc.file_path)
            writer = PdfWriter()

            for page in reader.pages:
                writer.add_page(page)

            # Create overlay with signature and stamp
            overlay_buffer = io.BytesIO()
            c = canvas.Canvas(overlay_buffer, pagesize=A4)

            # Add signature if available
            if user.signature_path and os.path.exists(user.signature_path):
                c.drawImage(user.signature_path, 400, 50, width=120, height=50)
            else:
                c.setFont("Helvetica", 10)
                c.drawString(400, 60, f"Signed by: {user.contact_person or user.company_name}")
                c.drawString(400, 48, f"Date: {datetime.utcnow().strftime('%d-%m-%Y')}")

            # Add company stamp if available
            if user.company_stamp_path and os.path.exists(user.company_stamp_path):
                c.drawImage(user.company_stamp_path, 50, 50, width=80, height=80)
            else:
                c.setFont("Helvetica-Bold", 8)
                c.drawString(50, 70, user.company_name)
                c.drawString(50, 58, "AUTHORIZED SIGNATORY")

            c.save()
            overlay_buffer.seek(0)

            # Merge overlay with last page
            overlay_reader = PdfReader(overlay_buffer)
            if overlay_reader.pages:
                last_page = writer.pages[-1]
                last_page.merge_page(overlay_reader.pages[0])

            # Save signed document
            signed_filename = f"signed_{os.path.basename(doc.file_path)}"
            signed_path = os.path.join(SIGNED_DIR, signed_filename)
            with open(signed_path, "wb") as f:
                writer.write(f)

            doc.is_signed = 2  # signed and stamped
            doc.signed_path = signed_path
            self.db.commit()

            return signed_path

        except Exception as e:
            logger.error(f"Failed to sign document: {e}")
            return None

    def generate_cover_letter(self, tender: Tender, user: User) -> str:
        """Generate an auto-prepared cover letter for tender submission."""
        letter = f"""
{user.company_name}
{user.contact_person or ""}
{user.email}
{user.phone or ""}

Date: {datetime.utcnow().strftime('%d %B %Y')}

To,
{tender.organization or "The Tender Issuing Authority"}
{tender.department or ""}

Subject: Submission of Tender - {tender.tender_id}
Reference: {tender.title}

Dear Sir/Madam,

We, {user.company_name}, hereby submit our bid for the above-referenced tender.
We have carefully reviewed all tender documents and confirm our understanding of
the scope of work, terms, and conditions.

Tender Details:
- Tender ID: {tender.tender_id}
- Title: {tender.title}
- Category: {tender.category or "N/A"}

We confirm the following:
1. All required documents are enclosed as per the tender requirements.
2. We meet the eligibility criteria specified in the tender document.
3. Our bid is valid for the period specified in the tender.
{"4. EMD of " + tender.currency + " " + f"{tender.emd_amount:,.2f}" + " is enclosed." if tender.emd_amount else ""}

We look forward to a favorable consideration of our bid.

Yours faithfully,

{user.contact_person or user.company_name}
{user.company_name}
Authorized Signatory
""".strip()
        return letter

    def generate_technical_response(self, tender: Tender, user: User) -> str:
        """Generate a template technical bid response."""
        response = f"""
TECHNICAL BID RESPONSE
{'=' * 50}

Tender Reference: {tender.tender_id}
Tender Title: {tender.title}
Submitted by: {user.company_name}

1. COMPANY PROFILE
   Company Name: {user.company_name}
   Years of Experience: {user.years_of_experience or "N/A"}
   Annual Turnover: {user.annual_turnover or "N/A"}
   Contact: {user.contact_person or "N/A"}

2. UNDERSTANDING OF SCOPE
   [Based on tender description]
   {tender.description or "Refer to tender document for detailed scope."}

3. PROPOSED METHODOLOGY
   [To be filled based on specific requirements]
   - Approach: As per tender specifications
   - Timeline: As per tender schedule
   - Quality Assurance: ISO compliant processes

4. RELEVANT EXPERIENCE
   [List of similar projects completed]

5. TEAM COMPOSITION
   [Key personnel details]

6. COMPLIANCE MATRIX
   [Document checklist per tender requirements]
   {tender.required_documents or "As per tender document requirements"}

7. CERTIFICATIONS
   {user.certifications or "To be attached"}
""".strip()
        return response

    def prepare_submission_package(self, tender: Tender, user: User) -> dict:
        """Prepare complete submission package with all auto-generated documents."""
        cover_letter = self.generate_cover_letter(tender, user)
        technical_response = self.generate_technical_response(tender, user)

        # Save generated documents
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        base_name = tender.tender_id.replace("/", "_").replace(" ", "_")

        cover_path = os.path.join(UPLOAD_DIR, f"{base_name}_cover_{timestamp}.txt")
        tech_path = os.path.join(UPLOAD_DIR, f"{base_name}_technical_{timestamp}.txt")

        with open(cover_path, "w") as f:
            f.write(cover_letter)
        with open(tech_path, "w") as f:
            f.write(technical_response)

        # Create document records
        cover_doc = Document(
            tender_id=tender.id,
            doc_type=DocumentType.COVER_LETTER,
            filename=os.path.basename(cover_path),
            file_path=cover_path,
        )
        tech_doc = Document(
            tender_id=tender.id,
            doc_type=DocumentType.TECHNICAL_BID,
            filename=os.path.basename(tech_path),
            file_path=tech_path,
        )
        self.db.add_all([cover_doc, tech_doc])
        self.db.commit()

        return {
            "cover_letter": {"path": cover_path, "content": cover_letter},
            "technical_response": {"path": tech_path, "content": technical_response},
            "documents": [cover_doc, tech_doc],
        }
