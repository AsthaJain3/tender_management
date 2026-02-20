"""
Enhance extraction for sparse GeM bids by injecting standard fallbacks.
Reference: "COMPREHENSIVE ANALYSIS - EVEN FOR SPARSE GeM BIDS"
"""

def enhance_bid_details_table(details):
    """
    Force comprehensive GeM extraction for sparse bids by injecting default
    standard values if they are missing from the extraction.
    
    This ensures the LLM always has 'something' to analyze even if the PDF was empty.
    
    Args:
        details: Either a dictionary or a TenderDetails object (Pydantic model)
    """
    is_dict = isinstance(details, dict)
    
    if is_dict:
        table = details.get("bid_details_table", [])
    else:
        # Assume Pydantic model or object
        table = getattr(details, "bid_details_table", [])

    if table is None:
        table = []
    
    # GeM standard fallbacks (Constants)
    gem_standards = {
        "bid_type": "Two Packet (GeM standard)",
        "mii_default": "Class-I Local Supplier preference applies unless specified otherwise", 
        "delivery_standard": "30-60 days from PO (Standard GeM SLA)",
        "payment_standard": "Standard GeM Payment Terms (10 days after CRAC)",
        "emd_context": "If EMD undefined: Standard GeM EMD is 1-2% of value (Rs. 25K-2L range)"
    }
    
    # We append these as "inferred" rows to the table so the LLM sees them
    # The LLM is instructed to prioritize real rows, but these provide context
    
    # Check what keys are already present to avoid duplicates if possible (simple check)
    existing_keys = set()
    for row in table:
        if isinstance(row, dict) and 'label' in row:
            existing_keys.add(row['label'].lower())
            
    enhanced_rows = []
    
    # Add standards only if vaguely missing
    if not any('bid type' in k for k in existing_keys):
        enhanced_rows.append({"label": "Bid Type (Inferred)", "value": gem_standards["bid_type"]})
        
    if not any('delivery' in k for k in existing_keys):
        enhanced_rows.append({"label": "Delivery Standard (Inferred)", "value": gem_standards["delivery_standard"]})
        
    # Always add these context helpers as "Standard Context"
    enhanced_rows.append({"label": "GeM Policy Context", "value": gem_standards["mii_default"]})
    enhanced_rows.append({"label": "Payment Context", "value": gem_standards["payment_standard"]})
    enhanced_rows.append({"label": "EMD Context", "value": gem_standards["emd_context"]})

    # Combine
    enhanced = table + enhanced_rows
    
    # Update details object (in place or return new)
    if is_dict:
        details["bid_details_table"] = enhanced
    else:
        # Pydantic model - set attribute
        if hasattr(details, "bid_details_table"):
             details.bid_details_table = enhanced
             
    return details
