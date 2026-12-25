import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileText,
  Globe,
  Hash,
  Loader2,
  Mail,
  MapPin,
  Pencil,
  Phone,
  RotateCcw,
  Sparkles,
} from 'lucide-react';
import { api } from '../api';
import { CameraScanner } from '../components/CameraScanner';
import type { Contact, DuplicateMatch } from '../types';

interface ScanPageProps {
  onContactSaved: () => void;
  onSelectContact?: (c: Contact) => void;
}

export const ScanPage: React.FC<ScanPageProps> = ({ onContactSaved, onSelectContact }) => {
  const [frontFile, setFrontFile] = useState<File | null>(null);
  const [backFile, setBackFile] = useState<File | null>(null);
  const [frontPreview, setFrontPreview] = useState<string | null>(null);
  const [backPreview, setBackPreview] = useState<string | null>(null);
  const [languageHint, setLanguageHint] = useState('auto');

  const [processing, setProcessing] = useState(false);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [savedResult, setSavedResult] = useState<{
    contact: Contact;
    filename: string;
    count: number;
    duplicates: DuplicateMatch[];
  } | null>(null);

  const [pasteText, setPasteText] = useState('');
  const [showPasteHelper, setShowPasteHelper] = useState(false);

  useEffect(() => {
    if (!frontFile) {
      setFrontPreview(null);
      return;
    }
    const url = URL.createObjectURL(frontFile);
    setFrontPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [frontFile]);

  useEffect(() => {
    if (!backFile) {
      setBackPreview(null);
      return;
    }
    const url = URL.createObjectURL(backFile);
    setBackPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [backFile]);

  const handleAutoScanAndSave = async () => {
    if (!frontFile && !backFile) {
      setError('Please scan or upload at least the front side of a visiting card.');
      return;
    }
    setProcessing(true);
    setError(null);
    setWarnings([]);
    setSavedResult(null);

    try {
      const fd = new FormData();
      if (frontFile) fd.append('front_image', frontFile);
      if (backFile) fd.append('back_image', backFile);
      fd.append('language_hint', languageHint);

      const res = await api.autoScanAndSave(fd);
      setWarnings(res.warnings || []);

      if (res.saved && res.contact && res.excel_sync) {
        setSavedResult({
          contact: res.contact,
          filename: res.excel_sync.filename,
          count: res.excel_sync.contact_count,
          duplicates: res.duplicates || [],
        });
        setFrontFile(null);
        setBackFile(null);
        onContactSaved();
      } else {
        setError(
          res.warnings?.[0] ||
            'Could not extract text automatically. Configure OPENAI_API_KEY in backend/.env (or install PaddleOCR/EasyOCR) to enable automatic reading.'
        );
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Auto-extraction failed.');
    } finally {
      setProcessing(false);
    }
  };

  const handlePasteAndAutoSave = async () => {
    if (!pasteText.trim()) return;
    setProcessing(true);
    setError(null);
    setWarnings([]);
    setSavedResult(null);

    try {
      const fd = new FormData();
      fd.append('manual_text_front', pasteText.trim());
      fd.append('language_hint', languageHint);

      const res = await api.autoScanAndSave(fd);
      setWarnings(res.warnings || []);

      if (res.saved && res.contact && res.excel_sync) {
        setSavedResult({
          contact: res.contact,
          filename: res.excel_sync.filename,
          count: res.excel_sync.contact_count,
          duplicates: res.duplicates || [],
        });
        setPasteText('');
        setShowPasteHelper(false);
        onContactSaved();
      } else {
        setError('Could not detect contact fields from the pasted text.');
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to parse and save text.');
    } finally {
      setProcessing(false);
    }
  };

  const handleReset = () => {
    setFrontFile(null);
    setBackFile(null);
    setWarnings([]);
    setError(null);
    setSavedResult(null);
  };

  const c = savedResult?.contact;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">Auto Scan Visiting Card</h1>
          <p className="mt-1 text-sm text-slate-500">
            Capture front & back sides — SmartCard AI automatically extracts details, saves to the database, and updates your Master Excel workbook.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setShowPasteHelper((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <FileText className="h-3.5 w-3.5" /> Paste Text
          </button>
          <button
            type="button"
            onClick={handleReset}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Clear
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">{error}</div>
      )}

      {warnings.map((w, i) => (
        <div
          key={i}
          className="flex items-start gap-2.5 rounded-xl bg-amber-50 px-4 py-3 text-xs text-amber-900 ring-1 ring-amber-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <span>{w}</span>
        </div>
      ))}

      {/* Quick Paste Text -> Auto-Extract & Save */}
      {showPasteHelper && (
        <div className="rounded-2xl border border-blue-200 bg-blue-50/60 p-4">
          <p className="text-xs font-bold text-blue-900">Paste Card Text → Auto-Extract & Save</p>
          <p className="mt-0.5 text-xs text-blue-700">
            Paste visiting card text in English, Gujarati, or Hindi to extract, save to database, and sync Excel automatically.
          </p>
          <textarea
            rows={4}
            value={pasteText}
            onChange={(e) => setPasteText(e.target.value)}
            placeholder="Rajesh Patel&#10;Managing Director&#10;Patel Textile Industries Pvt. Ltd.&#10;+91 98765 43210 | rajesh@pateltextiles.in&#10;GSTIN: 24ABCDE1234F1Z5&#10;Plot 42, GIDC Estate, Surat, Gujarat 395003"
            className="mt-3 w-full rounded-xl border border-blue-200 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
          />
          <div className="mt-3 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowPasteHelper(false)}
              className="rounded-lg px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-white"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handlePasteAndAutoSave}
              disabled={processing || !pasteText.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {processing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              Extract & Save Automatically
            </button>
          </div>
        </div>
      )}

      {/* Front & Back Scanners */}
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <CameraScanner
          side="front"
          file={frontFile}
          previewUrl={frontPreview}
          onCapture={(f) => setFrontFile(f)}
          onClear={() => setFrontFile(null)}
        />
        <CameraScanner
          side="back"
          file={backFile}
          previewUrl={backPreview}
          onCapture={(f) => setBackFile(f)}
          onClear={() => setBackFile(null)}
        />
      </div>

      {/* Direct One-Click Action Bar */}
      <div className="flex flex-col items-stretch justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center">
        <div className="flex flex-wrap items-center gap-3">
          <label className="text-xs font-semibold text-slate-600">Card Language:</label>
          <select
            value={languageHint}
            onChange={(e) => setLanguageHint(e.target.value)}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700 focus:border-blue-500 focus:outline-none"
          >
            <option value="auto">Auto-Detect (EN / GU / HI)</option>
            <option value="en">English</option>
            <option value="gu">Gujarati (ગુજરાતી)</option>
            <option value="hi">Hindi (हिन्दी)</option>
          </select>
        </div>

        <button
          type="button"
          onClick={handleAutoScanAndSave}
          disabled={processing || (!frontFile && !backFile)}
          className="inline-flex min-h-[46px] items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 px-7 py-3 text-sm font-bold text-white shadow-md shadow-emerald-600/20 transition hover:from-emerald-700 hover:to-teal-700 disabled:opacity-50"
        >
          {processing ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" /> Extracting & Syncing Excel...
            </>
          ) : (
            <>
              <Sparkles className="h-4 w-4" /> Auto Extract & Save to Excel
            </>
          )}
        </button>
      </div>

      {/* Instant Saved Contact Result */}
      {savedResult && c && (
        <div className="overflow-hidden rounded-2xl border border-emerald-200 bg-white shadow-sm">
          <div className="flex flex-col justify-between gap-3 bg-gradient-to-r from-emerald-50 to-teal-50 px-5 py-4 sm:flex-row sm:items-center">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
              <div>
                <p className="text-sm font-bold text-emerald-900">
                  Extracted, Saved & Synced to Master Excel!
                </p>
                <p className="text-xs text-emerald-700">
                  {savedResult.filename} now has {savedResult.count} contact(s) · Engine: {c.extraction_engine}
                  {c.detected_languages.length > 0 && ` · ${c.detected_languages.join(', ')}`}
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {onSelectContact && (
                <button
                  type="button"
                  onClick={() => onSelectContact(c)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-300 bg-white px-3.5 py-2 text-xs font-semibold text-emerald-800 hover:bg-emerald-50"
                >
                  <Pencil className="h-3.5 w-3.5" /> Edit
                </button>
              )}
              <button
                type="button"
                onClick={() => api.downloadExcel(savedResult.filename)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                <Download className="h-3.5 w-3.5" /> Download Excel
              </button>
            </div>
          </div>

          {savedResult.duplicates.length > 0 && (
            <div className="border-b border-amber-200 bg-amber-50 px-5 py-2.5 text-xs text-amber-900">
              <span className="font-bold">Heads up:</span> Possible duplicate match with{' '}
              {savedResult.duplicates.map((d) => `${d.person_name || d.company_name} (${d.reasons.join(', ')})`).join('; ')}.
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 p-5 sm:grid-cols-2 lg:grid-cols-3">
            <ResultItem label="Person Name" value={c.person_name} />
            <ResultItem label="Designation" value={c.designation} />
            <ResultItem label="Company Name" value={c.company_name} icon={Building2} />
            <ResultItem label="Mobile Number" value={c.mobile_number} icon={Phone} />
            {c.alternate_phone && (
              <ResultItem label="Additional Phone(s)" value={c.alternate_phone} icon={Phone} />
            )}
            <ResultItem label="Email" value={c.email} icon={Mail} />
            <ResultItem label="Website" value={c.website} icon={Globe} />
            <ResultItem label="Industry" value={c.industry} />
            <ResultItem label="GSTIN" value={c.gstin} icon={Hash} />
            <ResultItem label="Scan Date" value={c.scan_date} />
            {c.complete_address && (
              <div className="sm:col-span-2 lg:col-span-3">
                <ResultItem label="Complete Address" value={c.complete_address} icon={MapPin} />
              </div>
            )}
          </div>

          <div className="flex items-center justify-between border-t border-slate-100 bg-slate-50 px-5 py-3 text-xs text-slate-500">
            <span className="flex items-center gap-1.5">
              <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
              Automatically added to <span className="font-semibold text-slate-700">{savedResult.filename}</span>
            </span>
          </div>
        </div>
      )}
    </div>
  );
};

const ResultItem: React.FC<{
  label: string;
  value: string;
  icon?: React.ComponentType<{ className?: string }>;
}> = ({ label, value, icon: Icon }) => (
  <div>
    <p className="flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
      {Icon && <Icon className="h-3 w-3" />} {label}
    </p>
    <p className="mt-0.5 text-sm font-semibold text-slate-900">{value || '—'}</p>
  </div>
);
