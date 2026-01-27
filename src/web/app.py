"""Flask web application for GEM Tender Search"""

from flask import Flask, render_template, request, jsonify, send_file
import asyncio
from typing import List, Dict, Any
import json
import io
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
            
            # If direct URL failed with download error AND we have tender_id (which is the bid_id),
            # try browser-based download as fallback
            if details.extraction_method == "download_error" and tender_id:
                logger.warning(f"Direct URL download failed for {tender_id}, trying browser-based download as fallback...")
                try:
                    details = scrutiny.extract_from_bid_id(
                        bid_id=tender_id,
                        use_rag=use_rag
                    )
                    logger.info(f"Browser-based fallback succeeded for {tender_id}")
                except Exception as browser_error:
                    logger.error(f"Browser-based fallback also failed: {browser_error}", exc_info=True)
                    # Keep the original download_error details
        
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


@app.route('/api/tender-summary', methods=['POST'])
def generate_tender_summary():
    """API endpoint for generating tender summary.
    
    Requires both bid information and extracted details.
    """
    try:
        data = request.get_json()
        bid_data = data.get('bid')
        details_data = data.get('details')
        
        if not bid_data:
            return jsonify({
                'success': False,
                'error': 'Bid information is required'
            }), 400
        
        if not details_data:
            return jsonify({
                'success': False,
                'error': 'Tender details are required. Please extract details first.'
            }), 400
        
        logger.info(f"Generating summary for tender: {bid_data.get('bid_number', 'N/A')}")
        
        # Convert dicts to models
        try:
            bid = Bid(**bid_data)
            details = TenderDetails(**details_data)
        except Exception as e:
            logger.error(f"Failed to parse bid/details: {e}", exc_info=True)
            return jsonify({
                'success': False,
                'error': f'Invalid data format: {str(e)}'
            }), 400
        
        # Generate summary
        generator = TenderSummaryGenerator()
        summary = generator.generate_summary(bid, details)
        
        logger.info("Summary generated successfully")
        
        return jsonify({
            'success': True,
            'summary': summary
        })
        
    except Exception as e:
        logger.error(f"Summary generation error: {e}", exc_info=True)
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/tender-brief', methods=['POST'])
def generate_tender_brief():
    """API endpoint for generating tender brief for Prima Facie Scrutiny.
    
    Requires both bid information and extracted details.
    """
    try:
        data = request.get_json()
        bid_data = data.get('bid')
        details_data = data.get('details')
        
        if not bid_data:
            return jsonify({
                'success': False,
                'error': 'Bid information is required'
            }), 400
        
        if not details_data:
            return jsonify({
                'success': False,
                'error': 'Tender details are required. Please extract details first.'
            }), 400
        
        logger.info(f"Generating tender brief for: {bid_data.get('bid_number', 'N/A')}")
        
        # Convert dicts to models
        try:
            bid = Bid(**bid_data)
            
            # --- START STEP 1 & 2: Post-processing derived facts ---
            # We must do this on the raw dict before creating the Pydantic model
            if "bid_details_table" in details_data and isinstance(details_data["bid_details_table"], list):
                table_rows = details_data["bid_details_table"]
                
                # Helper to find value by label (case-insensitive)
                def find_val(keywords):
                    for row in table_rows:
                        lbl = str(row.get("label", "")).lower()
                        if any(k in lbl for k in keywords):
                            return row.get("value")
                    return None

                derived = {}
                
                # Bid Validity
                validity = find_val(["validity", "bid offer validity"])
                if validity:
                    derived["bid_validity"] = validity
                    
                # Technical Opening
                tech_open = find_val(["bid opening", "technical bid opening"])
                if tech_open:
                    derived["technical_proposal_opening"] = tech_open
                    
                # Financial Opening
                fin_open = find_val(["financial bid opening", "financial proposal"])
                if fin_open:
                    derived["financial_proposal_opening"] = fin_open
                    
                # Department
                dept = find_val(["department", "ministry"])
                if dept:
                    derived["department"] = dept
                    
                # Organization
                org = find_val(["organization", "organisation"])
                if org:
                    derived["organization"] = org

                # Inject into details_data
                if derived:
                    logger.info(f"Injecting derived facts into details: {derived.keys()}")
                    details_data["derived_facts"] = derived
            # --- END STEP 1 & 2 ---

            details = TenderDetails(**details_data)
        except Exception as e:
            logger.error(f"Failed to parse bid/details: {e}", exc_info=True)
            return jsonify({
                'success': False,
                'error': f'Invalid data format: {str(e)}'
            }), 400
        
        # Generate brief
        generator = TenderBriefGenerator()
        brief = generator.generate_brief(bid, details)
        
        logger.info(f"Brief generated successfully. Recommendation: {brief.recommendation.value}")
        
        # Convert to dict for JSON response
        brief_dict = brief.model_dump()
        
        return jsonify({
            'success': True,
            'brief': brief_dict
        })
        
    except Exception as e:
        logger.error(f"Brief generation error: {e}", exc_info=True)
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/tender-brief-pdf', methods=['POST'])
def generate_tender_brief_pdf():
    """Generate a formatted PDF document for an already-generated tender brief.
    
    IMPORTANT: This endpoint does NOT call the LLM again.
    It only formats the existing brief JSON into a structured PDF using reportlab.
    
    Layout is inspired by the Sample_Tender_Brief_Tender.docx:
    - Title and basic tender identifiers
    - Numbered sections for Scope, Eligibility, Technical, Commercial, Risk, Actions
    - Uses tables for structured data
    - Includes ALL information from both brief and raw tender details
    """
    try:
        data = request.get_json()
        brief = data.get('brief')
        bid = data.get('bid') or {}
        details = data.get('details') or {}  # Raw tender details for comprehensive inclusion
        details_data = details  # Alias for consistency with other code sections (used later in function)
        
        if not brief:
            return jsonify({
                'success': False,
                'error': 'Brief data is required to generate PDF'
            }), 400
        
        # Lazy import to avoid hard dependency if reportlab is missing
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.units import inch
            from reportlab.lib import colors
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
        except Exception as e:
            logger.error(f"ReportLab not available: {e}", exc_info=True)
            return jsonify({
                'success': False,
                'error': 'PDF generation library (reportlab) is not available in this environment'
            }), 500
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4,
                               rightMargin=0.75*inch, leftMargin=0.75*inch,
                               topMargin=0.75*inch, bottomMargin=0.75*inch)
        
        # Container for the 'Flowable' objects
        elements = []
        
        # Define styles
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=18,
            textColor=colors.HexColor('#1a1a1a'),
            spaceAfter=12,
            alignment=TA_CENTER
        )
        heading_style = ParagraphStyle(
            'CustomHeading',
            parent=styles['Heading2'],
            fontSize=14,
            textColor=colors.HexColor('#2c3e50'),
            spaceAfter=8,
            spaceBefore=12,
            fontName='Helvetica-Bold'
        )
        subheading_style = ParagraphStyle(
            'CustomSubHeading',
            parent=styles['Heading3'],
            fontSize=12,
            textColor=colors.HexColor('#34495e'),
            spaceAfter=6,
            spaceBefore=10,
            fontName='Helvetica-Bold'
        )
        normal_style = ParagraphStyle(
            'CustomNormal',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#2c3e50'),
            spaceAfter=6,
            alignment=TA_JUSTIFY,
            leading=14
        )
        table_header_style = ParagraphStyle(
            'TableHeader',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.white,
            fontName='Helvetica-Bold',
            alignment=TA_LEFT
        )
        table_cell_style = ParagraphStyle(
            'TableCell',
            parent=styles['Normal'],
            fontSize=9,
            textColor=colors.HexColor('#2c3e50'),
            alignment=TA_LEFT,
            leading=12
        )
        
        def safe_paragraph(text, style=normal_style, preserve_html=False):
            """Create a paragraph, handling None and empty strings
            
            Args:
                text: Text content
                style: ParagraphStyle to use
                preserve_html: If True, don't escape HTML tags (for formatted content)
            """
            if not text or text == 'null' or text == 'None':
                return Paragraph("Not found in document", style)
            text = str(text)
            if preserve_html:
                # For HTML-formatted content, just convert newlines and ensure proper HTML
                text = text.replace('\n', '<br/>')
                # Ensure & is properly escaped in HTML context (but not < and >)
                text = text.replace('&', '&amp;').replace('&amp;amp;', '&amp;')
            else:
                # Escape HTML and convert newlines
                text = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                text = text.replace('\n', '<br/>')
            return Paragraph(text, style)
        
        def create_table(data, col_widths=None):
            """Create a formatted table"""
            if not data:
                return None
            table_data = []
            for row in data:
                # Check if cell contains HTML formatting (like <font> or <b> tags)
                formatted_row = []
                for cell in row:
                    cell_str = str(cell)
                    # If cell contains HTML tags, preserve them; otherwise escape
                    has_html = '<font' in cell_str or '<b>' in cell_str or '<i>' in cell_str or '<u>' in cell_str
                    formatted_row.append(safe_paragraph(cell, table_cell_style, preserve_html=has_html))
                table_data.append(formatted_row)
            
            if col_widths is None:
                col_widths = [doc.width / len(data[0])] * len(data[0])
            
            table = Table(table_data, colWidths=col_widths, repeatRows=1)
            # Use light / white header background and dark text for a cleaner look
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.white),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
                ('BACKGROUND', (0, 1), (-1, -1), colors.white),
                ('TEXTCOLOR', (0, 1), (-1, -1), colors.HexColor('#2c3e50')),
                ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#d1d5db')),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('LEFTPADDING', (0, 0), (-1, -1), 6),
                ('RIGHTPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
            ]))
            return table
        
        # Extract structured tender details (new format)
        structured_details = brief.get('tender_details_structured') or {}
        # Prefer a human-readable title (bid.items) over bid number
        if structured_details.get('tender_title'):
             tender_title = structured_details.get('tender_title')
        elif bid.get('items'):
             tender_title = f"Tender Brief : {bid.get('items')}"
        else:
             tender_title = f"Tender Brief : {bid.get('bid_number', 'Tender')}"
        project_details = structured_details.get('project_details') or {}
        reference_numbers = structured_details.get('reference_numbers') or {}
        bid_timeline = structured_details.get('bid_timeline') or {}
        
        # Get tender_id for filename
        tender_id = reference_numbers.get('tender_id') or bid.get('bid_number') or 'Unknown'
        
        # Title (centered, bold)
        title_style_centered = ParagraphStyle('TitleCentered', parent=title_style, alignment=TA_CENTER)
        elements.append(Paragraph(f"<b>{tender_title}</b>", title_style_centered))
        elements.append(Spacer(1, 0.2*inch))
        
        # Attempt to extract contract period from details if not provided
        def extract_period_from_details(details_obj):
            try:
                import re
                candidates = []
                for key in ['commercial_terms', 'supply_delivery_conditions', 'other_details']:
                    v = details_obj.get(key)
                    if v:
                        candidates.append(str(v))
                text = ' '.join(candidates)
                m = re.search(r'(\\d+\\s*(?:years|year|months|month))', text, re.I)
                if m:
                    return m.group(1)
            except Exception:
                pass
            return None

        # 1. Project Info (Text lines as requested)
        # Bold Label: Value
        project_label_style = ParagraphStyle('ProjectLabel', parent=styles['Normal'], fontSize=10, fontName='Helvetica-Bold', leading=14)
        
        project_value = project_details.get('project') or details.get('scope_of_work') or bid.get('items') or 'Not found in document'
        department_value = project_details.get('department') or bid.get('department') or bid.get('organization') or 'Not found in document'
        period_value = project_details.get('period') or extract_period_from_details(details) or 'Not found in document'
        rfp_ref_value = reference_numbers.get('rfp_reference') or bid.get('ra_number') or 'Not found in document'
        tender_id_value = reference_numbers.get('tender_id') or bid.get('bid_number') or 'Not found in document'

        # Helper for key-value lines
        def add_key_value(key, value):
            # Using HTML for bold key
            return Paragraph(f"<b>{key}:</b> {value}", normal_style)

        elements.append(add_key_value("Project", project_value[:300] if len(str(project_value)) > 300 else str(project_value)))
        elements.append(add_key_value("Department", department_value))
        elements.append(add_key_value("Period", period_value))
        elements.append(Spacer(1, 0.1*inch))
        
        elements.append(add_key_value("RFP Reference", rfp_ref_value))
        elements.append(add_key_value("Tender Id", tender_id_value))
        elements.append(Spacer(1, 0.15*inch))
        
        # 2. Bid Submission Details (Table)
        elements.append(Paragraph("<b>Bid Submission Details</b>", subheading_style))
        timeline_table_data = [["Event", "Date"]]
        
        # Helper function to format date to "DD MMM YYYY"
        def format_date(date_str):
            if not date_str or date_str == 'null' or date_str == 'None' or str(date_str).strip() == '':
                return None
            try:
                from datetime import datetime
                date_str = str(date_str).strip()
                # Try different formats
                for fmt in ['%d-%m-%Y', '%d/%m/%Y', '%Y-%m-%d', '%d-%b-%Y', '%d %b %Y', '%d-%m-%Y %H:%M:%S']:
                    try:
                        dt = datetime.strptime(date_str, fmt)
                        months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
                        return f"{dt.day:02d} {months[dt.month-1]} {dt.year}"
                    except:
                        continue
                return str(date_str)  # Return as-is if can't parse
            except:
                return str(date_str)
        
        # Get dates with fallbacks - use structured details first, then bid dates
        rfp_publish = bid_timeline.get('rfp_publish_date') or format_date(bid.get('start_date')) or 'Not found in document'
        doc_download_ends = bid_timeline.get('document_download_ends') or format_date(bid.get('end_date')) or 'Not found in document'
        pre_bid = bid_timeline.get('pre_bid_meeting') or 'Not found in document'
        submission_start = bid_timeline.get('bid_submission_start') or format_date(bid.get('start_date')) or 'Not found in document'
        submission_end = bid_timeline.get('bid_submission_end') or format_date(bid.get('end_date')) or 'Not found in document'
        tech_opening = bid_timeline.get('technical_proposal_opening') or 'Not found in document'
        financial_opening = bid_timeline.get('financial_proposal_opening') or 'Not found in document'
        validity = bid_timeline.get('bid_validity') or 'Not found in document'
        
        timeline_events = [
            ("RFP Publish Date", rfp_publish),
            ("Document Download Ends", doc_download_ends),
            ("Pre-bid Meeting", pre_bid),
            ("Bid Submission Start", submission_start),
            ("Bid Submission End", submission_end),
            ("Technical Proposal Opening", tech_opening),
            ("Financial Proposal Opening", financial_opening),
            ("Bid Validity", validity)
        ]
        
        # Always show all events (even if "Not found in document")
        for event_name, event_date in timeline_events:
            timeline_table_data.append([event_name, event_date])
        
        timeline_table = create_table(timeline_table_data, [2.5*inch, 4*inch])
        if timeline_table:
            elements.append(timeline_table)
        elements.append(Spacer(1, 0.15*inch))
        
        # 3. EMD & ePBG Details
        elements.append(Paragraph("<b>EMD & ePBG Details</b>", subheading_style))
        comm = brief.get('commercial_analysis') or {}
        emd_req = comm.get('emd_requirements') or 'Not found in document'
        guarantees = comm.get('guarantees') or 'Not found in document'
        
        # Bullet points
        bullet_style = ParagraphStyle('Bullet', parent=normal_style, bulletIndent=10, leftIndent=20)
        
        # Try to clean up and display as bullets
        def add_bullets_from_text(text):
            if not text or text == 'Not found in document':
                elements.append(Paragraph(f"• {text}", bullet_style))
                return
            
            # Simple splitting by newlines or bullets
            lines = [l.strip() for l in str(text).replace('•', '\n').split('\n') if l.strip()]
            for line in lines:
                elements.append(Paragraph(f"• {line}", bullet_style))

        add_bullets_from_text(emd_req)
        add_bullets_from_text(guarantees)
        elements.append(Spacer(1, 0.15*inch))

        # 4. Tender Value
        elements.append(Paragraph("<b>Tender Value</b>", subheading_style))
        est_val = comm.get('estimated_value') or 'Not found in document'
        add_bullets_from_text(est_val)
        elements.append(Spacer(1, 0.15*inch))
        
        # 5. Objective (formerly Executive Summary)
        elements.append(Paragraph("<b>Objective</b>", subheading_style))
        elements.append(safe_paragraph(brief.get('executive_summary', 'Not found in document')))
        elements.append(Spacer(1, 0.15*inch))
        
        # Recommendation
        rec = brief.get('recommendation', 'CONDITIONAL')
        rec_color = colors.HexColor('#10b981') if rec == 'GO' else (colors.HexColor('#ef4444') if rec == 'NO-GO' else colors.HexColor('#f59e0b'))
        rec_hex = rec_color.hexval().replace('0x', '#')
        elements.append(Paragraph(f"<b>Recommendation:</b> <font color=\"{rec_hex}\"><b>{rec}</b></font>", normal_style))
        elements.append(Spacer(1, 0.2*inch))
        
        # Section 2: Tender Information (as table) - Use structured details first, then fallback to bid
        # Section: Tender Information (as table)
        elements.append(Paragraph("ADDITIONAL TENDER INFORMATION", heading_style))
        info = brief.get('tender_info') or {}
        tender_table_data = [["Field", "Value"]]
        
        # Use structured reference_numbers for tender_id and ra_number first
        tender_id_value = reference_numbers.get('tender_id') or info.get('tender_id') or bid.get('bid_number') or 'Not found in document'
        ra_number_value = reference_numbers.get('rfp_reference') or info.get('ra_number') or bid.get('ra_number') or 'Not found in document'
        
        # Use structured project_details for department and organization
        department_value = project_details.get('department') or info.get('department') or bid.get('department') or 'Not found in document'
        organization_value = info.get('organization') or bid.get('organization') or 'Not found in document'
        
        # Build table with priority: structured details > info > bid
        tender_table_data.append(["Tender Id", tender_id_value])
        tender_table_data.append(["Ra Number", ra_number_value])
        tender_table_data.append(["Organization", organization_value])
        tender_table_data.append(["Department", department_value])
        
        for key in ['bid_type', 'status', 'start_date', 'end_date', 'items', 'quantity']:
            label = key.replace('_', ' ').title()
            value = info.get(key, '') or bid.get(key, '')
            if not value or value == 'null' or value == 'None':
                value = 'Not found in document'
            tender_table_data.append([label, str(value)])
        
        tender_table = create_table(tender_table_data, [2*inch, 4.5*inch])
        if tender_table:
            elements.append(tender_table)
        elements.append(Spacer(1, 0.15*inch))
        
        # Section 2: Scope & Background
        # Section: Scope & Background
        elements.append(Paragraph("SCOPE & BACKGROUND", heading_style))
        scope_text = brief.get('scope_analysis', 'Not found in document')
        # Also include raw scope_of_work from details if available
        if details_data.get('scope_of_work') and scope_text == 'Not found in document':
            scope_text = details_data.get('scope_of_work')
        elements.append(safe_paragraph(scope_text))
        elements.append(Spacer(1, 0.15*inch))
        
        # Section 3: Eligibility & Qualification Assessment
        # Section: Eligibility & Qualification Assessment
        elements.append(Paragraph("ELIGIBILITY & QUALIFICATION ASSESSMENT", heading_style))
        elig = brief.get('eligibility_assessment') or {}
        if elig.get('summary'):
            elements.append(safe_paragraph(elig.get('summary')))
        # Also include raw eligibility_criteria from details
        if details_data.get('eligibility_criteria'):
            elements.append(Paragraph("<b>Detailed Eligibility Criteria:</b>", subheading_style))
            elements.append(safe_paragraph(details_data.get('eligibility_criteria')))
        # Eligibility details table
        elig_table_data = []
        if elig.get('company_requirements') and elig.get('company_requirements') != 'Not found in document':
            elig_table_data.append(["Company Requirements", elig.get('company_requirements')])
        if elig.get('certifications_required'):
            certs = elig.get('certifications_required')
            if isinstance(certs, list):
                certs = ', '.join(certs)
            if certs and certs != 'Not found in document':
                elig_table_data.append(["Certifications Required", certs])
        if elig.get('financial_requirements') and elig.get('financial_requirements') != 'Not found in document':
            elig_table_data.append(["Financial Requirements", elig.get('financial_requirements')])
        if elig.get('exemptions_available') and elig.get('exemptions_available') != 'Not found in document':
            elig_table_data.append(["Exemptions Available", elig.get('exemptions_available')])
        if elig.get('feasibility'):
            feas_color = colors.HexColor('#10b981') if elig.get('feasibility') == 'HIGH' else (colors.HexColor('#ef4444') if elig.get('feasibility') == 'LOW' else colors.HexColor('#f59e0b'))
            feas_hex = feas_color.hexval().replace('0x', '#')
            elig_table_data.append(["Feasibility", f"<font color=\"{feas_hex}\">{elig.get('feasibility')}</font>"])
        if elig_table_data:
            elig_table = create_table([["Aspect", "Details"]] + elig_table_data, [2*inch, 4.5*inch])
            if elig_table:
                elements.append(elig_table)
        elements.append(Spacer(1, 0.15*inch))
        
        # Section 4: Technical Requirements & Feasibility
        # Section: Technical Requirements & Feasibility
        elements.append(Paragraph("TECHNICAL REQUIREMENTS & FEASIBILITY", heading_style))
        tech = brief.get('technical_feasibility') or {}
        if tech.get('summary'):
            elements.append(safe_paragraph(tech.get('summary')))
        # Also include raw technical_specification from details
        if details_data.get('technical_specification'):
            elements.append(Paragraph("<b>Detailed Technical Specifications:</b>", subheading_style))
            elements.append(safe_paragraph(details_data.get('technical_specification')))
        # Technical details table
        tech_table_data = []
        if tech.get('mandatory_requirements'):
            reqs = tech.get('mandatory_requirements')
            if isinstance(reqs, list):
                reqs = '; '.join(reqs)
            if reqs and reqs != 'Not found in document':
                tech_table_data.append(["Mandatory Requirements", reqs])
        if tech.get('compliance_standards'):
            stds = tech.get('compliance_standards')
            if isinstance(stds, list):
                stds = ', '.join(stds)
            if stds and stds != 'Not found in document':
                tech_table_data.append(["Compliance Standards", stds])
        if tech.get('equipment_specs') and tech.get('equipment_specs') != 'Not found in document':
            tech_table_data.append(["Equipment Specifications", tech.get('equipment_specs')])
        if tech.get('feasibility'):
            feas_color = colors.HexColor('#10b981') if tech.get('feasibility') == 'HIGH' else (colors.HexColor('#ef4444') if tech.get('feasibility') == 'LOW' else colors.HexColor('#f59e0b'))
            feas_hex = feas_color.hexval().replace('0x', '#')
            tech_table_data.append(["Feasibility", f"<font color=\"{feas_hex}\">{tech.get('feasibility')}</font>"])
        if tech_table_data:
            tech_table = create_table([["Aspect", "Details"]] + tech_table_data, [2*inch, 4.5*inch])
            if tech_table:
                elements.append(tech_table)
        elements.append(Spacer(1, 0.15*inch))
        
        # Section 5: Commercial & Financial Terms
        # Section: Commercial & Financial Terms
        elements.append(Paragraph("COMMERCIAL & FINANCIAL TERMS", heading_style))
        comm = brief.get('commercial_analysis') or {}
        if comm.get('summary'):
            elements.append(safe_paragraph(comm.get('summary')))
        # Also include raw commercial_terms and supply_delivery_conditions from details
        if details_data.get('commercial_terms'):
            elements.append(Paragraph("<b>Detailed Commercial Terms:</b>", subheading_style))
            elements.append(safe_paragraph(details_data.get('commercial_terms')))
        if details_data.get('supply_delivery_conditions'):
            elements.append(Paragraph("<b>Supply & Delivery Conditions:</b>", subheading_style))
            elements.append(safe_paragraph(details_data.get('supply_delivery_conditions')))
        # Commercial details table
        comm_table_data = []
        if comm.get('estimated_value') and comm.get('estimated_value') != 'Not found in document':
            comm_table_data.append(["Estimated Value", comm.get('estimated_value')])
        if comm.get('emd_requirements') and comm.get('emd_requirements') != 'Not found in document':
            comm_table_data.append(["EMD Requirements", comm.get('emd_requirements')])
        if comm.get('payment_terms') and comm.get('payment_terms') != 'Not found in document':
            comm_table_data.append(["Payment Terms", comm.get('payment_terms')])
        if comm.get('contract_terms') and comm.get('contract_terms') != 'Not found in document':
            comm_table_data.append(["Contract Terms", comm.get('contract_terms')])
        if comm.get('penalties') and comm.get('penalties') != 'Not found in document':
            comm_table_data.append(["Penalties", comm.get('penalties')])
        if comm.get('guarantees') and comm.get('guarantees') != 'Not found in document':
            comm_table_data.append(["Guarantees", comm.get('guarantees')])
        if comm.get('insurance') and comm.get('insurance') != 'Not found in document':
            comm_table_data.append(["Insurance", comm.get('insurance')])
        if comm.get('price_reasonableness') and comm.get('price_reasonableness') != 'Not found in document':
            comm_table_data.append(["Price Reasonableness", comm.get('price_reasonableness')])
        if comm.get('feasibility'):
            feas_color = colors.HexColor('#10b981') if comm.get('feasibility') == 'HIGH' else (colors.HexColor('#ef4444') if comm.get('feasibility') == 'LOW' else colors.HexColor('#f59e0b'))
            feas_hex = feas_color.hexval().replace('0x', '#')
            comm_table_data.append(["Feasibility", f"<font color=\"{feas_hex}\">{comm.get('feasibility')}</font>"])
        if comm_table_data:
            comm_table = create_table([["Aspect", "Details"]] + comm_table_data, [2*inch, 4.5*inch])
            if comm_table:
                elements.append(comm_table)
        elements.append(Spacer(1, 0.15*inch))
        
        # Section 6: Risk Assessment & Key Concerns
        # Section: Risk Assessment & Key Concerns
        elements.append(Paragraph("RISK ASSESSMENT & KEY CONCERNS", heading_style))
        risk = brief.get('risk_assessment') or {}
        # Risk levels table
        risk_table_data = [["Risk Category", "Level"]]
        risk_colors = {'HIGH': colors.HexColor('#ef4444'), 'MEDIUM': colors.HexColor('#f59e0b'), 'LOW': colors.HexColor('#10b981')}
        for key in ['compliance_risk', 'timeline_risk', 'commercial_risk', 'technical_risk', 'operational_risk']:
            if key in risk and risk[key]:
                risk_level = risk[key]
                risk_color = risk_colors.get(risk_level, colors.black)
                risk_hex = risk_color.hexval().replace('0x', '#')
                risk_table_data.append([key.replace('_', ' ').title(), f"<font color=\"{risk_hex}\">{risk_level}</font>"])
        if risk.get('overall_risk'):
            risk_level = risk.get('overall_risk')
            risk_color = risk_colors.get(risk_level, colors.black)
            risk_hex = risk_color.hexval().replace('0x', '#')
            risk_table_data.append(["<b>Overall Risk</b>", f"<b><font color=\"{risk_hex}\">{risk_level}</font></b>"])
        if len(risk_table_data) > 1:
            risk_table = create_table(risk_table_data, [2.5*inch, 4*inch])
            if risk_table:
                elements.append(risk_table)
        if risk.get('risk_details'):
            elements.append(Spacer(1, 0.1*inch))
            elements.append(Paragraph("<b>Risk Details:</b>", subheading_style))
            elements.append(safe_paragraph(risk.get('risk_details')))
        # Key Concerns
        concerns = brief.get('key_concerns') or []
        if concerns:
            elements.append(Spacer(1, 0.1*inch))
            elements.append(Paragraph("Key Concerns", subheading_style))
            for i, c_text in enumerate(concerns, 1):
                elements.append(safe_paragraph(f"{i}. {c_text}"))
        elements.append(Spacer(1, 0.15*inch))
        
        # Section 7: Action Items & Next Steps
        actions = brief.get('action_items') or []
        if actions:
            elements.append(Paragraph("ACTION ITEMS & NEXT STEPS", heading_style))
            for i, item in enumerate(actions, 1):
                elements.append(safe_paragraph(f"{i}. {item}"))
        
        # Build PDF
        doc.build(elements)
        buffer.seek(0)
        
        filename = f"Tender_Brief_{tender_id.replace('/', '_').replace(' ', '_')}.pdf"
        return send_file(
            buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=filename
        )
    
    except Exception as e:
        logger.error(f"Tender brief PDF generation error: {e}", exc_info=True)
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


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

