# Models and Algorithms Used

## Overview

This document describes all models, algorithms, and techniques used in the tender management system for classification, matching, and extraction.

---

## 1. Classification Algorithms

### 1.1 Section/Clause Classification (Phase A)
**Location:** `src/pdf_ingestion/classifier.py`

**Algorithm:** **Rule-based Keyword Matching with Weighted Scoring**

- **Type:** Deterministic, rule-based
- **Method:** 
  - Keyword matching with weighted scores
  - Checks heading and content for keywords
  - Returns best match with confidence score (0.0-1.0)
- **No ML model** - Pure keyword-based classification
- **Classes:** 
  - `eligibility_criteria`
  - `scope_of_work`
  - `technical_specification`
  - `commercial_terms`
  - `supply_condition`
  - `general_terms`
  - `tender_brief`
  - `other`

**Example:**
```python
Keyword: "eligibility" → weight 2.0
Keyword: "qualification" → weight 1.5
Best match score = sum of matched keyword weights
Confidence = min(score / 10.0, 1.0)
```

---

### 1.2 Query Intent Classification (Phase B)
**Location:** `src/retrieval/intent_classifier.py`

**Algorithm:** **Rule-based Pattern Matching with Regex**

- **Type:** Deterministic, rule-based
- **Method:**
  - Keyword matching for intent detection
  - Regex patterns for multi-intent detection
  - Returns single or multi-intent with confidence
- **No ML model** - Pattern-based classification
- **Multi-intent patterns:**
  - `\band\b` - "scope and eligibility"
  - `\bor\b` - "scope or eligibility"
  - `,\s+\w+` - Comma-separated items
  - `list\s+(all|the)` - "list all"

**Example:**
```python
Query: "What is scope and eligibility?"
→ Detects "scope" → scope_of_work
→ Detects "eligibility" → eligibility_criteria
→ Detects "and" → multi-intent = True
```

---

## 2. Embedding Models (Vector Search)

### 2.1 Text Embeddings
**Location:** `src/pdf_ingestion/storage.py`

**Model:** **OpenAI `text-embedding-3-small`**

- **Provider:** OpenAI
- **Dimensions:** 1536
- **Purpose:** Convert text chunks and queries to vectors
- **Usage:**
  - Chunk embeddings (stored in Pinecone)
  - Query embeddings (for search)
- **API:** `openai.embeddings.create()`

**Characteristics:**
- Fast and cost-effective
- Good semantic understanding
- Optimized for retrieval tasks

---

### 2.2 Vector Similarity Matching
**Location:** `src/pdf_ingestion/storage.py` (Pinecone)

**Algorithm:** **Cosine Similarity**

- **Metric:** Cosine similarity (dot product of normalized vectors)
- **Vector Database:** Pinecone
- **Index Configuration:**
  - Dimension: 1536
  - Metric: `cosine`
  - Cloud: AWS (Serverless)

**How it works:**
1. Query text → embedding vector (1536 dims)
2. Pinecone searches for similar vectors using cosine similarity
3. Returns top-K most similar chunks
4. Similarity score: 0.0 (dissimilar) to 1.0 (identical)

**Formula:**
```
similarity = (A · B) / (||A|| × ||B||)
```

---

## 3. Deduplication Algorithm

### 3.1 Text Deduplication
**Location:** `src/retrieval/deduplicator.py`

**Algorithm:** **Jaccard Similarity (Word-level Set Comparison)**

- **Type:** Set-based similarity
- **Method:**
  1. Normalize text (lowercase, remove punctuation)
  2. Split into word sets
  3. Calculate Jaccard similarity
  4. Remove if similarity > threshold (default: 0.8)

**Jaccard Similarity Formula:**
```
J(A, B) = |A ∩ B| / |A ∪ B|
```

Where:
- A = set of words in text1
- B = set of words in text2
- ∩ = intersection
- ∪ = union

**Example:**
```
Text1: "The bidder must have 5 years experience"
Text2: "The bidder must have five years experience"
→ Jaccard = 6/7 = 0.86 → Duplicate (if threshold = 0.8)
```

**Note:** Currently only uses text overlap. Embedding similarity mentioned in code but not yet implemented.

---

## 4. LLM Models (Generation/Extraction)

### 4.1 PDF Text Extraction
**Location:** `src/pdf_ingestion/extractor.py`

**Model:** **OpenAI GPT-4o (Vision API)**

- **Provider:** OpenAI
- **Purpose:** Extract structured markdown from PDF images
- **Method:** 
  - Converts PDF pages to images
  - Uses Vision API to extract text with structure
  - Preserves headings, tables, formatting
- **Fallback:** `pypdf` (rule-based text extraction)

**Characteristics:**
- Excellent at preserving document structure
- Handles tables, headers, formatting
- More expensive than text-only models

---

### 4.2 Structured Data Extraction
**Location:** `src/prima_facie/scrutiny.py`

**Model:** **OpenAI GPT-4o-mini**

- **Provider:** OpenAI
- **Purpose:** Extract structured tender details from text
- **Method:**
  - Takes retrieved context (from RAG)
  - Extracts specific fields (scope, eligibility, etc.)
  - Returns structured JSON
- **Temperature:** 0.0 (deterministic)
- **Response Format:** JSON object

**Usage:**
- `_extract_with_llm()` - Direct extraction from PDF text
- `_refine_with_llm()` - Refine RAG results into structured format

**Characteristics:**
- Fast and cost-effective
- Good at structured extraction
- 128k token context window

---

## 5. Summary Table

| Component | Model/Algorithm | Type | Provider |
|-----------|----------------|------|----------|
| **Section Classification** | Keyword matching + weighted scoring | Rule-based | Custom |
| **Intent Classification** | Pattern matching + regex | Rule-based | Custom |
| **Text Embeddings** | `text-embedding-3-small` | Neural network | OpenAI |
| **Vector Search** | Cosine similarity | Mathematical | Pinecone |
| **Deduplication** | Jaccard similarity | Set-based | Custom |
| **PDF Extraction** | GPT-4o Vision | Vision LLM | OpenAI |
| **Data Extraction** | GPT-4o-mini | Text LLM | OpenAI |

---

## 6. Algorithm Flow

### Phase A (Storage):
```
PDF → GPT-4o Vision → Markdown
  ↓
Keyword Classification → clause_type
  ↓
text-embedding-3-small → 1536-dim vector
  ↓
Pinecone (cosine similarity)
```

### Phase B (Retrieval):
```
Query → Pattern Matching → Intent(s)
  ↓
Intent → Filter by clause_type
  ↓
text-embedding-3-small → Query vector
  ↓
Pinecone (cosine similarity) → Top-K chunks
  ↓
Jaccard similarity → Deduplicate
  ↓
Context Assembly → GPT-4o-mini → Structured output
```

---

## 7. Performance Characteristics

| Algorithm | Speed | Accuracy | Cost |
|-----------|-------|----------|------|
| Keyword Classification | ⚡⚡⚡ Very Fast | ⚠️ Moderate | 💰 Free |
| Intent Classification | ⚡⚡⚡ Very Fast | ⚠️ Moderate | 💰 Free |
| Embedding Generation | ⚡⚡ Fast | ✅ High | 💰💰 Low |
| Vector Search | ⚡⚡⚡ Very Fast | ✅ High | 💰💰 Low |
| Jaccard Similarity | ⚡⚡⚡ Very Fast | ✅ High | 💰 Free |
| GPT-4o Vision | ⚡ Slow | ✅✅ Very High | 💰💰💰 High |
| GPT-4o-mini | ⚡⚡ Fast | ✅ High | 💰💰 Low |

---

## 8. Future Improvements

Potential upgrades:
1. **Classification:** Fine-tuned BERT/RoBERTa for better accuracy
2. **Deduplication:** Add embedding similarity (cosine) alongside Jaccard
3. **Embeddings:** Consider `text-embedding-3-large` for better quality
4. **Reranking:** Add cross-encoder reranking for better precision

