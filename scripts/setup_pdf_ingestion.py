"""Setup verification and demo for PDF ingestion"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

def check_dependencies():
    """Check if all required dependencies are installed"""
    print("Checking dependencies...")
    
    missing = []
    
    try:
        import pypdf
        print("✓ pypdf installed")
    except ImportError:
        missing.append("pypdf")
        print("✗ pypdf not installed")
    
    try:
        import pdf2image
        print("✓ pdf2image installed")
    except ImportError:
        missing.append("pdf2image")
        print("✗ pdf2image not installed")
    
    try:
        import openai
        print("✓ openai installed")
    except ImportError:
        missing.append("openai")
        print("✗ openai not installed")
    
    try:
        import pinecone
        print("✓ pinecone installed")
    except ImportError:
        missing.append("pinecone")
        print("✗ pinecone not installed")
    
    try:
        from langchain_text_splitters import MarkdownHeaderTextSplitter
        print("✓ langchain-text-splitters installed")
    except ImportError:
        missing.append("langchain-text-splitters")
        print("✗ langchain-text-splitters not installed")
    
    if missing:
        print(f"\nMissing dependencies: {', '.join(missing)}")
        print("Install with: pip install " + " ".join(missing))
        return False
    
    print("\n✓ All dependencies installed!")
    return True

def check_system_dependencies():
    """Check system dependencies (poppler)"""
    print("\nChecking system dependencies...")
    
    import subprocess
    try:
        result = subprocess.run(
            ["which", "pdftoppm"],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            print("✓ poppler (pdftoppm) found")
            return True
        else:
            print("✗ poppler not found")
            print("  Install with: brew install poppler (macOS)")
            return False
    except Exception as e:
        print(f"✗ Error checking poppler: {e}")
        return False

def check_environment():
    """Check environment variables"""
    print("\nChecking environment variables...")
    
    openai_key = os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
    pinecone_key = os.getenv("PINECONE_API_KEY")
    
    if openai_key:
        print("✓ OPENAI_API_KEY found")
    else:
        print("⚠ OPENAI_API_KEY not set (required for PDF extraction and embeddings)")
    
    if pinecone_key:
        print("✓ PINECONE_API_KEY found")
    else:
        print("⚠ PINECONE_API_KEY not set (optional, for vector storage)")
    
    return bool(openai_key)

def test_imports():
    """Test if all modules can be imported"""
    print("\nTesting module imports...")
    
    try:
        from src.pdf_ingestion import PDFExtractor, SectionChunker, SectionClassifier, PDFStorage, ingest_tender_pdf
        print("✓ PDF ingestion modules imported successfully")
        return True
    except Exception as e:
        print(f"✗ Import failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Run all checks"""
    print("="*60)
    print("PDF Ingestion Setup Verification")
    print("="*60)
    
    all_ok = True
    
    # Check dependencies
    if not check_dependencies():
        all_ok = False
    
    # Check system dependencies
    if not check_system_dependencies():
        all_ok = False
    
    # Check environment
    env_ok = check_environment()
    if not env_ok:
        all_ok = False
    
    # Test imports
    if not test_imports():
        all_ok = False
    
    print("\n" + "="*60)
    if all_ok:
        print("✓ Setup complete! Ready to use PDF ingestion.")
        print("\nUsage:")
        print('  python test_pdf_ingestion.py "path/to/tender.pdf" "GEM/2025/B/123456"')
    else:
        print("⚠ Setup incomplete. Please fix the issues above.")
    print("="*60)

if __name__ == "__main__":
    main()

