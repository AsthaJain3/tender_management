
from src.retrieval.improved_extraction import ImprovedExtraction
# Mocking dependencies
class MockStorage: pass
class MockRetriever: pass

def test_extraction_logic():
    print("Testing extraction logic...")
    
    # Instantiate (hacky bypass of init checks if possible, or just mock everything)
    # Since __init__ requires API key, we might need to subclass or mock OpenAI
    
    # Actually, let's just copy the relevant functions to test logic in isolation 
    # OR safer: Initialize with dummy key (since we won't call LLM for this test)
    
    try:
        extractor = ImprovedExtraction(MockStorage(), MockRetriever(), openai_api_key="dummy")
    except Exception as e:
        print(f"Init failed: {e}")
        return

    # 1. Test Table Extraction Logic (including missing trailing pipe)
    markdown_text = """
Some text...

| Bid Details | Values |
|---|---|
| Bid Number | GEM/2024/B/123456 |
| Bid Offer Validity (From End Date) | 180 (Days) |
| Bid Opening Date/Time | 2024-12-12 15:00:00
| Item Category | Desktop Computers |

More text...
"""
    print(f"\nScanning Markdown:\n{markdown_text}")
    
    table = extractor._extract_bid_details_table(markdown_text)
    print(f"\nExtracted Table ({len(table)} rows):")
    for row in table:
        print(row)
        
    expected_validity = "180 (Days)"
    found_validity = any(r['value'] == expected_validity for r in table if 'Validity' in r['label'])
    
    if found_validity:
        print("\n✅ Bid Validity row detected successfully.")
    else:
        print("\n❌ Bid Validity row NOT detected.")
        
    # Check "Bid Opening Date/Time" which has missing trailing pipe in my example
    found_opening = any("Bid Opening" in r['label'] for r in table)
    if found_opening:
         print("✅ Bid Opening row (missing trailing pipe) detected successfully.")
    else:
         print("❌ Bid Opening row (missing trailing pipe) NOT detected.")

    # 2. Test Migration Logic (Persistence of table)
    answers = {
        "scope_of_work": "Some scope",
        "bid_details_table": table
    }
    
    print("\nRunning _migrate_old_fields...")
    migrated = extractor._migrate_old_fields(answers)
    
    if "bid_details_table" in migrated:
        print(f"✅ 'bid_details_table' is present in migrated output with {len(migrated['bid_details_table'])} rows.")
    else:
        print("❌ 'bid_details_table' is MISSING in migrated output.")

if __name__ == "__main__":
    test_extraction_logic()
