"""
Image preprocessing and local multilingual OCR pipeline (PaddleOCR / EasyOCR).
Also exposes capability detection so the UI can show real runtime engine status.
"""

from __future__ import annotations

import base64
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Optional

from PIL import Image, ImageOps

from .config import UPLOAD_DIR

# Lazy-loaded OCR engine instances
_paddle_engines: dict[str, Any] = {}
_easyocr_reader: Any = None


def _find_tesseract_exe() -> Optional[str]:
    import shutil

    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ):
        if os.path.exists(candidate):
            return candidate
    return None


def _get_tesseract_langs() -> list[str]:
    langs: set[str] = set()
    exe = _find_tesseract_exe()
    if exe:
        tessdata = Path(exe).parent / "tessdata"
        if tessdata.exists():
            langs.update(p.stem for p in tessdata.glob("*.traineddata") if p.stem not in ("osd",))
    custom_tessdata = Path(__file__).resolve().parent.parent / "data" / "tessdata"
    if custom_tessdata.exists():
        langs.update(p.stem for p in custom_tessdata.glob("*.traineddata") if p.stem not in ("osd",))
    return sorted(langs)


def detect_ocr_capabilities() -> dict[str, Any]:
    has_paddle = importlib.util.find_spec("paddleocr") is not None
    has_easyocr = importlib.util.find_spec("easyocr") is not None
    has_pytesseract_pkg = importlib.util.find_spec("pytesseract") is not None
    tesseract_exe = _find_tesseract_exe()
    has_tesseract = bool(has_pytesseract_pkg and tesseract_exe)
    tess_langs = _get_tesseract_langs() if has_tesseract else []
    win_ocr_script = Path(__file__).resolve().parent / "win_ocr.ps1"
    has_windows_ocr = sys.platform == "win32" and win_ocr_script.exists()
    return {
        "tesseract": has_tesseract,
        "tesseract_languages": tess_langs,
        "windows_ocr": has_windows_ocr,
        "paddleocr": has_paddle,
        "easyocr": has_easyocr,
        "pytesseract": has_tesseract,
        "supported_languages": ["English", "Gujarati", "Hindi"],
    }


def _auto_crop_card(cv_img: Any) -> tuple[Any, bool]:
    """
    Automatically detect, verify (business card aspect ratio & convex 4-corner shape),
    and perspective-crop a visiting card so ONLY the card is kept — no desk/table/background.
    Returns (image, was_cropped).
    """
    import cv2
    import numpy as np

    h, w = cv_img.shape[:2]
    img_area = float(h * w)
    gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (7, 7), 0)

    def _order_points(pts: Any) -> Any:
        rect = np.zeros((4, 2), dtype="float32")
        s = pts.sum(axis=1)
        rect[0] = pts[np.argmin(s)]    # top-left
        rect[2] = pts[np.argmax(s)]    # bottom-right
        diff = np.diff(pts, axis=1)
        rect[1] = pts[np.argmin(diff)]  # top-right
        rect[3] = pts[np.argmax(diff)]  # bottom-left
        return rect

    def _is_card_aspect(rw: float, rh: float) -> bool:
        if rw < 180 or rh < 110:
            return False
        ratio = max(rw, rh) / max(1.0, min(rw, rh))
        # Real business cards are ~1.54 to 1.75 (allow modest perspective tilt)
        return 1.35 <= ratio <= 2.15

    def _warp_quad(pts: Any) -> Optional[Any]:
        rect = _order_points(pts.astype("float32"))
        (tl, tr, br, bl) = rect
        width_a = float(np.linalg.norm(br - bl))
        width_b = float(np.linalg.norm(tr - tl))
        max_w = int(max(width_a, width_b))
        height_a = float(np.linalg.norm(tr - br))
        height_b = float(np.linalg.norm(tl - bl))
        max_h = int(max(height_a, height_b))
        if not _is_card_aspect(max_w, max_h):
            return None
        dst = np.array(
            [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
            dtype="float32",
        )
        m = cv2.getPerspectiveTransform(rect, dst)
        return cv2.warpPerspective(cv_img, m, (max_w, max_h))

    # Build multiple complementary edge/brightness masks so white, colored & shadowed cards are all detected
    kernel5 = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    kernel9 = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
    hsv = cv2.cvtColor(cv_img, cv2.COLOR_BGR2HSV)
    s_ch = hsv[:, :, 1]
    v_ch = hsv[:, :, 2]

    candidate_masks = [
        # 1. Canny edges closed cleanly to join the 4 sharp card borders
        cv2.morphologyEx(cv2.dilate(cv2.Canny(blurred, 40, 130), kernel5, iterations=1), cv2.MORPH_CLOSE, kernel5),
        # 2. Adaptive/high-percentile bright card mask (keeps white/cream card crisp off wood grain)
        cv2.morphologyEx(
            cv2.threshold(blurred, int(np.percentile(blurred, 60)), 255, cv2.THRESH_BINARY)[1],
            cv2.MORPH_OPEN,
            kernel5,
        ),
        # 3. Otsu brightness threshold fallback
        cv2.morphologyEx(cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1], cv2.MORPH_OPEN, kernel5),
    ]

    best_quad = None
    best_score = 0.0

    for mask in candidate_masks:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < img_area * 0.12 or area > img_area * 0.88:
                continue

            peri = cv2.arcLength(cnt, True)
            quad = None
            is_exact_quad = False
            for eps in (0.02, 0.03, 0.045):
                approx = cv2.approxPolyDP(cnt, eps * peri, True)
                if len(approx) == 4 and cv2.isContourConvex(approx):
                    quad = approx.reshape(4, 2)
                    is_exact_quad = True
                    break

            rect = cv2.minAreaRect(cnt)
            box_w, box_h = rect[1]
            rect_area = box_w * box_h
            solidity = (area / rect_area) if rect_area > 0 else 0.0
            if solidity < 0.84:
                continue

            if quad is None:
                if not _is_card_aspect(box_w, box_h):
                    continue
                quad = cv2.boxPoints(rect)

            rect_pts = _order_points(quad.astype("float32"))
            rw = float(max(np.linalg.norm(rect_pts[2] - rect_pts[3]), np.linalg.norm(rect_pts[1] - rect_pts[0])))
            rh = float(max(np.linalg.norm(rect_pts[1] - rect_pts[2]), np.linalg.norm(rect_pts[0] - rect_pts[3])))
            if not _is_card_aspect(rw, rh):
                continue

            ratio = max(rw, rh) / max(1.0, min(rw, rh))
            # Reward exact 4-corner card, high solidity, and aspect close to 1.70
            aspect_bonus = 1.0 - min(0.5, abs(ratio - 1.70))
            quad_bonus = 1.25 if is_exact_quad else 1.0
            score = area * solidity * aspect_bonus * quad_bonus
            if score > best_score:
                best_score = score
                best_quad = quad

    if best_quad is not None:
        warped = _warp_quad(best_quad)
        if warped is not None:
            return warped, True

    return cv_img, False


def preprocess_and_save_image(
    raw_bytes: bytes,
    workspace_id: int,
    side: str = "front",
) -> tuple[str, bytes, bytes]:
    """
    Validate, EXIF-orient, resize if huge, save original normalized JPEG to disk,
    and return (relative_storage_path, display_jpeg_bytes, ocr_enhanced_jpeg_bytes).
    """
    img = Image.open(io.BytesIO(raw_bytes))
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    elif img.mode == "L":
        img = img.convert("RGB")

    # Limit max dimension to 2000px to keep OCR crisp and API payloads fast
    max_dim = 2000
    w, h = img.size
    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)

    # Save display version — auto-cropped to ONLY the verified visiting card (no desk/table background!)
    display_buf = io.BytesIO()
    img.save(display_buf, format="JPEG", quality=92, optimize=True)
    display_bytes = display_buf.getvalue()

    enhanced_bytes = display_bytes
    try:
        import cv2
        import numpy as np

        arr = np.frombuffer(display_bytes, dtype=np.uint8)
        cv_img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if cv_img is not None:
            cropped, was_cropped = _auto_crop_card(cv_img)
            if was_cropped:
                ok_disp, enc_disp = cv2.imencode(".jpg", cropped, [int(cv2.IMWRITE_JPEG_QUALITY), 93])
                if ok_disp:
                    # Save ONLY the cropped card as the displayed/stored image!
                    display_bytes = enc_disp.tobytes()
            h_cv, w_cv = cropped.shape[:2]
            if max(h_cv, w_cv) < 1200:
                scale = 1400.0 / max(h_cv, w_cv)
                cropped = cv2.resize(cropped, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            ok_enh, enc_enh = cv2.imencode(".jpg", cropped, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
            if ok_enh:
                enhanced_bytes = enc_enh.tobytes()
    except Exception:
        pass

    ws_dir = UPLOAD_DIR / f"ws_{workspace_id}"
    ws_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{side}_{uuid.uuid4().hex[:16]}.jpg"
    full_path = ws_dir / filename
    full_path.write_bytes(display_bytes)
    rel_path = f"ws_{workspace_id}/{filename}"

    return rel_path, display_bytes, enhanced_bytes


def image_bytes_to_data_url(image_bytes: bytes, mime: str = "image/jpeg") -> str:
    b64 = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{mime};base64,{b64}"


def detect_scripts_in_text(text: str) -> list[str]:
    langs: list[str] = []
    if re.search(r"[A-Za-z]{2,}", text):
        langs.append("English")
    if re.search(r"[\u0A80-\u0AFF]", text):
        langs.append("Gujarati")
    if re.search(r"[\u0900-\u097F]", text):
        langs.append("Hindi")
    return langs


def run_local_ocr(image_bytes: bytes, preferred_lang: str = "en") -> tuple[str, Optional[str]]:
    """
    Attempt OCR with installed local engines in priority order:
    - For English / Auto: Windows Media OCR FIRST (dramatically cleaner on bold/stylized English
      visiting card fonts without breaking words), falling back to Tesseract / PaddleOCR / EasyOCR.
    - For explicit Gujarati / Hindi: Tesseract (guj+eng / hin+eng) FIRST.
    Returns (extracted_text, engine_name_or_none).
    """
    caps = detect_ocr_capabilities()
    hint = (preferred_lang or "auto").lower()
    wants_indic = hint in ("gu", "gujarati", "hi", "hindi", "devanagari")

    if not wants_indic and caps["windows_ocr"]:
        try:
            text = _run_windows_ocr(image_bytes, "en-US")
            # Auto-rotate fallback: mobile photos of visiting cards are frequently saved 90°/270° sideways!
            if len(text.strip()) < 40:
                best_text = text.strip()
                img_pil = Image.open(io.BytesIO(image_bytes))
                for angle in (90, 270, 180):
                    rot_buf = io.BytesIO()
                    img_pil.rotate(angle, expand=True).save(rot_buf, format="JPEG", quality=92)
                    cand = _run_windows_ocr(rot_buf.getvalue(), "en-US").strip()
                    if len(cand) > len(best_text):
                        best_text = cand
                    if len(best_text) >= 120:
                        break
                text = best_text
            if text.strip():
                return text.strip(), "windows_ocr"
        except Exception:
            pass

    if caps["tesseract"]:
        try:
            text = _run_tesseract_ocr(image_bytes, preferred_lang, caps.get("tesseract_languages", []))
            if text.strip():
                return text.strip(), "tesseract"
        except Exception:
            pass

    if caps["paddleocr"]:
        try:
            text = _run_paddle_ocr(image_bytes, preferred_lang)
            if text.strip():
                return text.strip(), "paddleocr"
        except Exception:
            pass

    if caps["easyocr"]:
        try:
            text = _run_easyocr(image_bytes)
            if text.strip():
                return text.strip(), "easyocr"
        except Exception:
            pass

    if caps["windows_ocr"]:
        try:
            text = _run_windows_ocr(image_bytes, preferred_lang)
            if text.strip():
                return text.strip(), "windows_ocr"
        except Exception:
            pass

    return "", None


def _run_tesseract_ocr(image_bytes: bytes, preferred_lang: str, available_langs: list[str]) -> str:
    """Run local Tesseract OCR supporting English (eng), Gujarati (guj), and Hindi (hin)."""
    import importlib

    exe = _find_tesseract_exe()
    if not exe:
        return ""
    pytesseract = importlib.import_module("pytesseract")
    pytesseract.pytesseract.tesseract_cmd = exe

    # Choose optimal language combination based on user hint + installed traineddata
    avail = set(available_langs)
    hint = (preferred_lang or "auto").lower()
    chosen: list[str] = []
    if hint in ("gu", "gujarati") and "guj" in avail:
        chosen = ["guj"] + (["eng"] if "eng" in avail else [])
    elif hint in ("hi", "hindi", "devanagari") and "hin" in avail:
        chosen = ["hin"] + (["eng"] if "eng" in avail else [])
    elif hint in ("en", "english") and "eng" in avail:
        chosen = ["eng"]
    else:
        for code in ("eng", "guj", "hin"):
            if code in avail:
                chosen.append(code)

    if not chosen:
        chosen = ["eng"]

    lang_str = "+".join(chosen)
    img = Image.open(io.BytesIO(image_bytes))
    custom_tessdata = Path(__file__).resolve().parent.parent / "data" / "tessdata"
    if custom_tessdata.exists() and any(custom_tessdata.glob("*.traineddata")):
        os.environ["TESSDATA_PREFIX"] = str(custom_tessdata)
        extra = [p.stem for p in custom_tessdata.glob("*.traineddata")]
        merged = sorted(set(chosen + [c for c in ("eng", "guj", "hin") if c in extra]))
        if hint in ("gu", "gujarati") and "guj" in merged:
            lang_str = "guj+eng" if "eng" in merged else "guj"
        elif hint in ("hi", "hindi", "devanagari") and "hin" in merged:
            lang_str = "hin+eng" if "eng" in merged else "hin"
        elif hint in ("en", "english") and "eng" in merged:
            lang_str = "eng"
        else:
            # In auto mode, use clean English first — combining all 3 scripts causes hallucinations on icons/logos!
            lang_str = "eng" if "eng" in merged else "+".join(c for c in ("guj", "hin") if c in merged)

    # Confidence-filtered extraction grouped cleanly by visual line
    output_cls = getattr(pytesseract, "Output", None)
    if output_cls is not None:
        data = pytesseract.image_to_data(
            img,
            lang=lang_str,
            config="--oem 3 --psm 11",
            output_type=output_cls.DICT,
        )
        lines_map: dict[tuple[int, int, int], list[str]] = {}
        n = len(data.get("text", []))
        for i in range(n):
            word = str(data["text"][i] or "").strip()
            if not word:
                continue
            try:
                conf = float(data["conf"][i])
            except (ValueError, TypeError):
                conf = -1.0
            # Filter out low-confidence icon/logo/border noise
            if conf < 65:
                continue
            # Ignore single stray punctuation or 1-char noise tokens (keep digits)
            if len(word) == 1 and not word.isdigit():
                continue
            key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
            lines_map.setdefault(key, []).append(word)

        cleaned_lines = [" ".join(words) for words in lines_map.values() if words]
        return "\n".join(cleaned_lines).strip()

    text = pytesseract.image_to_string(img, lang=lang_str, config="--oem 3 --psm 11")
    return str(text or "").strip()


def _run_windows_ocr(image_bytes: bytes, lang: str = "en-US") -> str:
    """Run built-in Windows 10/11 OCR via win_ocr.ps1 (no API key or pip install needed)."""
    script_path = Path(__file__).resolve().parent / "win_ocr.ps1"
    if not script_path.exists():
        return ""

    win_lang = "en-US"
    if lang.lower() in ("hi", "hindi", "devanagari"):
        win_lang = "hi-IN"
    elif lang.lower() in ("gu", "gujarati"):
        win_lang = "gu-IN"

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(image_bytes)
            tmp_path = tmp.name

        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
                "-ImagePath",
                tmp_path,
                "-Lang",
                win_lang,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=25,
        )
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout.strip()
        return ""
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def _run_paddle_ocr(image_bytes: bytes, lang: str = "en") -> str:
    global _paddle_engines
    import importlib
    import numpy as np
    import cv2

    paddle_mod = importlib.import_module("paddleocr")
    PaddleOCR = getattr(paddle_mod, "PaddleOCR")

    # PaddleOCR lang codes: 'en', 'hi', 'devanagari'
    paddle_lang = "en"
    if lang.lower() in ("hi", "hindi", "devanagari"):
        paddle_lang = "hi"

    if paddle_lang not in _paddle_engines:
        _paddle_engines[paddle_lang] = PaddleOCR(use_angle_cls=True, lang=paddle_lang, show_log=False)

    ocr = _paddle_engines[paddle_lang]
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    result = ocr.ocr(img, cls=True)
    lines: list[str] = []
    if result:
        for block in result:
            if not block:
                continue
            for item in block:
                if len(item) >= 2 and isinstance(item[1], (list, tuple)):
                    txt = str(item[1][0]).strip()
                    if txt:
                        lines.append(txt)
    return "\n".join(lines)


def _run_easyocr(image_bytes: bytes) -> str:
    global _easyocr_reader
    import importlib

    easyocr = importlib.import_module("easyocr")

    if _easyocr_reader is None:
        _easyocr_reader = easyocr.Reader(["en", "hi"], gpu=False)
    results = _easyocr_reader.readtext(image_bytes, detail=0, paragraph=True)
    return "\n".join(str(r).strip() for r in results if str(r).strip())


def resolve_stored_image_path(rel_path: str) -> Optional[Path]:
    """Safely resolve a relative stored image path inside UPLOAD_DIR."""
    if not rel_path or ".." in rel_path:
        return None
    full = (UPLOAD_DIR / rel_path).resolve()
    try:
        full.relative_to(UPLOAD_DIR.resolve())
    except ValueError:
        return None
    if not full.exists() or not full.is_file():
        return None
    return full
