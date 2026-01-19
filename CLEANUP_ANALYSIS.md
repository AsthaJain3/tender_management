# Repository Cleanup Analysis

## Executive Summary

This document identifies redundant code, unused modules, and cleanup opportunities while preserving all current functionality.

## Current Active Components ✅

### Core Application Flow
1. **`src/web/app.py`** - Main Flask web application (ENTRY POINT)
2. **`src/gem/agent.py`** - GEM search agent with browser automation
3. **`src/gem/parser.py`** - Bid data parser
4. **`src/gem/query_processor.py`** - Natural language query processor
5. **`src/prima_facie/scrutiny.py`** - Main extraction pipeline (uses improved_* modules)

### PDF Processing (Active)
6. **`src/pdf_ingestion/extractor.py`** - PDF to Markdown extraction (USED by improved_ingestion)
7. **`src/pdf_ingestion/improved_ingestion.py`** - Improved ingestion pipeline (ACTIVE)
8. **`src/pdf_ingestion/improved_storage.py`** - Improved storage (ACTIVE)

### Retrieval (Active)
9. **`src/retrieval/improved_retriever.py`** - Improved retriever (ACTIVE)
10. **`src/retrieval/improved_extraction.py`** - Improved extraction (ACTIVE)

### Generation (Active)
11. **`src/brief/generator.py`** - Tender brief generator (ACTIVE)
12. **`src/brief/prompts.py`** - Brief generation prompts (ACTIVE)
13. **`src/summary/generator.py`** - Summary generator (ACTIVE)

### Models & Utils (Active)
14. **`src/models/*`** - All model files (ACTIVE)
15. **`src/utils/*`** - All utility files (ACTIVE)
16. **`src/config.py`** - Configuration (ACTIVE)

### Testing & Tools
17. **`src/web/pdf_tester.py`** - Standalone PDF tester app (ACTIVE - separate port)
18. **`run_web.py`** - Web server entry point (ACTIVE)
19. **`run_pdf_tester.py`** - PDF tester entry point (ACTIVE)

---

## Redundant/Unused Components ❌

### 1. Old PDF Ingestion Pipeline (Replaced by improved_*)

**Files to DELETE:**
- ❌ `src/pdf_ingestion/ingestion.py` - Old ingestion function (replaced by `ImprovedIngestion`)
- ❌ `src/pdf_ingestion/chunker.py` - Old chunker (not used by improved pipeline)
- ❌ `src/pdf_ingestion/classifier.py` - Old classifier (not used by improved pipeline)
- ❌ `src/pdf_ingestion/clause_splitter.py` - Old splitter (not used by improved pipeline)
- ❌ `src/pdf_ingestion/clause_merger.py` - Old merger (not used by improved pipeline)
- ❌ `src/pdf_ingestion/table_extractor.py` - Old table extractor (not used by improved pipeline)

**Note:** `src/pdf_ingestion/storage.py` is still used internally by `improved_ingestion.py`, so **KEEP IT**.

### 2. Old Retrieval Pipeline (Replaced by improved_*)

**Files to DELETE:**
- ❌ `src/retrieval/retriever.py` - Old `IntentFilteredRetriever` (replaced by `ImprovedRetriever`)
- ❌ `src/retrieval/intent_classifier.py` - Old `QueryIntentClassifier` (not used)
- ❌ `src/retrieval/deduplicator.py` - Old `Deduplicator` (not used)
- ❌ `src/retrieval/cross_reference.py` - Old `CrossReferenceResolver` (not used)
- ❌ `src/retrieval/assembler.py` - Old `ContextAssembler` (not used)

### 3. Test Files (Outdated/Unused)

**Files to REVIEW/DELETE:**
- ⚠️ `tests/test_extraction.py` - May be outdated
- ⚠️ `tests/test_pdf_ingestion.py` - May be outdated
- ⚠️ `tests/test_phase_3.py` - Phase-specific test
- ⚠️ `tests/test_phase_a.py` - Phase-specific test
- ⚠️ `tests/test_phase_b.py` - Phase-specific test
- ⚠️ `tests/test_phases.py` - Phase-specific test

**Recommendation:** Review these tests. If they test old pipelines, delete them. If they test current functionality, update them.

### 4. Documentation Files (Outdated)

**Files to REVIEW/UPDATE:**
- ⚠️ `documentation/README_WEB.md` - May reference old features
- ⚠️ `documentation/QUICK_START.md` - May reference old features
- ⚠️ `documentation/PLAN.md` - Planning doc (may be outdated)
- ⚠️ `documentation/PHASE_STATUS.md` - Phase tracking (may be outdated)
- ⚠️ `documentation/REFACTORING_PLAN.md` - Old refactoring plan
- ⚠️ `documentation/IMPLEMENTATION_SUMMARY.md` - Old summary
- ⚠️ `documentation/PROJECT_STRUCTURE.md` - May reference deleted files
- ⚠️ `documentation/MODELS_AND_ALGORITHMS.md` - May reference old models
- ⚠️ `documentation/DEPENDENCY_RULES.md` - May reference old dependencies

**Recommendation:** Consolidate into a single `README.md` or `docs/` folder with current info.

### 5. Scripts (Review)

**Files to REVIEW:**
- ⚠️ `scripts/delete_pinecone_index.py` - Utility script (KEEP if useful)
- ⚠️ `scripts/inspect_pinecone_chunks.py` - Utility script (KEEP if useful)
- ⚠️ `scripts/setup_pdf_ingestion.py` - Setup script (may be outdated)

### 6. Sample Files

**Files to KEEP:**
- ✅ `Sample_Tender_Brief_Tender.docx` - Template file (USED)
- ⚠️ `Tender_Brief_GEM_2025_B_7039461.pdf` - Generated sample (may delete)

---

## Cleanup Actions

### Phase 1: Safe Deletions (No Dependencies)

```bash
# Old PDF ingestion components
rm src/pdf_ingestion/ingestion.py
rm src/pdf_ingestion/chunker.py
rm src/pdf_ingestion/classifier.py
rm src/pdf_ingestion/clause_splitter.py
rm src/pdf_ingestion/clause_merger.py
rm src/pdf_ingestion/table_extractor.py

# Old retrieval components
rm src/retrieval/retriever.py
rm src/retrieval/intent_classifier.py
rm src/retrieval/deduplicator.py
rm src/retrieval/cross_reference.py
rm src/retrieval/assembler.py
```

### Phase 2: Update Imports

**Files to update after Phase 1:**

1. **`src/pdf_ingestion/__init__.py`**
   - Remove exports for deleted modules
   - Keep only: `PDFExtractor`, `ImprovedIngestion`, `ImprovedStorage`

2. **`src/retrieval/__init__.py`**
   - Remove exports for deleted modules
   - Keep only: `ImprovedRetriever`, `ImprovedExtraction`

### Phase 3: Test Cleanup

```bash
# Review and delete outdated tests
# (After verifying they don't test current functionality)
```

### Phase 4: Documentation Consolidation

- Consolidate documentation into `README.md` and `docs/` folder
- Remove outdated planning/phase docs
- Keep only current architecture docs

---

## Files to Keep (Critical)

### Core Application
- ✅ `src/web/app.py` - Main Flask app
- ✅ `src/gem/agent.py` - Search agent
- ✅ `src/gem/parser.py` - Bid parser
- ✅ `src/gem/query_processor.py` - Query processor
- ✅ `src/prima_facie/scrutiny.py` - Extraction pipeline

### PDF Processing
- ✅ `src/pdf_ingestion/extractor.py` - PDF extraction
- ✅ `src/pdf_ingestion/improved_ingestion.py` - Improved ingestion
- ✅ `src/pdf_ingestion/improved_storage.py` - Improved storage
- ✅ `src/pdf_ingestion/storage.py` - Base storage (used by improved_ingestion)

### Retrieval
- ✅ `src/retrieval/improved_retriever.py` - Improved retriever
- ✅ `src/retrieval/improved_extraction.py` - Improved extraction

### Generation
- ✅ `src/brief/generator.py` - Brief generator
- ✅ `src/brief/prompts.py` - Brief prompts
- ✅ `src/summary/generator.py` - Summary generator

### Models & Config
- ✅ `src/models/*` - All model files
- ✅ `src/utils/*` - All utility files
- ✅ `src/config.py` - Configuration

### Entry Points
- ✅ `run_web.py` - Web server
- ✅ `run_pdf_tester.py` - PDF tester
- ✅ `requirements.txt` - Dependencies

---

## Impact Assessment

### Low Risk (Safe to Delete)
- Old ingestion/retrieval modules (replaced by improved_*)
- Old test files (if outdated)
- Outdated documentation

### Medium Risk (Review First)
- Test files (verify they don't test current functionality)
- Documentation (may have useful historical context)

### High Risk (Do Not Delete)
- Any file imported by active code
- Models, config, utils
- Entry points and main application files

---

## Verification Steps

After cleanup:

1. **Run the application:**
   ```bash
   python run_web.py
   ```

2. **Test search functionality:**
   - Natural language search
   - Keyword search
   - Extract details
   - Generate brief

3. **Test PDF tester:**
   ```bash
   python run_pdf_tester.py
   ```

4. **Check imports:**
   ```bash
   python -m py_compile src/**/*.py
   ```

5. **Run any remaining tests:**
   ```bash
   pytest tests/  # If tests exist and are current
   ```

---

## Summary

**Total files to delete:** ~11-15 files
**Total files to review:** ~10-15 files
**Estimated cleanup time:** 30-60 minutes
**Risk level:** LOW (if following this plan)

