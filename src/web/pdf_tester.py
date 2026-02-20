"""Standalone Flask app to test the PDF → RAG → Answer pipeline.

This is intentionally separate from the main GeM search UI.
Run it with:

  python run_pdf_tester.py

Then open:

  http://localhost:5002
"""

import os
import tempfile
from pathlib import Path

from flask import Flask, render_template, request

from src.prima_facie import PrimaFacieScrutiny
from src.utils.logger import setup_logger


logger = setup_logger(__name__)

pdf_tester_app = Flask(__name__)


@pdf_tester_app.route("/", methods=["GET"])
def pdf_tester_index():
    """Render PDF tester UI."""
    return render_template(
        "pdf_tester.html",
        result=None,
        error=None,
    )


@pdf_tester_app.route("/analyze", methods=["POST"])
def pdf_tester_analyze():
    """Handle PDF upload and run full pipeline (Phase A + B + LLM)."""
    try:
        uploaded_file = request.files.get("pdf")
        tender_id = request.form.get("tender_id", "").strip() or "TEST_TENDER"

        if not uploaded_file or uploaded_file.filename == "":
            return render_template(
                "pdf_tester.html",
                result=None,
                error="Please choose a PDF file to upload.",
            )

        if not uploaded_file.filename.lower().endswith(".pdf"):
            return render_template(
                "pdf_tester.html",
                result=None,
                error="Only PDF files are supported.",
            )

        # Save to a temporary file
        tmp_dir = Path(tempfile.gettempdir()) / "tender_pdf_tester"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = tmp_dir / uploaded_file.filename
        uploaded_file.save(tmp_path)

        logger.info(f"PDF tester: saved upload to {tmp_path}")

        scrutiny = PrimaFacieScrutiny()

        # Run extraction from local file (this internally runs ingestion + retrieval)
        details = scrutiny.extract_details_from_pdf(
            pdf_path=str(tmp_path),
            tender_id=tender_id,
            use_rag=True,
        )

        # Prepare a simple dict for template rendering
        result = {
            "tender_id": tender_id,
            "extraction_method": details.extraction_method,
            "sections_found": details.sections_found,
            "scope_of_work": details.scope_of_work,
            "technical_specification": details.technical_specification,
            "equipment_technical_specification": details.equipment_technical_specification,
            "eligibility_criteria": details.eligibility_criteria,
            "supply_condition": details.supply_condition,
            "tender_price": details.tender_price,
            "payment_terms": details.payment_terms,
            "commercial_terms": details.commercial_terms,
            "delivery_schedule": details.delivery_schedule,
            "warranty_period": details.warranty_period,
            "installation_requirements": details.installation_requirements,
            "other_details": details.other_details,
        }

        return render_template(
            "pdf_tester.html",
            result=result,
            error=None,
        )

    except Exception as e:
        logger.error(f"PDF tester error: {e}", exc_info=True)
        return render_template(
            "pdf_tester.html",
            result=None,
            error=str(e),
        )



