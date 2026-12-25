"""
AI-powered structured business card extractor.
- Primary engine: OpenAI Vision API (gpt-4o-mini / configurable) reading BOTH front
  and back card images directly in English, Gujarati (ગુજરાતી), and Hindi (हिन्दी),
  combined with any local OCR text.
- Fallback engine: Intelligent Indian visiting card heuristic/regex parser for
  GSTIN, mobile numbers, emails, websites, social links, designations, industries,
  and addresses.
"""

from __future__ import annotations

import json
import os
import re
from datetime import date
from typing import Any, Optional

from . import config
from .ocr_service import detect_scripts_in_text, image_bytes_to_data_url

# Indian GSTIN format: 2 digits + 5 uppercase letters + 4 digits + 1 letter + 1 alphanum + Z + 1 alphanum
_GSTIN_RE = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1})\b", re.IGNORECASE)
_GSTIN_LABELED_RE = re.compile(r"\bGST(?:IN)?(?:\s*NO\.?)?[\s:\-]*([A-Z0-9]{15})\b", re.IGNORECASE)
_LABEL_PREFIX_RE = re.compile(
    r"^(?:name|mob|mobile|ph|phone|tel|cell|call|m|t|e|email|mail|e-mail|web|website|w|url|"
    r"gst|gstin|gst\s*no|add|addr|address|off|office|head\s*office|branch)[\s.:\-]+",
    re.IGNORECASE,
)


def _fix_gstin_ocr(raw: str) -> str:
    """Fix common OCR confusions in labeled 15-char Indian GSTIN (digits vs letters)."""
    s = re.sub(r"[^A-Z0-9]", "", raw.upper())
    if len(s) != 15:
        return s
    to_digit = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8"}
    to_letter = {"0": "O", "1": "I", "5": "S", "8": "B"}
    chars = list(s)
    # Positions 0,1,7,8,9,10 must be digits
    for idx in (0, 1, 7, 8, 9, 10):
        if chars[idx] in to_digit:
            chars[idx] = to_digit[chars[idx]]
    # Position 12 is entity code (usually digit 1..9 when misread as I/L/O/S)
    if chars[12] in ("I", "L", "O", "S"):
        chars[12] = to_digit[chars[12]]
    # Positions 2..6 and 11 must be letters
    for idx in (2, 3, 4, 5, 6, 11):
        if chars[idx] in to_letter:
            chars[idx] = to_letter[chars[idx]]
    # Position 13 is always 'Z'
    if chars[13] in ("2", "7"):
        chars[13] = "Z"
    return "".join(chars)


def _clean_ocr_edge_noise(line: str) -> str:
    """Strip stray leading/trailing icon artifacts like 'I ', '| ', '• ', 'O ', 'Q '."""
    s = line.strip()
    s = re.sub(r"^[•·|I\]\[oOQ©®]\s+", "", s)
    s = re.sub(r"\s*[|•]+$", "", s)
    return s.strip()


def _format_single_phone(raw: str) -> str:
    """
    Format ONE phone number cleanly while NEVER dropping digits or eating the last digit
    into the country code.
    """
    s = raw.strip()
    if not s:
        return ""
    has_plus = s.startswith("+")
    digits = re.sub(r"\D", "", s)
    if not digits:
        return ""
    # Strip international exit prefix '00' -> treat as '+'
    if digits.startswith("00") and len(digits) >= 12:
        digits = digits[2:]
        has_plus = True
    # Indian mobile: 12 digits starting with 91 + [6-9] (country code kept separate from 10-digit mobile!)
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return f"+91 {digits[2:7]} {digits[7:]}"
    # Preserve Indian STD landlines (e.g. '079-26307402', '022 24123456', '0261-2345678') verbatim!
    if re.fullmatch(r"0\d{2,4}[\s\-]\d{6,8}", s):
        return _normalize_phone(s)
    # Indian mobile with trunk '0' (no STD separator): 11 digits starting with 0 + [6-9]
    if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        return f"+91 {digits[1:6]} {digits[6:]}"
    # Bare 10-digit Indian mobile starting with [6-9]
    if len(digits) == 10 and digits[0] in "6789":
        return f"+91 {digits[:5]} {digits[5:]}"
    # Preserve international numbers with full country code & all subscriber digits intact
    if has_plus and len(digits) >= 8:
        return f"+{digits}"
    return _normalize_phone(s)


def _format_phone_clean(raw: str) -> str:
    """
    Format single OR multiple phone numbers (comma/slash/semicolon/pipe separated)
    without ever merging digits across numbers or dropping any trailing digits.
    """
    s = (raw or "").strip()
    if not s:
        return ""
    parts = [p.strip() for p in re.split(r"[,;/|\n]+", s) if p.strip()]
    formatted: list[str] = []
    seen_digits: set[str] = set()
    for p in parts:
        fp = _format_single_phone(p)
        d = re.sub(r"\D", "", fp)
        if fp and len(d) >= 7 and d not in seen_digits:
            seen_digits.add(d)
            formatted.append(fp)
    return ", ".join(formatted)


def _looks_like_person_name(line: str) -> bool:
    """Reject bullets, punctuation noise, all-lowercase misreads ('eico • senet'), bank/QR labels, and slogans."""
    s = line.strip()
    if not s or any(ch in s for ch in "•·:/,\\;()[]{}="):
        return False
    words = s.split()
    if not (1 <= len(words) <= 4):
        return False
    if re.search(r"\d", s):
        return False
    # Reject all-lowercase lines (almost always misread Indic text or slogans like 'eico senet')
    if s == s.lower():
        return False
    # Reject garbled Latin OCR like 'c-IE.G util as eÄql.' (non-ASCII accented Latin chars or hyphenated garbage)
    if any(0x00C0 <= ord(ch) <= 0x024F for ch in s):
        return False
    if re.search(r"\b[a-z]-[A-Z]", s):
        return False
    # Every word in a Latin person name should be Title Case or ALL CAPS (or initial like 'R.')
    if all(w[0].isalpha() and ord(w[0]) < 128 for w in words):
        if any(w[0].islower() for w in words):
            return False
    # Reject known non-name card phrases
    low = s.lower()
    if any(bad in low for bad in ("scan", "donate", "follow", "insta", "instagram", "active live", "current account", "account", "ifsc", "bank", "first bank", "terms", "condition")):
        return False
    return True


def _extract_brand_from_domain(url_or_email: str) -> str:
    """If a card has www.vatoo.ai or sales@vatoo.ai, extract clean fallback brand hint."""
    if not url_or_email:
        return ""
    raw = url_or_email.lower()
    if "@" in raw:
        host = raw.split("@", 1)[1]
    else:
        host = re.sub(r"^https?://", "", raw).split("/", 1)[0]
    host = re.sub(r"^www\.", "", host)
    name = host.split(".", 1)[0]
    if name in ("gmail", "yahoo", "outlook", "hotmail", "icloud", "protonmail", "rediffmail"):
        return ""
    return name


def _is_garbage_line(line: str) -> bool:
    """Reject noisy OCR artifact lines (wood grain, logos, icons, borders, misread Indic glyphs)."""
    s = line.strip()
    if len(s) < 3:
        return True
    if any(ch in s for ch in "~=«»|[]{}%^*<>_`\\“”"):
        return True
    alpha_count = sum(1 for ch in s if ch.isalpha())
    if alpha_count < 3 or (alpha_count / float(len(s))) < 0.55:
        return True
    return False


def _strip_label_prefix(value: str) -> str:
    return _LABEL_PREFIX_RE.sub("", value.strip()).strip()


def get_openai_key() -> str:
    return (os.getenv("OPENAI_API_KEY") or config.OPENAI_API_KEY or "").strip()


def get_openai_model() -> str:
    return (os.getenv("OPENAI_MODEL") or config.OPENAI_MODEL or "gpt-4o-mini").strip()


def get_gemini_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or config.GEMINI_API_KEY or "").strip()


def get_gemini_model() -> str:
    return (os.getenv("GEMINI_MODEL") or config.GEMINI_MODEL or "gemini-2.5-flash").strip()


def is_gemini_configured() -> bool:
    key = get_gemini_key()
    return bool(key and len(key) >= 15)


def get_groq_key() -> str:
    return (os.getenv("GROQ_API_KEY") or config.GROQ_API_KEY or "").strip()


def get_groq_model() -> str:
    return (os.getenv("GROQ_MODEL") or config.GROQ_MODEL or "qwen/qwen3.8-27b").strip()


def is_groq_configured() -> bool:
    key = get_groq_key()
    return bool(key and key.startswith("gsk_"))
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_URL_RE = re.compile(r"(?:https?://)?(?:www\.)?[a-zA-Z0-9\-]+(?:\.[a-zA-Z0-9\-]+)+(?:/[^\s,;)]*)?", re.IGNORECASE)
_PHONE_RE = re.compile(
    r"(?:(?:\+|00)?91[\s\-]?)?[6-9]\d{4}[\s\-]?\d{5}"
    r"|(?:(?:\+|00)?91[\s\-]?)?[6-9]\d{1}[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{3}"
    r"|(?:(?:\+|00)?91[\s\-]?)?[6-9]\d{2}[\s\-]?\d{3}[\s\-]?\d{4}"
    r"|\+\d{1,3}[\s\-]?\(?\d{1,4}\)?[\s\-]?\d{3,5}[\s\-]?\d{3,5}"
    r"|\b0\d{2,4}[\s\-]\d{6,8}\b"
)

_SOCIAL_PATTERNS = {
    "linkedin": re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/[^\s,;)]+", re.IGNORECASE),
    "instagram": re.compile(r"(?:https?://)?(?:www\.)?instagram\.com/[^\s,;)]+", re.IGNORECASE),
    "facebook": re.compile(r"(?:https?://)?(?:www\.)?(?:facebook|fb)\.com/[^\s,;)]+", re.IGNORECASE),
    "twitter": re.compile(r"(?:https?://)?(?:www\.)?(?:twitter|x)\.com/[^\s,;)]+", re.IGNORECASE),
    "youtube": re.compile(r"(?:https?://)?(?:www\.)?youtube\.com/[^\s,;)]+", re.IGNORECASE),
    "whatsapp": re.compile(r"(?:https?://)?(?:wa\.me|api\.whatsapp\.com)/[^\s,;)]+", re.IGNORECASE),
}

_DESIGNATION_KEYWORDS = [
    "ceo", "cto", "cfo", "coo", "founder", "co-founder", "director", "managing director",
    "partner", "proprietor", "owner", "president", "vice president", "vp", "manager",
    "general manager", "sales manager", "marketing manager", "head", "lead", "executive",
    "engineer", "developer", "architect", "consultant", "advisor", "advocate", "ca",
    "chartered accountant", "doctor", "dr.", "professor", "analyst", "officer", "agent",
    "distributor", "dealer", "trader", "manufacturer", "exporter", "importer",
    "સંચાલક", "માલિક", "મેનેજર", "ડિરેક્ટર",
    "निदेशक", "प्रबंधक", "मालिक", "संस्थापक",
]

_INDUSTRY_KEYWORDS: dict[str, list[str]] = {
    "Non-Profit & Charitable": ["foundation", "charitable", "trust", "ngo", "gaushala", "seva", "welfare", "charity", "sanstha"],
    "Information Technology": ["software", "tech", "solutions", "digital", "web", "app", "cloud", "ai", "data", "cyber", "infotech"],
    "Manufacturing & Industrial": ["manufacturing", "manufacturer", "exporter", "industries", "engineering", "machinery", "compressor", "compressors", "refrigeration", "hvac", "steel", "plastic", "packaging", "industrial", "fabrication", "hardware", "tools"],
    "Textiles & Apparel": ["textile", "garment", "saree", "fabric", "fashion", "apparel", "cotton", "silk", "weaving", "embroidery", "handloom"],
    "Real Estate & Construction": ["real estate", "builder", "developer", "construction", "infra", "architect", "interior", "property", "housing", "realtor"],
    "Healthcare & Pharma": ["pharma", "hospital", "clinic", "medical", "healthcare", "diagnostic", "dental", "ayurved", "medicine", "doctor"],
    "Chemicals & Pharmaceuticals": ["chemical", "dyes", "pigment", "polymer", "agro", "solvent", "resin"],
    "Jewelry & Diamonds": ["diamond", "jewel", "gold", "silver", "gems", "ornament", "bullion"],
    "Food & Hospitality": ["food", "restaurant", "hotel", "catering", "bakery", "spices", "dairy", "beverage", "resort", "cafe"],
    "Logistics & Transport": ["logistics", "transport", "cargo", "freight", "shipping", "courier", "supply chain", "clearing"],
    "Education & Training": ["education", "school", "college", "institute", "academy", "training", "coaching", "university"],
    "Legal & Consulting": ["advocate", "law", "legal", "consulting", "consultancy", "advisory", "attorney"],
    "Automotive": ["auto", "motor", "car", "tyre", "spare parts", "garage", "vehicles"],
    "Energy & Solar": ["solar", "power", "energy", "electrical", "electronics", "battery", "renewable"],
    "Agriculture": ["agro", "agri", "seeds", "fertilizer", "farm", "nursery", "irrigation"],
    "Finance & Accounting": ["finance", "investment", "insurance", "chartered accountant", "tax", "audit", "wealth", "capital", "loan", "gst"],
}

_ADDRESS_STRONG_RE = re.compile(
    r"\b("
    r"road|rd\.?|street|st\.?|floor|flr\.?|complex|plaza|tower|building|bldg\.?|"
    r"opp\.?|opposite|near|nr\.?|behind|b/h|sector|phase|plot|shop|office|suite|flat|"
    r"nagar|society|soc\.?|estate|gidc|midc|circle|chowk|marg|lane|avenue|ave\.?|"
    r"highway|hwy|pincode|pin\s*code|dist\.?|tal\.?|taluka|po\s*box|chamber|chambers|"
    r"arcade|mall|park|house|bhavan|villa|residency|heights|square|junction|"
    r"works?|factory|plant|branch|head\s*office|regd\.?\s*office|corp\.?\s*office|"
    r"mie|part\s*[-–]?\s*[a-z]|garden|colony|vihar|marg|enclave|bazar|bazaar|mandi"
    r")\b",
    re.IGNORECASE,
)

_ADDRESS_CITY_STATE_RE = re.compile(
    r"\b("
    r"gujarat|maharashtra|haryana|punjab|rajasthan|uttar\s*pradesh|madhya\s*pradesh|"
    r"delhi|new\s*delhi|mumbai|ahmedabad|surat|vadodara|rajkot|gandhinagar|"
    r"bhavnagar|jamnagar|anand|bharuch|navsari|vapi|mehsana|bengaluru|bangalore|"
    r"hyderabad|chennai|pune|kolkata|jaipur|indore|noida|gurgaon|gurugram|"
    r"bahadurgarh|faridabad|ghaziabad|ludhiana|chandigarh|coimbatore|india"
    r")\b",
    re.IGNORECASE,
)

_LABELED_ADDRESS_RE = re.compile(
    r"^(?:[A-Za-z]{2,15}\s+)?(?:work|works|factory|plant|office|off\.?|branch|head\s*office|"
    r"regd\.?\s*office|corp\.?\s*office|add|addr|address|showroom|godown|unit)\s*[:\-]\s*(.+)",
    re.IGNORECASE,
)

_BUSINESS_DESC_RE = re.compile(
    r"\b(?:manufacturer|exporter|importer|supplier|suppliers|wholesaler|retailer|dealers?\s+in|"
    r"deals?\s+in|specialist\s+in|all\s+kinds\s+of|since\s+\d{4}|iso\s+\d+|certified|"
    r"turn\s+conversations|all\s+types\s+of)\b",
    re.IGNORECASE,
)

_DESIGNATION_RE = re.compile(
    r"\b("
    + "|".join(re.escape(k) for k in sorted(_DESIGNATION_KEYWORDS, key=len, reverse=True))
    + r")\b",
    re.IGNORECASE,
)

_PHONE_LINE_RE = re.compile(
    r"(?:\b(?:mob|mobile|tel|phone|ph|cell|call|whatsapp|fax|office\s*no)\b|\+91|\b[6-9]\d{4}[\s\-]?\d{5}\b)",
    re.IGNORECASE,
)

_PINCODE_RE = re.compile(r"\b[1-9]\d{5}\b")


def is_openai_configured() -> bool:
    key = get_openai_key()
    return bool(key and (key.startswith(("sk-", "sess-")) or len(key) > 15))


def empty_extraction(engine: str = "none", notes: str = "") -> dict[str, Any]:
    return {
        "person_name": "",
        "designation": "",
        "company_name": "",
        "mobile_number": "",
        "alternate_phone": "",
        "email": "",
        "website": "",
        "complete_address": "",
        "industry": "",
        "gstin": "",
        "social_links": {
            "linkedin": "",
            "instagram": "",
            "facebook": "",
            "twitter": "",
            "whatsapp": "",
            "youtube": "",
        },
        "raw_ocr_front": "",
        "raw_ocr_back": "",
        "detected_languages": [],
        "extraction_engine": engine,
        "confidence_notes": notes,
        "scan_date": date.today().isoformat(),
    }


def _normalize_social(raw: Any) -> dict[str, str]:
    base = {
        "linkedin": "",
        "instagram": "",
        "facebook": "",
        "twitter": "",
        "whatsapp": "",
        "youtube": "",
    }
    if isinstance(raw, dict):
        for k in base:
            val = raw.get(k)
            if isinstance(val, str):
                base[k] = val.strip()
    return base


def _normalize_phone(raw: str) -> str:
    cleaned = re.sub(r"[^\d+\-\s()]", "", raw).strip()
    return re.sub(r"\s{2,}", " ", cleaned)


def extract_with_groq(
    front_bytes: Optional[bytes],
    back_bytes: Optional[bytes],
    ocr_front: str = "",
    ocr_back: str = "",
) -> dict[str, Any]:
    """
    Use Groq Vision API (free tier at console.groq.com/keys) with Llama 4 Vision models
    via OpenAI-compatible REST endpoint using httpx (zero extra SDK installs).
    """
    import httpx

    api_key = get_groq_key()
    model = get_groq_model()
    url = "https://api.groq.com/openai/v1/chat/completions"

    system_prompt = (
        "You are SmartCard AI, an expert multilingual visiting/business card OCR and structured data extractor. "
        "Accurately read text in English, Gujarati (ગુજરાતી), and Hindi (हिन्दी) — including mixed-script Indian cards, "
        "rotated/sideways cards, colored designs, logos, and QR footers. "
        "Inspect BOTH front and back images (if both are provided) and combine all unique information. "
        "If there are multiple addresses (e.g., Work / Factory / Head Office / Delhi Office), include ALL of them joined with ' | '. "
        "If there is NO postal address printed on the card, return an empty string \"\" for \"complete_address\". "
        "NEVER put phone numbers, emails, websites, bank details, QR donation slogans, GSTIN, or taglines inside \"complete_address\" or \"person_name\". "
        "For business taglines like 'Manufacturer & Exporter of ...' or 'ISO 9001:2015 Certified', do NOT put them in \"designation\". "
        "Infer \"industry\" concisely from the company name, services, and products (not from bank/payment footer details). "
        "CRITICAL SCRIPT RULE: Read Gujarati (ગુજરાતી) and Hindi (हिन्दी) characters carefully and faithfully! "
        "Keep Gujarati/Hindi company names, person names, and addresses in their exact original Unicode script (do NOT loosely guess or mistransliterate into English words). "
        "ICON & LOGO RECOGNITION RULE: Visiting cards use small icons/logos (often inside colored circles) instead of text labels! "
        "Carefully detect Phone/Call icons, WhatsApp icons, Mail/Envelope icons, and Globe/Website icons and extract the exact value beside each icon. "
        "If a number sits next to a WhatsApp icon, also save it in \"social_links.whatsapp\". "
        "PHONE NUMBER CRITICAL RULE: NEVER count the country code (+91, 91, +1, +44, +971, etc.) as part of the 10-digit subscriber number, "
        "and NEVER drop the last digit of ANY phone number! Verify every single digit carefully. "
        "Extract EVERY phone number printed anywhere on the card (1, 2, 3, or more): put the FIRST number in \"mobile_number\" "
        "and ALL remaining numbers comma-separated in \"alternate_phone\". "
        "Format +91 mobile numbers as '+91 XXXXX XXXXX'. "
        "If a person's name is absent (e.g., shop/charity card), return \"\" for \"person_name\". "
        "Return ONLY a valid JSON object with these exact keys:\n"
        "{\n"
        '  "person_name": "", "designation": "", "company_name": "", "mobile_number": "", '
        '  "alternate_phone": "", "email": "", "website": "", "complete_address": "", '
        '  "industry": "", "gstin": "", '
        '  "social_links": {"linkedin": "", "instagram": "", "facebook": "", "twitter": "", "whatsapp": "", "youtube": ""}, '
        '  "raw_ocr_front": "", "raw_ocr_back": "", "detected_languages": ["English"], "confidence_notes": ""\n'
        "}\n"
        "Use empty strings for missing fields. Never invent details."
    )

    user_content: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": (
                "Extract all visiting card details from the provided card side(s)."
                + (f"\nSupplemental OCR (Front):\n{ocr_front}" if ocr_front else "")
                + (f"\nSupplemental OCR (Back):\n{ocr_back}" if ocr_back else "")
            ),
        }
    ]
    if front_bytes:
        user_content.append({"type": "text", "text": "FRONT SIDE IMAGE:"})
        user_content.append({"type": "image_url", "image_url": {"url": image_bytes_to_data_url(front_bytes)}})
    if back_bytes:
        user_content.append({"type": "text", "text": "BACK SIDE IMAGE:"})
        user_content.append({"type": "image_url", "image_url": {"url": image_bytes_to_data_url(back_bytes)}})

    payload = {
        "model": model,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
    }

    with httpx.Client(timeout=45.0) as client:
        resp = client.post(
            url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Groq API HTTP {resp.status_code}: {resp.text[:300]}")
        data = resp.json()

    text_out = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "{}"
    text_out = text_out.strip()
    if text_out.startswith("```"):
        text_out = re.sub(r"^```(?:json)?\s*|\s*```$", "", text_out, flags=re.DOTALL).strip()

    parsed = json.loads(text_out)
    langs = parsed.get("detected_languages")
    if not isinstance(langs, list):
        langs = []
    langs = [str(l).strip() for l in langs if str(l).strip()]

    return {
        "person_name": str(parsed.get("person_name") or "").strip(),
        "designation": str(parsed.get("designation") or "").strip(),
        "company_name": str(parsed.get("company_name") or "").strip(),
        "mobile_number": _format_phone_clean(str(parsed.get("mobile_number") or "")),
        "alternate_phone": _format_phone_clean(str(parsed.get("alternate_phone") or "")),
        "email": str(parsed.get("email") or "").strip().lower(),
        "website": str(parsed.get("website") or "").strip(),
        "complete_address": str(parsed.get("complete_address") or "").strip(),
        "industry": str(parsed.get("industry") or "").strip(),
        "gstin": str(parsed.get("gstin") or "").strip().upper(),
        "social_links": _normalize_social(parsed.get("social_links")),
        "raw_ocr_front": str(parsed.get("raw_ocr_front") or ocr_front or "").strip(),
        "raw_ocr_back": str(parsed.get("raw_ocr_back") or ocr_back or "").strip(),
        "detected_languages": langs or detect_scripts_in_text(f"{ocr_front}\n{ocr_back}"),
        "extraction_engine": f"groq:{model}",
        "confidence_notes": str(parsed.get("confidence_notes") or "Extracted with Groq Vision AI.").strip(),
        "scan_date": date.today().isoformat(),
    }


def extract_with_gemini(
    front_bytes: Optional[bytes],
    back_bytes: Optional[bytes],
    ocr_front: str = "",
    ocr_back: str = "",
) -> dict[str, Any]:
    """
    Use Google Gemini Vision REST API (free tier available at aistudio.google.com/apikey)
    to accurately read front & back visiting cards in English, Gujarati, and Hindi.
    Uses httpx directly — zero extra SDK installs required.
    """
    import base64
    import httpx

    api_key = get_gemini_key()
    model = get_gemini_model()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    prompt = (
        "You are SmartCard AI, an expert multilingual visiting/business card OCR and structured data extractor. "
        "Accurately read text in English, Gujarati (ગુજરાતી), and Hindi (हिन्दी) — including mixed-script Indian cards, "
        "rotated/sideways cards, colored designs, logos, and QR footers. "
        "Inspect BOTH front and back images (if both are provided) and combine all unique information. "
        "If there are multiple addresses (e.g., Work / Factory / Head Office / Delhi Office), include ALL of them joined with ' | '. "
        "If there is NO postal address printed on the card, return an empty string \"\" for \"complete_address\". "
        "NEVER put phone numbers, emails, websites, bank details, QR donation slogans, GSTIN, or taglines inside \"complete_address\" or \"person_name\". "
        "For business taglines like 'Manufacturer & Exporter of ...' or 'ISO 9001:2015 Certified', do NOT put them in \"designation\". "
        "Infer \"industry\" concisely from the company name, services, and products (not from bank/payment footer details). "
        "Return Indian GSTIN (15-character alphanumeric) carefully, and format +91 mobile numbers as '+91 XXXXX XXXXX'. "
        "If a person's name is absent (e.g., charity/organization card), return \"\" for \"person_name\". "
        "If text is in Gujarati or Hindi, preserve the clean native script (or include English if printed alongside). "
        "Return ONLY a valid JSON object with these exact keys:\n"
        "{\n"
        '  "person_name": "",\n'
        '  "designation": "",\n'
        '  "company_name": "",\n'
        '  "mobile_number": "",\n'
        '  "alternate_phone": "",\n'
        '  "email": "",\n'
        '  "website": "",\n'
        '  "complete_address": "",\n'
        '  "industry": "",\n'
        '  "gstin": "",\n'
        '  "social_links": {\n'
        '    "linkedin": "",\n'
        '    "instagram": "",\n'
        '    "facebook": "",\n'
        '    "twitter": "",\n'
        '    "whatsapp": "",\n'
        '    "youtube": ""\n'
        "  },\n"
        '  "raw_ocr_front": "",\n'
        '  "raw_ocr_back": "",\n'
        '  "detected_languages": ["English"],\n'
        '  "confidence_notes": ""\n'
        "}\n"
        "Use empty strings for fields not present on the card. Never invent contact details."
    )

    parts: list[dict[str, Any]] = [{"text": prompt}]
    if ocr_front:
        parts.append({"text": f"Supplemental OCR (Front):\n{ocr_front}"})
    if ocr_back:
        parts.append({"text": f"Supplemental OCR (Back):\n{ocr_back}"})
    if front_bytes:
        parts.append({"text": "FRONT SIDE IMAGE:"})
        parts.append({
            "inline_data": {
                "mime_type": "image/jpeg",
                "data": base64.b64encode(front_bytes).decode("ascii"),
            }
        })
    if back_bytes:
        parts.append({"text": "BACK SIDE IMAGE:"})
        parts.append({
            "inline_data": {
                "mime_type": "image/jpeg",
                "data": base64.b64encode(back_bytes).decode("ascii"),
            }
        })

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }

    with httpx.Client(timeout=45.0) as client:
        resp = client.post(url, params={"key": api_key}, json=payload)
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini API HTTP {resp.status_code}: {resp.text[:300]}")
        data = resp.json()

    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini API returned no candidates.")
    text_out = ""
    for part in (candidates[0].get("content") or {}).get("parts") or []:
        if "text" in part:
            text_out += part["text"]
    text_out = text_out.strip()
    if text_out.startswith("```"):
        text_out = re.sub(r"^```(?:json)?\s*|\s*```$", "", text_out, flags=re.DOTALL).strip()

    parsed = json.loads(text_out or "{}")
    langs = parsed.get("detected_languages")
    if not isinstance(langs, list):
        langs = []
    langs = [str(l).strip() for l in langs if str(l).strip()]

    return {
        "person_name": str(parsed.get("person_name") or "").strip(),
        "designation": str(parsed.get("designation") or "").strip(),
        "company_name": str(parsed.get("company_name") or "").strip(),
        "mobile_number": _format_phone_clean(str(parsed.get("mobile_number") or "")),
        "alternate_phone": _format_phone_clean(str(parsed.get("alternate_phone") or "")),
        "email": str(parsed.get("email") or "").strip().lower(),
        "website": str(parsed.get("website") or "").strip(),
        "complete_address": str(parsed.get("complete_address") or "").strip(),
        "industry": str(parsed.get("industry") or "").strip(),
        "gstin": str(parsed.get("gstin") or "").strip().upper(),
        "social_links": _normalize_social(parsed.get("social_links")),
        "raw_ocr_front": str(parsed.get("raw_ocr_front") or ocr_front or "").strip(),
        "raw_ocr_back": str(parsed.get("raw_ocr_back") or ocr_back or "").strip(),
        "detected_languages": langs or detect_scripts_in_text(f"{ocr_front}\n{ocr_back}"),
        "extraction_engine": f"gemini:{model}",
        "confidence_notes": str(parsed.get("confidence_notes") or "Extracted with Google Gemini Vision AI.").strip(),
        "scan_date": date.today().isoformat(),
    }


def extract_with_openai(
    front_bytes: Optional[bytes],
    back_bytes: Optional[bytes],
    ocr_front: str = "",
    ocr_back: str = "",
) -> dict[str, Any]:
    """Use OpenAI Vision API to read front & back card images and return structured JSON."""
    from openai import OpenAI

    client = OpenAI(api_key=get_openai_key())

    system_prompt = (
        "You are SmartCard AI, an expert multilingual business/visiting card OCR and structured data extractor. "
        "You accurately read text in English, Gujarati (ગુજરાતી), and Hindi (हिन्दी) — including mixed-script Indian business cards. "
        "Carefully inspect BOTH the front side and back side images (if both are provided) and combine all information. "
        "For names, companies, and addresses written in Gujarati or Hindi, preserve the accurate reading or provide clean English transliteration "
        "when clearly shown alongside English; if only Gujarati/Hindi is present, keep the exact native script cleanly. "
        "Extract Indian GSTIN (15-character alphanumeric) carefully. "
        "Infer the business 'industry' concisely from the company name, services, tagline, or back-side product list. "
        "STRICT RULE: If a physical postal address is NOT printed on the card, return an empty string \"\" for \"complete_address\". "
        "NEVER put phone numbers, emails, websites, social links, GSTIN, designations, company names, or taglines inside \"complete_address\". "
        "Return ONLY a valid JSON object with these exact keys:\n"
        "{\n"
        '  "person_name": "",\n'
        '  "designation": "",\n'
        '  "company_name": "",\n'
        '  "mobile_number": "",\n'
        '  "alternate_phone": "",\n'
        '  "email": "",\n'
        '  "website": "",\n'
        '  "complete_address": "",\n'
        '  "industry": "",\n'
        '  "gstin": "",\n'
        '  "social_links": {\n'
        '    "linkedin": "",\n'
        '    "instagram": "",\n'
        '    "facebook": "",\n'
        '    "twitter": "",\n'
        '    "whatsapp": "",\n'
        '    "youtube": ""\n'
        "  },\n"
        '  "raw_ocr_front": "",\n'
        '  "raw_ocr_back": "",\n'
        '  "detected_languages": ["English"],\n'
        '  "confidence_notes": ""\n'
        "}\n"
        "Use empty strings for fields not found on the card. Do not invent contact details."
    )

    user_content: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": (
                "Extract all visiting card details from the provided card side(s). "
                + (f"\nSupplemental OCR (Front):\n{ocr_front}" if ocr_front else "")
                + (f"\nSupplemental OCR (Back):\n{ocr_back}" if ocr_back else "")
            ),
        }
    ]

    if front_bytes:
        user_content.append({"type": "text", "text": "FRONT SIDE IMAGE:"})
        user_content.append({
            "type": "image_url",
            "image_url": {"url": image_bytes_to_data_url(front_bytes), "detail": "high"},
        })

    if back_bytes:
        user_content.append({"type": "text", "text": "BACK SIDE IMAGE:"})
        user_content.append({
            "type": "image_url",
            "image_url": {"url": image_bytes_to_data_url(back_bytes), "detail": "high"},
        })

    response = client.chat.completions.create(
        model=get_openai_model(),
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
    )

    raw_json = response.choices[0].message.content or "{}"
    parsed = json.loads(raw_json)

    langs = parsed.get("detected_languages")
    if not isinstance(langs, list):
        langs = []
    langs = [str(l).strip() for l in langs if str(l).strip()]

    return {
        "person_name": str(parsed.get("person_name") or "").strip(),
        "designation": str(parsed.get("designation") or "").strip(),
        "company_name": str(parsed.get("company_name") or "").strip(),
        "mobile_number": _normalize_phone(str(parsed.get("mobile_number") or "")),
        "alternate_phone": _normalize_phone(str(parsed.get("alternate_phone") or "")),
        "email": str(parsed.get("email") or "").strip().lower(),
        "website": str(parsed.get("website") or "").strip(),
        "complete_address": str(parsed.get("complete_address") or "").strip(),
        "industry": str(parsed.get("industry") or "").strip(),
        "gstin": str(parsed.get("gstin") or "").strip().upper(),
        "social_links": _normalize_social(parsed.get("social_links")),
        "raw_ocr_front": str(parsed.get("raw_ocr_front") or ocr_front or "").strip(),
        "raw_ocr_back": str(parsed.get("raw_ocr_back") or ocr_back or "").strip(),
        "detected_languages": langs or detect_scripts_in_text(f"{ocr_front}\n{ocr_back}"),
        "extraction_engine": f"openai:{get_openai_model()}",
        "confidence_notes": str(parsed.get("confidence_notes") or "").strip(),
        "scan_date": date.today().isoformat(),
    }


def _repair_ocr_url_email(text: str) -> str:
    """Fix common OCR typos in URLs and emails before regex extraction."""
    s = text
    s = re.sub(r"\s*@\s*", "@", s)
    # Fix broken 'www.' prefixes like 'vwvw.', 'mvw.', 'wvvv.', 'ww.'
    s = re.sub(r"\b(?:vwvw|wvvv|mvw|wwv|vvww)\.", "www.", s, flags=re.IGNORECASE)
    # Fix '.corn' -> '.com' and common gmail misreads
    s = re.sub(r"\.corn\b", ".com", s, flags=re.IGNORECASE)
    s = re.sub(r"@gmai[1lI]\.com\b", "@gmail.com", s, flags=re.IGNORECASE)
    s = re.sub(r"@gmali\.com\b", "@gmail.com", s, flags=re.IGNORECASE)
    return s


def _compute_confidence(result: dict[str, Any]) -> tuple[int, str]:
    """Compute a simple 0..100 extraction confidence score for the saved card."""
    score = 0
    if result.get("person_name"):
        score += 20
    if result.get("designation"):
        score += 10
    if result.get("company_name"):
        score += 20
    if result.get("mobile_number"):
        score += 20
    if result.get("email"):
        score += 15
    if result.get("website"):
        score += 10
    if result.get("complete_address"):
        score += 5
    score = min(100, score)
    if score >= 75:
        return score, "High confidence"
    if score >= 45:
        return score, "Good extraction"
    return score, "Review recommended"


def parse_card_text_heuristic(front_text: str, back_text: str = "", engine: str = "heuristic") -> dict[str, Any]:
    """
    Rule-based + regex parser for visiting card OCR text.
    Works offline and supports English, Gujarati, and Hindi cues.
    """
    combined = "\n".join(p for p in [front_text.strip(), back_text.strip()] if p).strip()
    if not combined:
        return empty_extraction(engine=engine, notes="No text available to parse.")

    # Repair common OCR glitches inside URLs and emails before parsing
    combined = _repair_ocr_url_email(combined)
    lines = [ln.strip() for ln in combined.splitlines() if ln.strip()]
    result = empty_extraction(engine=engine)
    result["raw_ocr_front"] = front_text.strip()
    result["raw_ocr_back"] = back_text.strip()
    result["detected_languages"] = detect_scripts_in_text(combined)

    # GSTIN (check labeled GSTIN first so OCR confusions like I->1 are corrected)
    labeled_gst = _GSTIN_LABELED_RE.search(combined)
    if labeled_gst:
        fixed = _fix_gstin_ocr(labeled_gst.group(1))
        result["gstin"] = fixed if _GSTIN_RE.fullmatch(fixed) else labeled_gst.group(1).upper()
    else:
        gst_match = _GSTIN_RE.search(combined)
        if gst_match:
            result["gstin"] = gst_match.group(1).upper()

    # Email
    emails = _EMAIL_RE.findall(combined)
    if emails:
        result["email"] = emails[0].lower()

    # Social links
    social = result["social_links"]
    for platform, pat in _SOCIAL_PATTERNS.items():
        m = pat.search(combined)
        if m:
            url = m.group(0).rstrip(".,;")
            if not url.startswith("http"):
                url = "https://" + url
            social[platform] = url

    # Website (exclude emails and social URLs)
    for m in _URL_RE.finditer(combined):
        candidate = m.group(0).rstrip(".,;")
        low = candidate.lower()
        if "@" in candidate:
            continue
        if any(s in low for s in ("linkedin.com", "instagram.com", "facebook.com", "fb.com", "twitter.com", "x.com", "youtube.com", "wa.me", "whatsapp.com")):
            continue
        if "." not in candidate or candidate.replace(".", "").isdigit():
            continue
        # Avoid matching abbreviations like "Pvt. Ltd"
        tld = low.rsplit(".", 1)[-1].split("/")[0]
        if tld in ("com", "in", "org", "net", "co", "io", "ai", "biz", "info", "tech", "store", "shop", "app", "uk", "us"):
            result["website"] = candidate if candidate.startswith("http") else f"https://{candidate}"
            break

    # Phone numbers (keep ALL digits, preserve country code separately, save ALL multiple numbers!)
    phones: list[str] = []
    seen_phone_digits: set[str] = set()
    for m in _PHONE_RE.finditer(combined):
        raw_p = _format_single_phone(m.group(0))
        digits = re.sub(r"\D", "", raw_p)
        if 8 <= len(digits) <= 15 and digits not in seen_phone_digits:
            seen_phone_digits.add(digits)
            phones.append(raw_p)
    if phones:
        result["mobile_number"] = phones[0]
    if len(phones) > 1:
        result["alternate_phone"] = ", ".join(phones[1:])

    # Bank payment line check: extract crisp 'AC Name : <Official Company Name>' if present (handles OCR 'AC Nar-ne')
    ac_name_match = re.search(r"\bA/?C\s*Na(?:m|r[\-]?n)e\s*[:\-]\s*([^\n\r]+)", combined, re.IGNORECASE)
    official_company_name = ac_name_match.group(1).strip() if ac_name_match else ""

    # Classify remaining lines (note: 'center'/'centre' removed so addresses like 'Rescue Center' stay addresses!)
    company_cues = (
        "pvt", "ltd", "llp", "inc", "corp", "enterprise", "enterprises", "industries",
        "solutions", "services", "traders", "exports", "group", "associates", "tech",
        "infotech", "agency", "studio", "works", "co.", "foundation", "charitable",
        "trust", "gaushala", "ngo", "hospital", "clinic", "pharma", "compressor",
        "refrigeration", "co",
    )
    _BANK_LINE_RE = re.compile(r"\b(?:a/?c\s*name|a/?c\s*no|ifsc\s*code|ifsc|bank\s*:|current\s*account|savings\s*account|scan\s*&?\s*donate|follow\s+insta|active\s+live|80g\s*:)\b", re.IGNORECASE)
    used_lines: set[int] = set()
    address_lines: list[str] = []
    designation_idx: Optional[int] = None

    for idx, line in enumerate(lines):
        if _is_garbage_line(line) and not result["gstin"] and not _PHONE_LINE_RE.search(line) and not _LABELED_ADDRESS_RE.match(line) and not _ADDRESS_STRONG_RE.search(line):
            used_lines.add(idx)
            continue
        low = line.lower()
        digit_count = sum(ch.isdigit() for ch in line)

        # Skip bank/donation/QR/registration footer lines so they never pollute Name or Address
        if _BANK_LINE_RE.search(line):
            used_lines.add(idx)
            continue

        # Skip lines belonging strictly to GSTIN, email, URL/social, or phone numbers
        if result["gstin"] and result["gstin"].lower() in low:
            used_lines.add(idx)
            continue
        if result["email"] and result["email"] in low:
            used_lines.add(idx)
            continue
        if "www." in low or "http://" in low or "https://" in low or "@" in line:
            used_lines.add(idx)
            continue
        is_phone_line = bool(_PHONE_LINE_RE.search(line)) or (digit_count >= 9 and not _ADDRESS_STRONG_RE.search(line))
        if is_phone_line:
            used_lines.add(idx)
            continue

        cleaned_for_check = _clean_ocr_edge_noise(line)
        is_company_like = any(re.search(rf"\b{re.escape(cue.rstrip('.'))}\b", low) for cue in company_cues)
        has_strong_addr = bool(_ADDRESS_STRONG_RE.search(cleaned_for_check))
        has_city_state = bool(_ADDRESS_CITY_STATE_RE.search(cleaned_for_check))
        has_pin = bool(_PINCODE_RE.search(cleaned_for_check)) and digit_count <= 8

        # Strict address classification: catches BOTH labeled addresses ('Work : ...', 'Delhi Office : ...')
        # and unlabeled postal address lines, while never capturing phones/URLs/emails/company lines!
        is_labeled_addr = bool(_LABELED_ADDRESS_RE.match(cleaned_for_check))
        is_address_line = is_labeled_addr or (
            (has_pin and (has_strong_addr or has_city_state or "," in cleaned_for_check))
            or (has_strong_addr and not is_company_like and len(cleaned_for_check) >= 12)
            or (has_city_state and not is_company_like and ("," in cleaned_for_check or has_strong_addr or has_pin))
        )

        if is_address_line:
            # Keep meaningful location label like 'Work :' or 'Delhi Office :' when multiple addresses exist
            addr_val = cleaned_for_check if is_labeled_addr else _strip_label_prefix(cleaned_for_check)
            if addr_val and addr_val not in address_lines:
                address_lines.append(addr_val)
            used_lines.add(idx)
            # Universal address continuation: if a line ends with ',', attach the next clean non-contact line
            if addr_val.endswith(",") and idx + 1 < len(lines):
                nxt = _clean_ocr_edge_noise(lines[idx + 1])
                nxt_low = nxt.lower()
                if (
                    nxt
                    and not _PHONE_LINE_RE.search(nxt)
                    and "@" not in nxt
                    and "www." not in nxt_low
                    and "http" not in nxt_low
                    and not _BANK_LINE_RE.search(nxt)
                    and not _is_garbage_line(nxt)
                    and not any(re.search(rf"\b{re.escape(cue.rstrip('.'))}\b", nxt_low) for cue in company_cues)
                ):
                    if nxt not in address_lines:
                        address_lines.append(nxt)
                    used_lines.add(idx + 1)
            continue

        # Skip business taglines ('Manufacturer & Exporter of ...', 'ISO 9001:2015 Certified', 'Since 1981')
        # so they are NEVER put in Designation or Person Name!
        if _BUSINESS_DESC_RE.search(cleaned_for_check):
            # If the line ends with (Prop.) or similar real designation, still allow it below
            if not re.search(r"\(\s*(?:prop|partner|dir|md|ceo)\.?\s*\)", cleaned_for_check, re.IGNORECASE):
                used_lines.add(idx)
                continue

        # Detect inline designation in parentheses like 'TUSHAR GUPTA (Prop.)'
        paren_desig = re.search(r"^([A-Za-z][A-Za-z\s.]{2,35}?)\s*\(\s*(prop\.?|proprietor|partner|director|md|ceo|founder)\s*\)\s*$", cleaned_for_check, re.IGNORECASE)
        if paren_desig:
            if not result["person_name"]:
                result["person_name"] = paren_desig.group(1).strip()
            if not result["designation"]:
                raw_d = paren_desig.group(2).strip().rstrip(".")
                d_map = {"prop": "Proprietor", "md": "Managing Director", "ceo": "CEO", "dir": "Director"}
                result["designation"] = d_map.get(raw_d.lower(), raw_d.title())
            used_lines.add(idx)
            continue

        if not result["designation"] and not is_company_like and _DESIGNATION_RE.search(cleaned_for_check) and len(cleaned_for_check) <= 45:
            result["designation"] = cleaned_for_check
            designation_idx = idx
            used_lines.add(idx)
            continue

    if address_lines:
        # If there are multiple labeled addresses (e.g. 'Work : ...' and 'Delhi Office : ...'), join with ' | '
        has_multiple_labeled = sum(1 for a in address_lines if _LABELED_ADDRESS_RE.match(a)) >= 2
        if has_multiple_labeled:
            joined_addr = " | ".join(a.strip(" ,") for a in address_lines)
        else:
            joined_addr = " ".join(a if a.endswith(",") else a for a in address_lines)
            joined_addr = re.sub(r",\s*,+", ", ", joined_addr)
        result["complete_address"] = joined_addr.strip(" ,|")

    # Remaining candidate lines for person name & company name (cleaned of leading bullet/icon noise)
    leftover_indexed = [
        (i, _clean_ocr_edge_noise(ln)) for i, ln in enumerate(lines)
        if i not in used_lines
        and not _is_garbage_line(_clean_ocr_edge_noise(ln))
        and not re.fullmatch(r"[\d\s+\-(),./:]+", ln)
        and "www." not in ln.lower()
        and "http" not in ln.lower()
    ]

    # Identify company anchor line and merge adjacent ALL-CAPS / organization lines so company name never breaks!
    company_indices: list[int] = []
    anchor_pos: Optional[int] = None
    for pos, (i, ln) in enumerate(leftover_indexed):
        # Skip product list lines (e.g. 'Mineral & POE Compressor Oil Separators, Suction Accumulators Etc.')
        if "," in ln or "etc." in ln.lower() or len(ln.split()) > 6:
            continue
        if any(re.search(rf"\b{re.escape(cue.rstrip('.'))}\b", ln.lower()) for cue in company_cues):
            anchor_pos = pos
            break

    if anchor_pos is not None:
        company_indices.append(anchor_pos)
        anchor_i, anchor_ln = leftover_indexed[anchor_pos]
        anchor_is_upper = anchor_ln == anchor_ln.upper()
        # Look immediately BEFORE anchor (e.g. 'HARIKRUSHNA' above 'GAUSHALA')
        cur_i = anchor_i
        for pos in range(anchor_pos - 1, -1, -1):
            prev_i, prev_ln = leftover_indexed[pos]
            if cur_i - prev_i > 1:
                break
            if designation_idx is not None and prev_i >= designation_idx - 1:
                break
            prev_is_upper = prev_ln == prev_ln.upper() and any(c.isalpha() for c in prev_ln)
            prev_has_cue = any(re.search(rf"\b{re.escape(cue.rstrip('.'))}\b", prev_ln.lower()) for cue in company_cues)
            if (prev_is_upper and anchor_is_upper and len(prev_ln.split()) <= 3) or prev_has_cue:
                company_indices.insert(0, pos)
                cur_i = prev_i
            else:
                break
        # Look immediately AFTER anchor (e.g. 'CHARITABLE FOUNDATION' below 'GAUSHALA')
        cur_i = anchor_i
        for pos in range(anchor_pos + 1, len(leftover_indexed)):
            next_i, next_ln = leftover_indexed[pos]
            if next_i - cur_i > 1:
                break
            if designation_idx is not None and next_i <= designation_idx and next_i == designation_idx - 1:
                break
            next_is_upper = next_ln == next_ln.upper() and any(c.isalpha() for c in next_ln)
            next_has_cue = any(re.search(rf"\b{re.escape(cue.rstrip('.'))}\b", next_ln.lower()) for cue in company_cues)
            if next_has_cue or (next_is_upper and anchor_is_upper and len(next_ln.split()) <= 4):
                company_indices.append(pos)
                cur_i = next_i
            else:
                break

        result["company_name"] = " ".join(leftover_indexed[p][1] for p in company_indices)

    company_pos_set = set(company_indices)

    # Prefer exact crisp 'AC Name' when present on the card back (avoids ™/logo font misreads like 'HARIKRUSHNR')
    if official_company_name and not _is_garbage_line(official_company_name):
        result["company_name"] = official_company_name

    # Smart cue: if a clean person-name line sits immediately above the designation, pick it
    if designation_idx is not None:
        for pos in range(len(leftover_indexed) - 1, -1, -1):
            i, ln = leftover_indexed[pos]
            if pos in company_pos_set:
                continue
            if i < designation_idx and _looks_like_person_name(ln):
                result["person_name"] = ln
                break

    if not result["person_name"]:
        from difflib import SequenceMatcher
        comp_words = [w.lower() for w in (result["company_name"] or "").split() if len(w) >= 4]
        domain_brand = _extract_brand_from_domain(result["website"] or result["email"])
        # Prefer multi-word names (e.g. 'TARUN GUPTA') over stray single-word logo lines (e.g. 'DALTON')
        candidates: list[tuple[int, str]] = []
        for pos, (_, ln) in enumerate(leftover_indexed):
            if pos in company_pos_set:
                continue
            if result["company_name"] and ln.lower() in result["company_name"].lower():
                continue
            if domain_brand and len(ln.split()) == 1 and domain_brand.startswith(ln.lower()[:4]):
                continue
            ln_words = [w.lower() for w in ln.split() if len(w) >= 4]
            if ln_words and comp_words and all(
                any(SequenceMatcher(None, lw, cw).ratio() >= 0.80 for cw in comp_words)
                for lw in ln_words
            ):
                continue
            if _looks_like_person_name(ln):
                score = 2 if 2 <= len(ln.split()) <= 3 else 1
                candidates.append((score, ln))
        if candidates:
            candidates.sort(key=lambda x: -x[0])
            result["person_name"] = candidates[0][1]

    if not result["company_name"]:
        # Prefer matching a short brand line against website/email domain (e.g. 'vatoo' vs 'Turn conversations into customers')
        domain_brand = _extract_brand_from_domain(result["website"] or result["email"])
        if domain_brand:
            for pos, (_, ln) in enumerate(leftover_indexed):
                if ln == result["person_name"]:
                    continue
                if domain_brand in ln.lower() and len(ln.split()) <= 3:
                    result["company_name"] = ln
                    break
        if not result["company_name"] and domain_brand and len(domain_brand) >= 3:
            # Clean fallback when logo font is stylized (e.g. 'VQt00' -> 'Vatoo' from www.vatoo.ai)
            result["company_name"] = domain_brand.title()
        if not result["company_name"]:
            for pos, (_, ln) in enumerate(leftover_indexed):
                if ln == result["person_name"]:
                    continue
                if len(ln.split()) <= 4:
                    result["company_name"] = ln
                    break
        if not result["company_name"]:
            for _, ln in leftover_indexed:
                if ln != result["person_name"]:
                    result["company_name"] = ln
                    break

    # Industry inference via keyword SCORING (prevents single random word from hijacking industry!)
    # Strip URLs/emails/labels like 'Web :' so non-IT cards never falsely match 'Information Technology'
    score_text = re.sub(r"\b(?:https?://|www\.)\S+|\S+@\S+", " ", combined.lower())
    score_text = re.sub(r"\b(?:web|website|email|mail|mob|mobile|tel|phone|ph|fax)\s*[:\-]", " ", score_text)
    best_ind = ""
    best_score = 0
    for industry, keywords in _INDUSTRY_KEYWORDS.items():
        score = sum(
            1 for kw in keywords
            if re.search(rf"\b{re.escape(kw.strip())}\b", score_text)
        )
        if score > best_score:
            best_score = score
            best_ind = industry
    # Fallback: allow '.ai' domain hint only if no stronger industry keyword matched
    if not best_ind and re.search(r"\.ai\b", combined.lower()):
        best_ind = "Information Technology"
    if best_ind:
        result["industry"] = best_ind

    conf_score, conf_label = _compute_confidence(result)
    result["confidence_notes"] = f"{conf_label} ({conf_score}%) — extracted offline via {engine}."
    return result
