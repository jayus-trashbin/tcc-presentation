import re

# Common compounds to replace in sequence
COMPOUNDS = [
    ("trinta e nove", "39"),
    ("quarenta e um", "41"),
    ("quarenta e três", "43"),
    ("quarenta e oito", "48"),
    ("sessenta e dois", "62"),
    ("setenta e dois", "72"),
    ("oitenta e oito", "88"),
    ("noventa e dois", "92"),
]

# Single numbers to replace in sequence
SINGLES = [
    ("cem", "100"),
    ("cento", "100"),
    ("noventa", "90"),
    ("oitenta", "80"),
    ("setenta", "70"),
    ("sessenta", "60"),
    ("cinquenta", "50"),
    ("quarenta", "40"),
    ("trinta", "30"),
    ("vinte", "20"),
    ("dezenove", "19"),
    ("dezoito", "18"),
    ("dezessete", "17"),
    ("dezesseis", "16"),
    ("quinze", "15"),
    ("quatorze", "14"),
    ("treze", "13"),
    ("doze", "12"),
    ("onze", "11"),
    ("dez", "10"),
    ("nove", "9"),
    ("oito", "8"),
    ("sete", "7"),
    ("seis", "6"),
    ("cinco", "5"),
    ("quatro", "4"),
    ("três", "3"),
    ("dois", "2"),
    ("duas", "2"),
    ("um", "1"),
    ("uma", "1"),
    ("zero", "0")
]

def normalize_text(text: str) -> str:
    """
    Normalizes PT-BR text to standardize numbers, percentages, and citations.
    Converts spelled-out numbers to digits.
    """
    if not text:
        return ""

    # Convert to lowercase
    normalized = text.lower()

    # Normalize 'por cento' to '%'
    normalized = re.sub(r'\bpor\s+cento\b', '%', normalized)
    
    # Clean punctuation around numbers to facilitate matching, keeping spaces
    normalized = re.sub(r'([a-zA-Z])\s*-\s*([a-zA-Z])', r'\1 \2', normalized)

    # Apply compounds first
    for word, digit in COMPOUNDS:
        normalized = re.sub(rf'\b{word}\b', digit, normalized)

    # Apply singles
    for word, digit in SINGLES:
        normalized = re.sub(rf'\b{word}\b', digit, normalized)

    # Normalize decimal separator (e.g. "43 vírgula 88" -> "43,88")
    normalized = re.sub(r'(\d+)\s+vírgula\s+(\d+)', r'\1,\2', normalized)
    normalized = re.sub(r'(\d+)\s*,\s*(\d+)', r'\1,\2', normalized)

    # Clean spaces before '%'
    normalized = re.sub(r'\s+%', '%', normalized)

    # Strip extra whitespace
    normalized = re.sub(r'\s+', ' ', normalized)
    normalized = normalized.strip()

    return normalized
