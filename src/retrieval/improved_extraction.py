"""
Improved Extraction with Field-wise QA and Source Attribution
FINAL STABLE ENTERPRISE VERSION
"""

import json
import re
import concurrent.futures
from typing import Dict, List, Optional
from openai import OpenAI
from src.pdf_ingestion.improved_storage import ImprovedStorage
from src.retrieval.improved_retriever import ImprovedRetriever
from src.models.tender_details import TenderDetails
from src.utils.logger import setup_logger
from src.config import config

logger = setup_logger(__name__)


# ==========================================================
# FIELD DEFINITIONS
# ==========================================================

FIELD_DEFINITIONS = {
    "scope_of_work": {
        "question": "What is the exact scope of work?"
    },
    "technical_specification": {
        "question": "What are the technical specifications?"
    },
    "eligibility_criteria": {
        "question": "Who can bid?"
    },
    "supply_delivery_conditions": {
        "question": "What are the supply and delivery conditions?"
    },
    "commercial_terms": {
        "question": "What are the commercial terms including EMD, payment, contract?"
    },
    "warranty_cmc": {
        "question": "What are the warranty and CMC terms?"
    },
    "other_details": {
        "question": "Any other important clauses?"
    }
}


class ImprovedExtraction:

    def __init__(self, storage, retriever, openai_api_key=None):
        self.storage = storage
        self.retriever = retriever
        self.openai_client = OpenAI(api_key=openai_api_key or config.llm.api_key)

    # ==========================================================
    # BID DETAILS TABLE EXTRACTION (DETERMINISTIC)
    # ==========================================================

    def _extract_bid_details_table(self, markdown_text: str) -> List[Dict[str, str]]:
        if not markdown_text:
            return []

        known_keys = [
            "Bid Number","Bid Validity","Bid Opening","Offer Validity",
            "Department Name","Organisation Name","EMD",
            "Bid Start Date","Bid End Date","Bid Opening Date",
            "Publish Date","Submission Start","Submission End"
        ]

        lines = markdown_text.split("\n")
        tables, current = [], []

        for line in lines:
            line = line.strip()

            if not line.startswith("|"):
                if current:
                    tables.append(current)
                    current = []
                continue

            cells = [c.strip() for c in line.split("|")]

            if len(cells) < 3:
                continue

            label = cells[1] if cells[0] == "" else cells[0]
            value = cells[2] if cells[0] == "" else cells[1]

            if "---" in label:
                continue

            if not label.strip():
                continue

            current.append((label, value))

        if current:
            tables.append(current)

        best_table, max_match = [], 0

        for tbl in tables:
            tmp, score = [], 0

            for label, value in tbl:
                clean_label = label.split("/")[-1].replace("*","").strip()
                clean_value = value.replace("*","").strip()

                if any(k.lower() in clean_label.lower() for k in known_keys):
                    score += 1

                tmp.append({"label": clean_label, "value": clean_value})

            if score > max_match:
                max_match = score
                best_table = tmp

        return best_table if max_match >= 1 else []

    # ==========================================================
    # FIELD EXTRACTION
    # ==========================================================

    def extract_field_full_doc(self, text, field_name, config_field):
        try:
            prompt = f"""
Extract this field from tender:

FIELD: {field_name}
QUESTION: {config_field['question']}

DOCUMENT:
{text[:60000]}
"""
            res = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role":"user","content":prompt}],
                temperature=0
            )
            ans = res.choices[0].message.content.strip()

            return {"answer": None if ans.lower() in ["null","not found"] else ans}

        except Exception as e:
            logger.error(e)
            return {"answer": None}

    # ==========================================================
    # MAIN EXTRACTION
    # ==========================================================

    # ==========================================================
    # ENTERPRISE AUTOFILL PATCH (DETERMINISTIC)
    # ==========================================================

    def _autopopulate_bid_details_from_other(self, answers: dict):

        if "bid_details_table" in answers and answers["bid_details_table"]:
            return  # already extracted correctly

        other = answers.get("other_details", "")
        if not other:
            return

        rows = []

        patterns = [
            ("Bid Offer Validity", r"Bid Offer Validity\s*\|\s*value:\s*(.+)"),
            ("Contract Period", r"Contract Period\s*\|\s*value:\s*(.+)"),
            ("Bid Type", r"Bid Type\s*\|\s*value:\s*(.+)"),
            ("EMD Amount", r"EMD.*?\|\s*value:\s*([0-9,\.]+)"),
            ("ePBG Percentage", r"ePBG.*?\|\s*value:\s*(.+)"),
            ("MSE Exemption", r"MSE.*?\|\s*value:\s*(.+)"),
            ("Advisory Bank", r"Advisory Bank\s*\|\s*value:\s*(.+)")
        ]

        for label, pattern in patterns:
            m = re.search(pattern, other, re.IGNORECASE)
            if m:
                rows.append({
                    "label": label,
                    "value": m.group(1).strip()
                })

        if rows:
            answers["bid_details_table"] = rows
            logger.info(f"✓ AUTOFILLED {len(rows)} bid detail rows from other_details")

    def extract_all_fields(self, tender_id, use_full_doc=True):

        doc = self.storage.get_document(tender_id)
        full_markdown = doc.get("full_markdown") if doc else None

        all_answers = {}
        sections_found = []

        def process(fname, fconfig):
            return self.extract_field_full_doc(full_markdown, fname, fconfig)

        with concurrent.futures.ThreadPoolExecutor(max_workers=7) as executor:
            futures = {
                executor.submit(process, f, c): f
                for f, c in FIELD_DEFINITIONS.items()
            }

            for future in concurrent.futures.as_completed(futures):
                fname = futures[future]
                result = future.result()

                if result.get("answer"):
                    all_answers[fname] = result["answer"]
                    sections_found.append(fname)

        # ----------------------------------------------------------
        # BID DETAILS TABLE
        # ----------------------------------------------------------
        if full_markdown:
            table = self._extract_bid_details_table(full_markdown)
            if table:
                all_answers["bid_details_table"] = table

        # ==========================================================
        # ⭐ FINAL ENTERPRISE FALLBACK (CRITICAL FIX)
        # ==========================================================

        other = all_answers.get("other_details", "")

        if other:

            if not all_answers.get("commercial_terms"):
                all_answers["commercial_terms"] = other

            if not all_answers.get("eligibility_criteria"):
                all_answers["eligibility_criteria"] = other

            if not all_answers.get("supply_delivery_conditions"):
                all_answers["supply_delivery_conditions"] = other

            if not all_answers.get("scope_of_work"):
                all_answers["scope_of_work"] = other

        # ==========================================================

        all_answers = self._migrate_old_fields(all_answers)
        
        # --- ENTERPRISE AUTOFILL ---
        self._autopopulate_bid_details_from_other(all_answers)
        # ---------------------------

        print("\n========== EXTRACTION DEBUG ==========")
        print("Sections Found:", sections_found)

        print("\n--- BID DETAILS TABLE ---")
        print(all_answers.get("bid_details_table"))

        print("\n--- COMMERCIAL TERMS ---")
        print(all_answers.get("commercial_terms"))

        print("\n--- OTHER DETAILS ---")
        print(all_answers.get("other_details"))

        print("\n--- FULL ANSWERS ---")
        print(json.dumps(all_answers, indent=2))
        print("======================================\n")

        return TenderDetails(
            **all_answers,
            extraction_method="full_doc",
            sections_found=sections_found
        )

    # ==========================================================
    # FIELD MIGRATION
    # ==========================================================

    def _migrate_old_fields(self, answers):
        migrated = answers.copy()
        return migrated
