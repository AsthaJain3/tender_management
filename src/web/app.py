"""Flask web application for GEM Tender Search"""

from flask import Flask, render_template, request, jsonify, send_file
import asyncio
from typing import List, Dict, Any, IO
import json
import io
from io import BytesIO
import requests
import tempfile
import os

from src.gem.agent import GEMSearchAgent
from src.models.bid import Bid
from src.models.tender_details import TenderDetails
from src.prima_facie import PrimaFacieScrutiny
from src.summary import TenderSummaryGenerator
from src.brief import TenderBriefGenerator
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

app = Flask(__name__)
# Add a global cache for tender details (Memory-based for now)
# Ideally, this would be a proper database or Redis store
TENDER_DETAILS_STORAGE = {}

# Ensure uploads directory exists

# Ensure uploads directory exists
UPLOAD_FOLDER = os.path.join(os.getcwd(), 'uploads')
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB


def bid_to_dict(bid) -> Dict[str, Any]:
    """Convert Bid model or dict to dictionary for JSON serialization.
    
    Handles both properly validated Pydantic Bid objects and raw dicts
    from structured output where enum fields may be plain strings.
    """
    # Handle dict input (from agent structured output)
    if isinstance(bid, dict):
        return {
            "bid_number": bid.get("bid_number"),
            "ra_number": bid.get("ra_number"),
            "items": bid.get("items"),
            "quantity": bid.get("quantity"),
            "department": bid.get("department"),
            "organization": bid.get("organization"),
            "start_date": bid.get("start_date"),
            "end_date": bid.get("end_date"),
            "bid_type": bid.get("bid_type"),
            "status": bid.get("status", "unknown"),
            "bid_document_url": bid.get("bid_document_url"),
            "ra_document_url": bid.get("ra_document_url"),
            "corrigendum_url": bid.get("corrigendum_url"),
        }
    
    # Handle Pydantic Bid object - extract values safely
    # status and bid_type may be enums or strings depending on how data was parsed
    status = bid.status
    if hasattr(status, 'value'):
        status = status.value
    
    bid_type = bid.bid_type
    if bid_type is not None and hasattr(bid_type, 'value'):
        bid_type = bid_type.value
    
    return {
        "bid_number": bid.bid_number,
        "ra_number": bid.ra_number,
        "items": bid.items,
        "quantity": bid.quantity,
        "department": bid.department,
        "organization": bid.organization,
        "start_date": bid.start_date if bid.start_date else None,
        "end_date": bid.end_date if bid.end_date else None,
        "bid_type": bid_type,
        "status": status if status else "unknown",
        "bid_document_url": bid.bid_document_url if bid.bid_document_url else None,
        "ra_document_url": bid.ra_document_url if bid.ra_document_url else None,
        "corrigendum_url": bid.corrigendum_url if bid.corrigendum_url else None,
    }


@app.route('/')
def index():
    """Render main search page"""
    return render_template('index.html')


@app.route('/sample-doc')
def sample_doc():
    """Serve the sample tender brief document"""
    try:
        # File is in the root directory, same level as run_web.py
        # We assume the app is running from the root directory
        file_path = os.path.abspath("Sample_Tender_Brief_Tender.docx")
        if not os.path.exists(file_path):
             return jsonify({'error': 'Sample file not found'}), 404
        return send_file(file_path, as_attachment=False)
    except Exception as e:
        logger.error(f"Error serving sample doc: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/search', methods=['POST'])
def search():
    """API endpoint for searching tenders"""
    try:
        data = request.get_json()
        query = data.get('query', '').strip()
        search_type = data.get('type', 'natural')  # 'natural' or 'keyword'
        
        if not query:
            return jsonify({
                'success': False,
                'error': 'Query is required'
            }), 400
        
        logger.info(f"Search request: type={search_type}, query={query}")
        
        # Run async search
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            async def perform_search():
                async with GEMSearchAgent() as agent:
                    # Phase 1: Navigation is now merged into search tasks, no separate call needed
                    if search_type == 'natural':
                        bids = await agent.search_natural_language(query)
                    else:
                        bids = await agent.search_by_keyword(query)
                    
                    return bids
            
            bids = loop.run_until_complete(perform_search())
            
            logger.info(f"Search completed. Found {len(bids)} bids")
            
            # Convert bids to dictionaries
            results = [bid_to_dict(bid) for bid in bids]
            
            return jsonify({
                'success': True,
                'count': len(results),
                'results': results,
                'message': f'Found {len(results)} tender{"s" if len(results) != 1 else ""}' if results else 'No tenders found matching your criteria. Try adjusting your search query.'
            })
            
        finally:
            loop.close()
            
    except Exception as e:
        logger.error(f"Search error: {e}", exc_info=True)
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/tender-details', methods=['POST'])
def extract_tender_details():
    """API endpoint for extracting tender details from PDF using improved pipeline.
    
    Supports two modes:
    1. Browser-based download (recommended): Pass bid_id, uses browser to navigate GeM and download PDF
    2. Direct URL download (fallback): Pass pdf_url, downloads directly from URL
    
    The extraction automatically chooses the best strategy:
    - Small docs (< 50 pages): Direct full-doc extraction (fast, accurate)
    - Large docs (50+ pages): RAG pipeline (chunking + retrieval)
    """
    try:
        data = request.get_json()
        bid_id = data.get('bid_id')  # GeM bid ID (e.g., "GEM/2025/B/1234567")
        pdf_url = data.get('pdf_url')  # Fallback: direct PDF URL
        tender_id = data.get('tender_id', '')
        use_rag = data.get('use_rag', True)  # For large docs, enables RAG if needed
        
        if not bid_id and not pdf_url:
            return jsonify({
                'success': False,
                'error': 'Either bid_id or pdf_url is required'
            }), 400
        
        scrutiny = PrimaFacieScrutiny()
        
        # Smart extraction strategy:
        # 1. Try direct URL download first (fast, works for most PDFs)
        # 2. If URL returns HTML error, fall back to browser-based download (slower but handles auth)
        
        if pdf_url and not bid_id:
            # Only URL provided, try direct download
            logger.info(f"Extracting tender details from URL: {pdf_url} for tender: {tender_id}")
            details = scrutiny.extract_from_url(
                pdf_url=pdf_url,
                tender_id=tender_id,
                use_rag=use_rag
            )
        
        elif bid_id:
            # bid_id provided, use browser-based download directly
            logger.info(f"Extracting tender details using browser download for bid: {bid_id}")
            details = scrutiny.extract_from_bid_id(
                bid_id=bid_id,
                use_rag=use_rag
            )
        
        else:
            # This shouldn't happen due to earlier validation, but handle it
            return jsonify({
                'success': False,
                'error': 'Either bid_id or pdf_url is required'
            }), 400
        
        # Convert to dict
        details_dict = details.model_dump()
        
        logger.info(f"Extraction completed. Method: {details.extraction_method}, Found {len(details.sections_found)} sections: {details.sections_found}")
        
        # Log which fields were extracted
        extracted_fields = [k for k, v in details_dict.items() if v and k not in ['extraction_method', 'confidence_score', 'sections_found']]
        logger.info(f"Extracted fields: {extracted_fields}")
        
        # SSOT: Persist to storage immediately after extraction
        storage_key = bid_id or tender_id
        if storage_key:
            TENDER_DETAILS_STORAGE[storage_key] = details
            logger.info(f"SSOT: Stored tender details for {storage_key}")

        return jsonify({
            'success': True,
            'details': details_dict
        })
        
    except Exception as e:
        logger.error(f"Extraction error: {e}", exc_info=True)
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/upload-bid', methods=['POST'])
def upload_bid():
    """API endpoint for uploading a local tender PDF"""
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'error': 'No file part'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'error': 'No selected file'}), 400
        
        if file and file.filename.lower().endswith('.pdf'):
            import uuid
            # Use a fresh UUID for every upload to avoid collisions
            unique_id = str(uuid.uuid4())
            bid_number = f"MANUAL_{unique_id}"
            
            filename = f"{unique_id}_{file.filename}"
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            
            # Create dummy bid object
            dummy_bid = {
                "bid_number": bid_number,
                "items": file.filename,
                "department": "Unknown",
                "organization": "Manual Upload",
                "status": "unknown",
                "start_date": None,
                "end_date": None,
                "bid_type": "product"
            }
            
            return jsonify({
                'success': True,
                'file_path': file_path,
                'bid': dummy_bid,
                'message': 'File uploaded successfully'
            })
        else:
            return jsonify({'success': False, 'error': 'Only PDF files are allowed'}), 400
            
    except Exception as e:
        logger.error(f"Upload error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/extract-local', methods=['POST'])
def extract_local():
    """
    API endpoint for extracting details from a locally uploaded PDF.
    Now persists the extraction result into TENDER_DETAILS_STORAGE.
    """
    try:
        data = request.get_json()
        file_path = data.get('file_path')
        # Expect 'bid_number' to be passed for storage key
        bid_number = data.get('bid_number') 
        use_rag = data.get('use_rag', True)
        
        if not file_path or not os.path.exists(file_path):
            return jsonify({'success': False, 'error': 'Invalid file path'}), 400
            
        if not bid_number:
            return jsonify({'success': False, 'error': 'Bid number is required'}), 400
            
        scrutiny = PrimaFacieScrutiny()
        logger.info(f"Extracting details from local file: {file_path} for ID {bid_number}")
        
        # Reuse existing extraction logic
        details = scrutiny.extract_details_from_pdf(
            pdf_path=file_path,
            tender_id=bid_number,
            use_rag=use_rag
        )
        
        # Store in global storage
        TENDER_DETAILS_STORAGE[bid_number] = details
        logger.info(f"Stored extraction details for {bid_number}")
        
        return jsonify({
            'success': True,
            'details': details.model_dump()
        })
        
    except Exception as e:
        logger.error(f"Local extraction error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/tender-summary', methods=['POST'])
def generate_tender_summary():
    """API endpoint for generating tender summary."""
    try:
        data = request.get_json()
        bid_data = data.get('bid')
        details_data = data.get('details')
        
        if not bid_data:
            return jsonify({'success': False, 'error': 'Bid data is required'}), 400
            
        # Create dummy bid if needed for manual upload flow consistency
        if 'bid_number' not in bid_data:
             bid_data['bid_number'] = "UNKNOWN"
        
        bid = Bid(**bid_data)
        
        # SINGLE SOURCE OF TRUTH (SSOT) ENFORCEMENT
        # We MUST load from storage to ensure we have the full, valid TenderDetails object
        # (including derived facts, table objects, etc.) that might be lost in frontend JSON serialization.
        tender_id = bid.bid_number
        if tender_id in TENDER_DETAILS_STORAGE:
            logger.info(f"Summary Gen: Using stored SSOT details for {tender_id}")
            details = TENDER_DETAILS_STORAGE[tender_id]
        else:
             # Strict enforcement: Do not attempt to reconstruct from partial frontend data
             logger.error(f"Summary Gen: SSOT miss for {tender_id}. Details not found in storage.")
             return jsonify({'success': False, 'error': f'Tender details not found. Please click "Extract Details" again for {tender_id}.'}), 400

        generator = TenderSummaryGenerator()
        summary = generator.generate_summary(bid, details)
        
        return jsonify({
            'success': True,
            'summary': summary
        })
        
    except Exception as e:
        logger.error(f"Summary generation error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/tender-brief', methods=['POST'])
def generate_tender_brief():
    """API endpoint for generating tender brief (structured JSON)."""
    try:
        data = request.get_json()
        bid_data = data.get('bid')
        details_data = data.get('details')
        
        if not bid_data:
            return jsonify({'success': False, 'error': 'Bid data is required'}), 400
            
        bid = Bid(**bid_data)
        
        # SINGLE SOURCE OF TRUTH (SSOT) ENFORCEMENT
        # We MUST load from storage to ensure we have the full, valid TenderDetails object
        tender_id = bid.bid_number
        if tender_id in TENDER_DETAILS_STORAGE:
            logger.info(f"Brief Gen: Using stored SSOT details for {tender_id}")
            details = TENDER_DETAILS_STORAGE[tender_id]
        else:
             # Strict enforcement
             logger.error(f"Brief Gen: SSOT miss for {tender_id}. Details not found in storage.")
             return jsonify({'success': False, 'error': f'Tender details not found. Please click "Extract Details" again for {tender_id}.'}), 400

        generator = TenderBriefGenerator()
        brief = generator.generate_brief(bid, details)
        
        return jsonify({
            'success': True,
            'brief': brief.model_dump()
        })
        
    except Exception as e:
        logger.error(f"Brief generation error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500
                    



@app.route('/api/tender-brief-pdf', methods=['POST'])
def generate_tender_brief_pdf():
    """Generate a formatted PDF document for an already-generated tender brief."""
    try:
        data = request.get_json()
        brief = data.get('brief')
        bid_data = data.get('bid') or {}
        # Enforce SSOT consistency
        bid_number = bid_data.get('bid_number')
        details = data.get('details') or {} 
        
        if bid_number and bid_number in TENDER_DETAILS_STORAGE:
            logger.info(f"PDF Gen: Using stored Single Source of Truth for {bid_number}")
            stored_details = TENDER_DETAILS_STORAGE[bid_number]
            if hasattr(stored_details, 'model_dump'):
                details = stored_details.model_dump()
            elif hasattr(stored_details, 'dict'):
                details = stored_details.dict()
            else:
                details = stored_details
        else:
             logger.warning(f"PDF Gen: Storage miss for {bid_number}, using frontend details.")
             
        if hasattr(details, 'model_dump'): details = details.model_dump()
        elif hasattr(details, 'dict'): details = details.dict()
        
        if not brief:
            return jsonify({'success': False, 'error': 'Brief data required'}), 400
            
        # ReportLab imports (lazy or top-level, assume top-level or handled in helper)
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.units import inch
            from reportlab.lib import colors
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.enums import TA_LEFT, TA_CENTER
        except ImportError:
             return jsonify({'success': False, 'error': 'ReportLab not installed'}), 500

        if hasattr(details, 'model_dump'):
            details_dict = details.model_dump()
        elif hasattr(details, 'dict'):
            details_dict = details.dict()
        else:
            details_dict = details if isinstance(details, dict) else {}

        # --- DEBUG: Print Extracted Details ---
        try:
            import json
            logger.info("="*50)
            logger.info("DEBUG: EXTRACTED TENDER DETAILS (JSON)")
            logger.info("="*50)
            logger.info(json.dumps(details_dict, indent=2, default=str))
            logger.info("="*50)
        except Exception as e:
            logger.error(f"Failed to log debug details: {e}")
        # --------------------------------------

        # Generate PDF bytes
        pdf_bytes = create_tender_brief_pdf_bytes(Bid(**bid_data), brief, details_dict)
        
        filename = f"Tender_Brief_{bid_number or 'Unknown'}.pdf"
        return send_file(
            pdf_bytes,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=filename
        )

    except Exception as e:
        logger.error(f"PDF Gen Error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

def create_tender_brief_pdf_bytes(bid: Bid, brief: dict, details_data: dict) -> IO[bytes]:
    """Generate PDF for tender brief using ReportLab (Exact User Screenshot Match)"""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import inch
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=30,
        leftMargin=30,
        topMargin=30,
        bottomMargin=30
    )
    
    styles = getSampleStyleSheet()
    
    # --- Custom Styles ---
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        spaceAfter=12,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold'
    )
    
    key_style = ParagraphStyle(
        'TableKey',
        parent=styles['Normal'],
        fontSize=10,
        fontName='Helvetica-Bold',
        leading=12,
        alignment=TA_LEFT
    )
    
    value_style = ParagraphStyle(
        'TableValue',
        parent=styles['Normal'],
        fontSize=10,
        leading=13,
        alignment=TA_LEFT
    )

    elements = []
    
    # --- Data Preparation ---
    if hasattr(bid, 'model_dump'): bid_dict = bid.model_dump()
    elif hasattr(bid, 'dict'): bid_dict = bid.dict()
    else: bid_dict = bid if isinstance(bid, dict) else {}

    structured = brief.get('tender_details_structured') or {}
    project_details = structured.get('project_details') or {}
    reference_numbers = structured.get('reference_numbers') or {}
    bid_timeline = structured.get('bid_timeline') or {}
    
    snapshot = brief.get('executive_bid_snapshot') or {}
    
    # --- Helper functions for content formatting ---
    def fmt_val(v):
        return str(v) if v else "Not specified"

    def fmt_dict_to_html(d):
        if isinstance(d, str): return d
        if not d: return "Not specified"
        items = []
        for k, v in d.items():
            key_name = k.replace('_', ' ').title()
            items.append(f"<b>{key_name}:</b> {v}")
        return "<br/>".join(items)

    def fmt_list_to_html(l):
        if isinstance(l, str): return l
        if not l: return "None"
        return "<br/>".join([f"• {item}" for item in l])

    # --- TITLE ---
    elements.append(Paragraph("Tender Brief", title_style))
    elements.append(Spacer(1, 0.2*inch))

    # --- MAIN TABLE DATA ---
    data = []

    # Helper to add row
    def add_row(key, val):
        data.append([Paragraph(key, key_style), Paragraph(str(val), value_style)])

    # 1. Header Fields (from screenshot)
    add_row("Tender Title / Items", structured.get('tender_title') or bid_dict.get('items') or "N/A")
    add_row("Organisation / Dept", project_details.get('department') or bid_dict.get('organization') or "N/A")
    add_row("Tender ID", reference_numbers.get('tender_id') or bid_dict.get('bid_number') or "N/A")
    add_row("Reference No", reference_numbers.get('rfp_reference') or bid_dict.get('ra_number') or "N/A")
    
    # 2. Dates & Values
    start_date = bid_timeline.get('rfp_publish_date') or bid_dict.get('start_date')
    end_date = bid_timeline.get('bid_submission_end') or bid_dict.get('end_date')
    opening = bid_timeline.get('technical_proposal_opening')
    
    add_row("Bid Start Date", fmt_val(start_date))
    add_row("Bid End Date", fmt_val(end_date))
    add_row("Bid Opening Date", fmt_val(opening))
    add_row("Bid Validity", fmt_val(snapshot.get('bid_validity')))
    add_row("Contract Period", fmt_val(snapshot.get('contract_duration')))
    # --- Data Preparation for Analysis ---
    commercial = brief.get('commercial_analysis') or {}
    compliance = brief.get('compliance_analysis') or {}

    # --- EMD Extraction (Robust) ---
    emd_val_raw = (
        snapshot.get("emd_summary")
        or commercial.get("emd_requirements")
        or compliance.get("emd_analysis")
        or "Not specified"
    )
    
    # Cleanup: truncate if too long (first sentence or 120 chars)
    if isinstance(emd_val_raw, str) and len(emd_val_raw) > 120:
        emd_val_raw = emd_val_raw.split(".")[0]
        if len(emd_val_raw) > 120: # Fallback if first sentence is huge
             emd_val_raw = emd_val_raw[:117] + "..."

    add_row("Tender Value", fmt_val(snapshot.get('tender_value')))
    add_row("EMD Amount", fmt_val(emd_val_raw))

    # 3. Analysis Sections (Narrative)
    # Executive Summary directly from brief
    add_row("Executive Summary", brief.get('executive_summary') or "N/A")
    
    # Scope of Work
    add_row("Scope of Work", brief.get('scope_analysis') or "N/A")
    
    # Eligibility Criteria (Convert dict to readable text if needed)
    eligibility = brief.get('eligibility_assessment')
    add_row("Eligibility Criteria", fmt_dict_to_html(eligibility))
    
    # Technical Feasibility
    tech = brief.get('technical_feasibility')
    add_row("Technical Feasibility", fmt_dict_to_html(tech))
    
    # Compliance Analysis
    comp = brief.get('compliance_analysis')
    add_row("Compliance Analysis", fmt_dict_to_html(comp))
    
    # Commercial Analysis
    comm = brief.get('commercial_analysis')
    add_row("Commercial Analysis", fmt_dict_to_html(comm))
    
    # Risk Assessment
    risk = brief.get('risk_assessment')
    add_row("Risk Assessment", fmt_dict_to_html(risk))
    
    # Recommendation
    rec = brief.get('recommendation', 'CONDITIONAL').upper()
    reason = ""
    # Try to find a justification if it exists in the brief, though structure might vary
    # For now just the color code
    rec_color = "green" if rec == 'GO' else "red" if rec == 'NO-GO' else "orange"
    rec_html = f"<font color='{rec_color}'><b>{rec}</b></font>"
    
    add_row("Recommendation", rec_html)
    
    # Action Items
    actions = brief.get('action_items', [])
    add_row("Action Items", fmt_list_to_html(actions))

    # --- TABLE CONSTRUCTION ---
    col1_w = 140
    col2_w = 380
    t = Table(data, colWidths=[col1_w, col2_w])
    
    t.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('PADDING', (0, 0), (-1, -1), 6),
        ('BACKGROUND', (0, 0), (0, -1), colors.whitesmoke), # Light gray for keys
    ]))
    
    elements.append(t)
    
    doc.build(elements)
    buffer.seek(0)
    return buffer


@app.route('/api/download-bid-document', methods=['POST'])
def download_bid_document():
    """Download bid document PDF from GeM and serve it for download.
    
    Strategy:
    1. Try direct URL download first (fast, works for most PDFs)
    2. If URL returns HTML/404 error, fall back to browser-based download (slower but handles auth)
    
    This endpoint proxies the PDF download from GeM to avoid CORS/authentication issues
    and ensures the file is downloaded instead of opened in browser.
    """
    temp_pdf_path = None
    try:
        data = request.get_json()
        pdf_url = data.get('pdf_url')
        bid_number = data.get('bid_number', 'bid')
        
        if not pdf_url:
            return jsonify({
                'success': False,
                'error': 'PDF URL is required'
            }), 400
        
        # Use the same download logic as PrimaFacieScrutiny
        scrutiny = PrimaFacieScrutiny()
        
        # Try direct URL download first (fast path)
        try:
            logger.info(f"Attempting direct URL download for bid: {bid_number}")
            temp_pdf_path = scrutiny.download_pdf(pdf_url)
        except ValueError as direct_error:
            # Check if error is due to HTML/404 response (common for protected PDFs)
            error_msg = str(direct_error)
            if 'HTML instead of PDF' in error_msg or 'error_404' in error_msg or '404' in error_msg or 'Downloaded file is empty' in error_msg or 'URL may be invalid' in error_msg:
                logger.warning(f"Direct URL download failed with HTML/404/Empty error for {bid_number}, trying browser-based download...")
                
                # Extract bid_id from bid_number (e.g., "GEM/2025/B/1234567")
                bid_id = bid_number
                
                # Fall back to browser-based download
                try:
                    import asyncio
                    from src.gem.agent import GEMSearchAgent
                    
                    async def download_with_browser():
                        """Async wrapper for browser-based download"""
                        agent = None
                        try:
                            agent = GEMSearchAgent()
                            pdf_path = await agent.download_pdf_by_bid_id(bid_id)
                            return pdf_path
                        finally:
                            if agent:
                                try:
                                    await agent.close()
                                except Exception as close_err:
                                    logger.warning(f"Error closing browser agent: {close_err}")
                    
                    # Run async browser download
                    temp_pdf_path = asyncio.run(download_with_browser())
                    logger.info(f"Browser-based download succeeded for {bid_number}")
                    
                except Exception as browser_error:
                    logger.error(f"Browser-based download also failed for {bid_number}: {browser_error}", exc_info=True)
                    # Re-raise the original error with context
                    raise ValueError(
                        f"Could not download PDF from GeM. "
                        f"Direct URL returned error page (may require login), and browser-based download also failed. "
                        f"Error: {str(browser_error)}"
                    ) from browser_error
            else:
                # Different error, re-raise
                raise
        
        # Generate filename from bid number
        safe_bid_number = bid_number.replace('/', '_').replace(' ', '_')
        filename = f"Bid_Document_{safe_bid_number}.pdf"
        
        # Serve file for download
        return send_file(
            temp_pdf_path,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=filename
        )
        
    except Exception as e:
        logger.error(f"Failed to download bid document: {e}", exc_info=True)
        return jsonify({
            'success': False,
            'error': f'Failed to download document: {str(e)}'
        }), 500
    finally:
        # Clean up temp file after sending (if it exists)
        if temp_pdf_path and os.path.exists(temp_pdf_path):
            try:
                # Note: We can't delete immediately because send_file may still be reading it
                # Flask will handle cleanup, but we log it
                pass
                # logger.debug(f"Temp PDF file created: {temp_pdf_path} (will be cleaned up by Flask)")
            except Exception as cleanup_err:
                pass


@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({'status': 'healthy'})


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
        


