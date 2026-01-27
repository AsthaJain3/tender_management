
import json

# --- COPIED & ADAPTED FROM src/retrieval/improved_extraction.py ---

def _extract_bid_details_table(markdown_text: str):
    if not markdown_text:
        return []

    extracted_rows = []
    
    # Keys commonly found in the Bid Details table
    known_keys = [
        "Bid Number", "Bid Validity", "Bid Opening", "Offer Validity", 
        "Department Name", "Organisation Name", "Ministry Name",
        "Item Category", "Project Experience", "Turnover", "EMD"
    ]
    
    lines = markdown_text.split('\n')
    captured_tables = []
    current_table = []
    
    for line in lines:
        line = line.strip()
        if not line.startswith('|'):
            if current_table:
                captured_tables.append(current_table)
                current_table = []
            continue
        
        cells = [c.strip() for c in line.split('|')]
        
        # --- THE FIX: relaxed length check ---
        if cells[0] == '':
             if len(cells) < 3: continue 
             raw_label = cells[1]
             raw_value = cells[2]
        else:
             raw_label = cells[0]
             raw_value = cells[1]

        if '---' in raw_label:
            continue
        
        if not raw_label.replace('*','').strip():
            continue

        current_table.append((raw_label, raw_value))
        
    if current_table:
        captured_tables.append(current_table)
        
    best_table = []
    max_matches = 0
    
    for table in captured_tables:
        matches = 0
        temp_rows = []
        for label, value in table:
            clean_label = label
            if '/' in label:
                parts = label.split('/')
                clean_label = parts[-1].strip()
            
            clean_label = clean_label.replace('**', '').replace('*', '').strip()
            clean_value = value.replace('**', '').replace('*', '').strip()
            
            if any(k.lower() in clean_label.lower() for k in known_keys):
                matches += 1
            
            # Additional check: avoid empty values if possible or keep them? Original logic keeps them.
            temp_rows.append({"label": clean_label, "value": clean_value})
        
        if matches > max_matches:
            max_matches = matches
            best_table = temp_rows

    if max_matches >= 1:
        return best_table
    return []

def _migrate_old_fields(answers):
    migrated = {}
    
    # ... (other fields omitted for brevity) ...
    if answers.get('scope_of_work'):
        migrated['scope_of_work'] = answers['scope_of_work']

    # --- THE FIX: Persistence of table ---
    if answers.get('bid_details_table'):
        migrated['bid_details_table'] = answers['bid_details_table']
    
    return migrated

# --- TEST ---

def run_test():
    print("Testing extraction logic...")
    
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
    
    table = _extract_bid_details_table(markdown_text)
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
    # Note: "Bid Opening Date/Time | 2024-12-12 15:00:00" -> splits to ['', 'Bid Opening...', '2024...'] -> len 3.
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
    migrated = _migrate_old_fields(answers)
    
    if "bid_details_table" in migrated:
        print(f"✅ 'bid_details_table' is present in migrated output with {len(migrated['bid_details_table'])} rows.")
    else:
        print("❌ 'bid_details_table' is MISSING in migrated output.")

if __name__ == "__main__":
    run_test()
