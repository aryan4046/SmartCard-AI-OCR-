import React, { useEffect, useState } from 'react';
import { X, Save, Trash2, CheckCircle2, Globe, Mail, Phone, Building2, MapPin, Hash, ExternalLink } from 'lucide-react';
import { api, withTokenQuery } from '../api';
import type { Contact, SocialLinks } from '../types';

interface ContactModalProps {
  contact: Contact | null;
  isOpen: boolean;
  onClose: () => void;
  onSaved: (updated: Contact) => void;
  onDeleted: (id: number) => void;
}

export const ContactModal: React.FC<ContactModalProps> = ({
  contact,
  isOpen,
  onClose,
  onSaved,
  onDeleted,
}) => {
  const [form, setForm] = useState<Partial<Contact>>({});
  const [social, setSocial] = useState<SocialLinks>({});
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeSide, setActiveSide] = useState<'front' | 'back'>('front');

  useEffect(() => {
    if (contact) {
      setForm({ ...contact });
      setSocial({ ...(contact.social_links || {}) });
      setError(null);
      setActiveSide(contact.front_image_url ? 'front' : 'back');
    }
  }, [contact]);

  if (!isOpen || !contact) return null;

  const frontUrl = withTokenQuery(contact.front_image_url);
  const backUrl = withTokenQuery(contact.back_image_url);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const res = await api.updateContact(contact.id, {
        person_name: form.person_name || '',
        designation: form.designation || '',
        company_name: form.company_name || '',
        mobile_number: form.mobile_number || '',
        alternate_phone: form.alternate_phone || '',
        email: form.email || '',
        website: form.website || '',
        complete_address: form.complete_address || '',
        industry: form.industry || '',
        gstin: form.gstin || '',
        social_links: social,
        notes: form.notes || '',
        is_verified: form.is_verified ?? true,
        scan_date: form.scan_date || contact.scan_date,
      });
      onSaved(res.contact);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to update contact.');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm(`Delete "${contact.person_name || contact.company_name}"? This will also update your Master Excel workbook.`)) {
      return;
    }
    setDeleting(true);
    try {
      await api.deleteContact(contact.id);
      onDeleted(contact.id);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to delete contact.');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/50 p-0 backdrop-blur-sm sm:items-center sm:p-6">
      <div className="flex max-h-[94dvh] w-full max-w-4xl flex-col overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:max-h-[92vh] sm:rounded-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              {contact.person_name || contact.company_name || 'Contact Details'}
            </h2>
            <p className="text-xs text-slate-500">
              Scanned {contact.scan_date} · Engine: {contact.extraction_engine}
              {contact.detected_languages?.length > 0 && ` · ${contact.detected_languages.join(', ')}`}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSave} className="flex-1 overflow-y-auto p-5">
          {error && (
            <div className="mb-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">
              {error}
            </div>
          )}

          {/* Scanned Card Image Preview */}
          {(frontUrl || backUrl) && (
            <div className="mb-5 rounded-xl border border-slate-200 bg-slate-50 p-3">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Scanned Card Image</span>
                <div className="flex gap-1">
                  {frontUrl && (
                    <button
                      type="button"
                      onClick={() => setActiveSide('front')}
                      className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                        activeSide === 'front' ? 'bg-blue-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'
                      }`}
                    >
                      Front
                    </button>
                  )}
                  {backUrl && (
                    <button
                      type="button"
                      onClick={() => setActiveSide('back')}
                      className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                        activeSide === 'back' ? 'bg-blue-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'
                      }`}
                    >
                      Back
                    </button>
                  )}
                </div>
              </div>
              <img
                src={activeSide === 'front' && frontUrl ? frontUrl : backUrl || frontUrl || ''}
                alt="Visiting card"
                className="max-h-56 w-full rounded-lg object-contain"
              />
            </div>
          )}

          {/* Core Fields */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Person Name" value={form.person_name || ''} onChange={(v) => setForm({ ...form, person_name: v })} />
            <Field label="Designation" value={form.designation || ''} onChange={(v) => setForm({ ...form, designation: v })} />
            <Field label="Company Name" icon={Building2} value={form.company_name || ''} onChange={(v) => setForm({ ...form, company_name: v })} />
            <Field label="Industry" value={form.industry || ''} onChange={(v) => setForm({ ...form, industry: v })} />
            <Field label="Mobile Number" icon={Phone} value={form.mobile_number || ''} onChange={(v) => setForm({ ...form, mobile_number: v })} />
            <Field label="Alternate Phone" icon={Phone} value={form.alternate_phone || ''} onChange={(v) => setForm({ ...form, alternate_phone: v })} />
            <Field label="Email" icon={Mail} value={form.email || ''} onChange={(v) => setForm({ ...form, email: v })} />
            <Field label="Website" icon={Globe} value={form.website || ''} onChange={(v) => setForm({ ...form, website: v })} />
            <Field label="GSTIN" icon={Hash} value={form.gstin || ''} onChange={(v) => setForm({ ...form, gstin: v.toUpperCase() })} />
            <Field label="Scan Date" type="date" value={form.scan_date || ''} onChange={(v) => setForm({ ...form, scan_date: v })} />
          </div>

          <div className="mt-4">
            <label className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-slate-600">
              <MapPin className="h-3.5 w-3.5 text-slate-400" /> Complete Address
            </label>
            <textarea
              rows={2}
              value={form.complete_address || ''}
              onChange={(e) => setForm({ ...form, complete_address: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            />
          </div>

          {/* Social Links */}
          <div className="mt-5">
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Social Links</h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {(['linkedin', 'instagram', 'facebook', 'twitter', 'whatsapp', 'youtube'] as const).map((key) => (
                <div key={key}>
                  <label className="mb-1 flex items-center justify-between text-xs font-medium capitalize text-slate-600">
                    <span>{key}</span>
                    {social[key] && (
                      <a
                        href={social[key]?.startsWith('http') ? social[key] : `https://${social[key]}`}
                        target="_blank"
                        rel="noreferrer"
                        className="text-blue-600 hover:underline"
                      >
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </label>
                  <input
                    type="text"
                    value={social[key] || ''}
                    onChange={(e) => setSocial({ ...social, [key]: e.target.value })}
                    placeholder={`https://${key}.com/...`}
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
                  />
                </div>
              ))}
            </div>
          </div>

          <div className="mt-4">
            <label className="mb-1 block text-xs font-semibold text-slate-600">Notes</label>
            <textarea
              rows={2}
              value={form.notes || ''}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
              placeholder="Meeting notes, follow-up reminder..."
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            />
          </div>

          <label className="mt-4 inline-flex cursor-pointer items-center gap-2 text-sm font-medium text-slate-700">
            <input
              type="checkbox"
              checked={form.is_verified ?? true}
              onChange={(e) => setForm({ ...form, is_verified: e.target.checked })}
              className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
            />
            <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Verified contact details
          </label>

          {/* Footer actions */}
          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4">
            <button
              type="button"
              onClick={handleDelete}
              disabled={deleting}
              className="inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-semibold text-red-600 hover:bg-red-50 disabled:opacity-50"
            >
              <Trash2 className="h-4 w-4" /> {deleting ? 'Deleting...' : 'Delete Contact'}
            </button>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-5 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 disabled:opacity-50"
              >
                <Save className="h-4 w-4" /> {saving ? 'Saving & Syncing Excel...' : 'Save Changes'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
};

interface FieldProps {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  icon?: React.ComponentType<{ className?: string }>;
}

const Field: React.FC<FieldProps> = ({ label, value, onChange, type = 'text', icon: Icon }) => (
  <div>
    <label className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-slate-600">
      {Icon && <Icon className="h-3.5 w-3.5 text-slate-400" />}
      {label}
    </label>
    <input
      type={type}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
    />
  </div>
);
