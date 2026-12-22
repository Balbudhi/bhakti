"""Display labels and line codes for song.txt and reviewed private handoffs."""

CODES = {
    "Hindi": "hi", "Marathi": "mr", "Punjabi": "pa", "Braj": "bra", "Kannada": "kn",
    "Sanskrit": "sa", "Telugu": "te", "Tamil": "ta", "Odia": "or", "Gujarati": "gu",
    "Awadhi": "awa", "Bengali": "bn", "Rajasthani": "raj", "Urdu": "ur", "Maithili": "mai",
    "Pāli": "pi", "Prakrit": "pra", "Dogri": "doi", "Malvi": "mup", "English": "en",
    "Haryanvi": "bgc", "Bhojpuri": "bho", "Hindavi": "hi", "Persian": "fa",
}

# Hindavi requires an explicit historical identification. A bare hi still means Hindi.
LABELS = {code: name for name, code in CODES.items()}
LABELS["hi"] = "Hindi"
