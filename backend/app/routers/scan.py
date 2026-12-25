from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from ..ai_extractor import (
    empty_extraction,
    extract_with_gemini,
    extract_with_groq,
    extract_with_openai,
    is_gemini_configured,
    is_groq_configured,
    is_openai_configured,
    parse_card_text_heuristic,
)
from ..config import MAX_IMAGE_SIZE_MB
from ..database import execute_returning_id, fetch_one, serialize_contact, utc_now_iso
from ..duplicate_service import find_duplicates
from ..excel_service import sync_workspace_excel
from ..ocr_service import (
    detect_ocr_capabilities,
    preprocess_and_save_image,
    resolve_stored_image_path,
    run_local_ocr,
)
from ..schemas import ParseTextRequest
from ..security import get_current_user, get_current_user_or_query_token

router = APIRouter(prefix="/api/scan", tags=["Scan & Extraction"])


async def _read_validated_image(upload: UploadFile) -> bytes:
    content = await upload.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Uploaded file '{upload.filename}' is empty.")
    if len(content) > MAX_IMAGE_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds {MAX_IMAGE_SIZE_MB} MB limit.",
        )
    return content


@router.post("/extract")
async def extract_card(
    front_image: Optional[UploadFile] = File(default=None),
    back_image: Optional[UploadFile] = File(default=None),
    language_hint: str = Form(default="auto"),
    manual_text_front: str = Form(default=""),
    manual_text_back: str = Form(default=""),
    current_user: dict = Depends(get_current_user),
):
    """
    Accept front and/or back visiting card images:
      1. Validate, EXIF-orient, enhance with OpenCV, and store to workspace uploads.
      2. Run local multilingual OCR (PaddleOCR / EasyOCR) if installed.
      3. Run OpenAI Vision structured extraction (English, Gujarati, Hindi) if configured.
      4. Fallback to intelligent heuristic parser on any OCR / supplemental text.
      5. Check for likely duplicate contacts in the workspace.
    """
    if front_image is None and back_image is None and not manual_text_front.strip() and not manual_text_back.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload or capture at least the front or back side of a visiting card.",
        )

    ws_id = current_user["workspace_id"]
    front_rel: Optional[str] = None
    back_rel: Optional[str] = None
    front_enhanced: Optional[bytes] = None
    back_enhanced: Optional[bytes] = None
    ocr_front = manual_text_front.strip()
    ocr_back = manual_text_back.strip()
    ocr_engines_used: list[str] = []

    try:
        if front_image is not None:
            raw_front = await _read_validated_image(front_image)
            front_rel, front_display, front_enhanced = preprocess_and_save_image(raw_front, ws_id, side="front")
            if not ocr_front:
                txt, eng = run_local_ocr(front_display, preferred_lang=language_hint)
                if txt:
                    ocr_front = txt
                if eng:
                    ocr_engines_used.append(eng)

        if back_image is not None:
            raw_back = await _read_validated_image(back_image)
            back_rel, back_display, back_enhanced = preprocess_and_save_image(raw_back, ws_id, side="back")
            if not ocr_back:
                txt, eng = run_local_ocr(back_display, preferred_lang=language_hint)
                if txt:
                    ocr_back = txt
                if eng and eng not in ocr_engines_used:
                    ocr_engines_used.append(eng)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not process card image: {exc}")

    # Structured AI extraction (priority: Groq Vision -> Gemini Vision -> OpenAI Vision -> Local OCR)
    groq_ready = is_groq_configured()
    gemini_ready = is_gemini_configured()
    openai_ready = is_openai_configured()
    warnings: list[str] = []
    extracted = None

    if groq_ready and (front_enhanced or back_enhanced):
        try:
            extracted = extract_with_groq(
                front_bytes=front_enhanced,
                back_bytes=back_enhanced,
                ocr_front=ocr_front,
                ocr_back=ocr_back,
            )
        except Exception as exc:
            warnings.append(f"Groq Vision failed ({exc}); trying fallback extractor.")

    if extracted is None and gemini_ready and (front_enhanced or back_enhanced):
        try:
            extracted = extract_with_gemini(
                front_bytes=front_enhanced,
                back_bytes=back_enhanced,
                ocr_front=ocr_front,
                ocr_back=ocr_back,
            )
        except Exception as exc:
            warnings.append(f"Gemini Vision failed ({exc}); trying fallback extractor.")

    if extracted is None and openai_ready and (front_enhanced or back_enhanced):
        try:
            extracted = extract_with_openai(
                front_bytes=front_enhanced,
                back_bytes=back_enhanced,
                ocr_front=ocr_front,
                ocr_back=ocr_back,
            )
            if ocr_engines_used:
                extracted["extraction_engine"] = f"{'+'.join(ocr_engines_used)}+{extracted['extraction_engine']}"
        except Exception as exc:
            warnings.append(f"OpenAI Vision failed ({exc}); fell back to local OCR.")

    if extracted is None:
        if ocr_front or ocr_back:
            extracted = parse_card_text_heuristic(
                ocr_front,
                ocr_back,
                engine="+".join(ocr_engines_used) if ocr_engines_used else "heuristic",
            )
        else:
            caps = detect_ocr_capabilities()
            extracted = empty_extraction(
                engine="manual_review",
                notes="Card image(s) saved. Add a free GEMINI_API_KEY in Settings for English, Gujarati & Hindi Vision AI extraction.",
            )
            if not gemini_ready and not openai_ready and not caps["tesseract"] and not caps["windows_ocr"]:
                warnings.append(
                    "No AI or OCR engine is configured. Add a free Gemini API key in Settings (aistudio.google.com/apikey)."
                )

    extracted["front_image_path"] = front_rel
    extracted["back_image_path"] = back_rel
    extracted["front_image_url"] = f"/api/scan/images/{front_rel}" if front_rel else None
    extracted["back_image_url"] = f"/api/scan/images/{back_rel}" if back_rel else None
    extracted["scan_date"] = extracted.get("scan_date") or date.today().isoformat()

    duplicates = find_duplicates(
        workspace_id=ws_id,
        person_name=extracted.get("person_name", ""),
        company_name=extracted.get("company_name", ""),
        mobile_number=extracted.get("mobile_number", ""),
        email=extracted.get("email", ""),
    )

    return {
        "extracted": extracted,
        "duplicates": duplicates,
        "warnings": warnings,
        "capabilities": {
            "groq_vision": groq_ready,
            "gemini_vision": gemini_ready,
            "openai_vision": openai_ready,
            **detect_ocr_capabilities(),
        },
    }


@router.post("/auto-save")
async def auto_scan_and_save(
    front_image: Optional[UploadFile] = File(default=None),
    back_image: Optional[UploadFile] = File(default=None),
    language_hint: str = Form(default="auto"),
    manual_text_front: str = Form(default=""),
    manual_text_back: str = Form(default=""),
    current_user: dict = Depends(get_current_user),
):
    """
    One-step direct workflow:
      1. Extract visiting card details via OCR / OpenAI Vision / heuristic parser.
      2. Immediately save the contact to the database (no manual review gate).
      3. Automatically sync the workspace Master Excel workbook.
    """
    import json

    extraction_result = await extract_card(
        front_image=front_image,
        back_image=back_image,
        language_hint=language_hint,
        manual_text_front=manual_text_front,
        manual_text_back=manual_text_back,
        current_user=current_user,
    )

    extracted = extraction_result["extracted"]
    warnings = extraction_result["warnings"]
    duplicates = extraction_result["duplicates"]

    has_meaningful_data = any([
        (extracted.get("person_name") or "").strip(),
        (extracted.get("company_name") or "").strip(),
        (extracted.get("mobile_number") or "").strip(),
        (extracted.get("email") or "").strip(),
        (extracted.get("website") or "").strip(),
        (extracted.get("gstin") or "").strip(),
    ])

    if not has_meaningful_data:
        return {
            "saved": False,
            "contact": None,
            "excel_sync": None,
            "extracted": extracted,
            "duplicates": duplicates,
            "warnings": warnings or [
                "No contact text could be read from the image. Add OPENAI_API_KEY in backend/.env (recommended for English, Gujarati & Hindi) or install PaddleOCR/EasyOCR for offline reading."
            ],
            "capabilities": extraction_result["capabilities"],
        }

    ws_id = current_user["workspace_id"]
    now = utc_now_iso()
    scan_date = (extracted.get("scan_date") or "").strip() or date.today().isoformat()

    contact_id = execute_returning_id(
        """
        INSERT INTO contacts (
            workspace_id, created_by_user_id, person_name, designation, company_name,
            mobile_number, alternate_phone, email, website, complete_address,
            industry, gstin, social_links, notes, front_image_path, back_image_path,
            raw_ocr_front, raw_ocr_back, detected_languages, extraction_engine,
            is_verified, scan_date, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ws_id,
            current_user["id"],
            (extracted.get("person_name") or "").strip(),
            (extracted.get("designation") or "").strip(),
            (extracted.get("company_name") or "").strip(),
            (extracted.get("mobile_number") or "").strip(),
            (extracted.get("alternate_phone") or "").strip(),
            (extracted.get("email") or "").strip().lower(),
            (extracted.get("website") or "").strip(),
            (extracted.get("complete_address") or "").strip(),
            (extracted.get("industry") or "").strip(),
            (extracted.get("gstin") or "").strip().upper(),
            json.dumps(extracted.get("social_links") or {}),
            "",
            extracted.get("front_image_path"),
            extracted.get("back_image_path"),
            extracted.get("raw_ocr_front") or "",
            extracted.get("raw_ocr_back") or "",
            json.dumps(extracted.get("detected_languages") or []),
            extracted.get("extraction_engine") or "auto",
            1,
            scan_date,
            now,
            now,
        ),
    )

    excel_sync = sync_workspace_excel(ws_id)
    row = fetch_one("SELECT * FROM contacts WHERE id = ?", (contact_id,))
    return {
        "saved": True,
        "contact": serialize_contact(row),
        "excel_sync": excel_sync,
        "extracted": extracted,
        "duplicates": duplicates,
        "warnings": warnings,
        "capabilities": extraction_result["capabilities"],
    }


@router.post("/parse-text")
def parse_text(body: ParseTextRequest, current_user: dict = Depends(get_current_user)):
    """Parse pasted/raw visiting card text into structured contact fields (supports offline use)."""
    parsed = parse_card_text_heuristic(body.front_text, body.back_text, engine="heuristic")
    duplicates = find_duplicates(
        workspace_id=current_user["workspace_id"],
        person_name=parsed.get("person_name", ""),
        company_name=parsed.get("company_name", ""),
        mobile_number=parsed.get("mobile_number", ""),
        email=parsed.get("email", ""),
    )
    return {"extracted": parsed, "duplicates": duplicates}


@router.get("/images/{ws_folder}/{filename}")
def get_card_image(
    ws_folder: str,
    filename: str,
    current_user: dict = Depends(get_current_user_or_query_token),
):
    """Serve stored card image strictly within the authenticated user's workspace."""
    expected_folder = f"ws_{current_user['workspace_id']}"
    if ws_folder != expected_folder:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this image.")
    full_path = resolve_stored_image_path(f"{ws_folder}/{filename}")
    if full_path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found.")
    return FileResponse(full_path, media_type="image/jpeg")
