
try:
    import docx
    print("python-docx imported successfully")
except ImportError as e:
    print(f"Failed to import python-docx: {e}")

try:
    from src.prima_facie.scrutiny import PrimaFacieScrutiny
    print("PrimaFacieScrutiny imported successfully")
except Exception as e:
    print(f"Failed to import PrimaFacieScrutiny: {e}")
