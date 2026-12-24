import React, { useCallback, useEffect, useState } from 'react';
import {
  Building2,
  Download,
  LayoutGrid,
  List,
  Mail,
  Phone,
  Search,
  Trash2,
  CheckCircle2,
  ScanLine,
} from 'lucide-react';
import { api } from '../api';
import type { Contact } from '../types';
import type { NavTab } from '../components/Layout';

interface ContactsPageProps {
  refreshKey: number;
  onSelectContact: (c: Contact) => void;
  onNavigate: (tab: NavTab) => void;
}

export const ContactsPage: React.FC<ContactsPageProps> = ({
  refreshKey,
  onSelectContact,
  onNavigate,
}) => {
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [facets, setFacets] = useState<{ companies: string[]; industries: string[]; languages: string[] }>({
    companies: [],
    industries: [],
    languages: [],
  });
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [company, setCompany] = useState('');
  const [industry, setIndustry] = useState('');
  const [language, setLanguage] = useState('');
  const [hasGstin, setHasGstin] = useState('');
  const [sort, setSort] = useState('newest');
  const [viewMode, setViewMode] = useState<'table' | 'grid'>(() =>
    typeof window !== 'undefined' && window.innerWidth < 768 ? 'grid' : 'table'
  );
  const [selectedIds, setSelectedIds] = useState<number[]>([]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.listContacts({ search, company, industry, language, has_gstin: hasGstin, sort });
      setContacts(res.contacts);
      setFacets(res.facets);
    } finally {
      setLoading(false);
    }
  }, [search, company, industry, language, hasGstin, sort]);

  useEffect(() => {
    const timer = setTimeout(load, 200);
    return () => clearTimeout(timer);
  }, [load, refreshKey]);

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleBulkDelete = async () => {
    if (!selectedIds.length) return;
    if (!window.confirm(`Delete ${selectedIds.length} selected contact(s)? Your Master Excel file will update automatically.`)) {
      return;
    }
    await api.bulkDeleteContacts(selectedIds);
    setSelectedIds([]);
    load();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">Contacts</h1>
          <p className="mt-1 text-sm text-slate-500">{contacts.length} contact(s) in your workspace</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {selectedIds.length > 0 && (
            <button
              type="button"
              onClick={handleBulkDelete}
              className="inline-flex items-center gap-1.5 rounded-xl bg-red-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-red-700"
            >
              <Trash2 className="h-3.5 w-3.5" /> Delete ({selectedIds.length})
            </button>
          )}
          <button
            type="button"
            onClick={() => api.downloadExcel()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-700 hover:bg-emerald-100"
          >
            <Download className="h-3.5 w-3.5" /> Export Excel
          </button>
          <button
            type="button"
            onClick={() => onNavigate('scan')}
            className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-700"
          >
            <ScanLine className="h-3.5 w-3.5" /> Scan Card
          </button>
        </div>
      </div>

      {/* Filters Toolbar */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <div className="relative lg:col-span-2">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search name, company, phone, GSTIN..."
              className="w-full rounded-xl border border-slate-200 py-2 pl-9 pr-3 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            />
          </div>

          <select
            value={company}
            onChange={(e) => setCompany(e.target.value)}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700 focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Companies</option>
            {facets.companies.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>

          <select
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700 focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Industries</option>
            {facets.industries.map((ind) => (
              <option key={ind} value={ind}>{ind}</option>
            ))}
          </select>

          <select
            value={hasGstin}
            onChange={(e) => setHasGstin(e.target.value)}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700 focus:border-blue-500 focus:outline-none"
          >
            <option value="">GSTIN: Any</option>
            <option value="true">Has GSTIN</option>
            <option value="false">No GSTIN</option>
          </select>

          <div className="flex items-center gap-2">
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700 focus:border-blue-500 focus:outline-none"
            >
              <option value="newest">Newest</option>
              <option value="oldest">Oldest</option>
              <option value="name_asc">Name A–Z</option>
              <option value="company_asc">Company A–Z</option>
            </select>
            <div className="flex rounded-xl border border-slate-200 bg-slate-50 p-0.5">
              <button
                type="button"
                onClick={() => setViewMode('table')}
                className={`rounded-lg p-1.5 ${viewMode === 'table' ? 'bg-white text-blue-600 shadow-sm' : 'text-slate-400'}`}
                title="Table view"
              >
                <List className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setViewMode('grid')}
                className={`rounded-lg p-1.5 ${viewMode === 'grid' ? 'bg-white text-blue-600 shadow-sm' : 'text-slate-400'}`}
                title="Card grid view"
              >
                <LayoutGrid className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
        {facets.languages.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-semibold text-slate-400">Language:</span>
            <button
              type="button"
              onClick={() => setLanguage('')}
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                !language ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              All
            </button>
            {facets.languages.map((l) => (
              <button
                key={l}
                type="button"
                onClick={() => setLanguage(l)}
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                  language === l ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {l}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Results */}
      {loading ? (
        <div className="h-48 animate-pulse rounded-2xl bg-slate-200" />
      ) : contacts.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white py-16 text-center">
          <p className="text-base font-bold text-slate-700">No contacts found</p>
          <p className="mt-1 text-xs text-slate-500">Try clearing filters or scan a new visiting card.</p>
        </div>
      ) : viewMode === 'grid' ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {contacts.map((c) => (
            <div
              key={c.id}
              onClick={() => onSelectContact(c)}
              className="cursor-pointer rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-blue-300 hover:shadow-md"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <h3 className="truncate text-base font-bold text-slate-900">
                    {c.person_name || c.company_name || 'Unnamed Contact'}
                  </h3>
                  {c.designation && <p className="truncate text-xs font-medium text-blue-600">{c.designation}</p>}
                </div>
                {c.is_verified && <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" />}
              </div>
              {c.company_name && (
                <p className="mt-2 flex items-center gap-1.5 truncate text-xs font-semibold text-slate-700">
                  <Building2 className="h-3.5 w-3.5 text-slate-400" /> {c.company_name}
                </p>
              )}
              <div className="mt-3 space-y-1 text-xs text-slate-600">
                {c.mobile_number && (
                  <p className="flex items-center gap-1.5">
                    <Phone className="h-3.5 w-3.5 text-slate-400" /> {c.mobile_number}
                  </p>
                )}
                {c.email && (
                  <p className="flex items-center gap-1.5 truncate">
                    <Mail className="h-3.5 w-3.5 text-slate-400" /> {c.email}
                  </p>
                )}
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-1.5">
                {c.industry && (
                  <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold text-indigo-700">
                    {c.industry}
                  </span>
                )}
                {c.gstin && (
                  <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-700">
                    GSTIN
                  </span>
                )}
                <span className="ml-auto text-[10px] text-slate-400">{c.scan_date}</span>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="w-10 px-4 py-3">
                    <input
                      type="checkbox"
                      checked={selectedIds.length === contacts.length && contacts.length > 0}
                      onChange={(e) => setSelectedIds(e.target.checked ? contacts.map((c) => c.id) : [])}
                      className="rounded border-slate-300"
                    />
                  </th>
                  <th className="px-4 py-3">Person</th>
                  <th className="px-4 py-3">Company & Industry</th>
                  <th className="px-4 py-3">Contact</th>
                  <th className="px-4 py-3">GSTIN</th>
                  <th className="px-4 py-3">Scan Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {contacts.map((c) => (
                  <tr
                    key={c.id}
                    className="cursor-pointer transition hover:bg-blue-50/40"
                    onClick={() => onSelectContact(c)}
                  >
                    <td className="px-4 py-3" onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(c.id)}
                        onChange={() => toggleSelect(c.id)}
                        className="rounded border-slate-300"
                      />
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-900">{c.person_name || '—'}</p>
                      <p className="text-xs text-slate-500">{c.designation}</p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-800">{c.company_name || '—'}</p>
                      {c.industry && (
                        <span className="inline-block rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold text-indigo-700">
                          {c.industry}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <p className="text-xs font-medium text-slate-700">{c.mobile_number}</p>
                      <p className="text-xs text-slate-500">{c.email}</p>
                    </td>
                    <td className="px-4 py-3">
                      <span className="font-mono text-xs text-slate-600">{c.gstin || '—'}</span>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">{c.scan_date}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
