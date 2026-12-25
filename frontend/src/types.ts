export interface SocialLinks {
  linkedin?: string;
  instagram?: string;
  facebook?: string;
  twitter?: string;
  whatsapp?: string;
  youtube?: string;
}

export interface User {
  id: number;
  workspace_id: number;
  full_name: string;
  email: string;
  role: string;
  workspace_name: string;
  workspace_slug: string;
  excel_filename: string;
  excel_last_synced_at: string | null;
  created_at: string;
}

export interface Contact {
  id: number;
  workspace_id: number;
  person_name: string;
  designation: string;
  company_name: string;
  mobile_number: string;
  alternate_phone: string;
  email: string;
  website: string;
  complete_address: string;
  industry: string;
  gstin: string;
  social_links: SocialLinks;
  notes: string;
  front_image_url: string | null;
  back_image_url: string | null;
  front_image_path: string | null;
  back_image_path: string | null;
  raw_ocr_front: string;
  raw_ocr_back: string;
  detected_languages: string[];
  extraction_engine: string;
  is_verified: boolean;
  scan_date: string;
  created_at: string;
  updated_at: string;
}

export interface ExtractedCard {
  person_name: string;
  designation: string;
  company_name: string;
  mobile_number: string;
  alternate_phone: string;
  email: string;
  website: string;
  complete_address: string;
  industry: string;
  gstin: string;
  social_links: SocialLinks;
  raw_ocr_front: string;
  raw_ocr_back: string;
  detected_languages: string[];
  extraction_engine: string;
  confidence_notes?: string;
  front_image_path?: string | null;
  back_image_path?: string | null;
  front_image_url?: string | null;
  back_image_url?: string | null;
  scan_date: string;
}

export interface DuplicateMatch {
  id: number;
  person_name: string;
  designation: string;
  company_name: string;
  mobile_number: string;
  email: string;
  scan_date: string;
  reasons: string[];
  confidence: number;
}

export interface CompanyGroup {
  company_name: string;
  industry: string;
  gstin: string;
  website: string;
  address: string;
  contact_count: number;
  contacts: Contact[];
}

export interface ExcelStatus {
  filename: string;
  exists: boolean;
  size_bytes: number;
  total_contacts: number;
  last_synced_at: string | null;
  sheets: string[];
  preview: Contact[];
}

export interface DashboardStats {
  kpis: {
    total_contacts: number;
    unique_companies: number;
    scanned_today: number;
    scanned_this_month: number;
    with_gstin: number;
    with_email: number;
    verified_count: number;
  };
  scan_trend: { date: string; label: string; scans: number }[];
  top_companies: { name: string; count: number }[];
  industries: { name: string; count: number }[];
  languages: { name: string; count: number }[];
  recent_contacts: Contact[];
  excel: {
    filename: string;
    last_synced_at: string | null;
  };
}

export interface HealthStatus {
  status: string;
  service: string;
  database: string;
  ai: {
    groq_configured?: boolean;
    groq_model?: string;
    gemini_configured?: boolean;
    gemini_model?: string;
    openai_configured: boolean;
    model: string;
  };
  ocr: {
    tesseract?: boolean;
    tesseract_languages?: string[];
    windows_ocr?: boolean;
    paddleocr: boolean;
    easyocr: boolean;
    pytesseract: boolean;
    supported_languages: string[];
  };
}
