import React, { useEffect, useState } from 'react';
import { Building2, ChevronDown, ChevronRight, Globe, Mail, Phone, Users } from 'lucide-react';
import { api } from '../api';
import type { CompanyGroup, Contact } from '../types';

interface CompaniesPageProps {
  refreshKey: number;
  onSelectContact: (c: Contact) => void;
}

export const CompaniesPage: React.FC<CompaniesPageProps> = ({ refreshKey, onSelectContact }) => {
  const [companies, setCompanies] = useState<CompanyGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  useEffect(() => {
    setLoading(true);
    api
      .listCompanies()
      .then((res) => {
        setCompanies(res.companies);
        // Auto-expand first company if few
        if (res.companies.length > 0 && res.companies.length <= 5) {
          const initial: Record<string, boolean> = {};
          res.companies.forEach((c) => {
            initial[c.company_name] = true;
          });
          setExpanded(initial);
        }
      })
      .finally(() => setLoading(false));
  }, [refreshKey]);

  const toggle = (name: string) => {
    setExpanded((prev) => ({ ...prev, [name]: !prev[name] }));
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">Companies</h1>
        <p className="mt-1 text-sm text-slate-500">
          Company-wise contact organization across {companies.length} organization(s).
        </p>
      </div>

      {loading ? (
        <div className="h-40 animate-pulse rounded-2xl bg-slate-200" />
      ) : companies.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white py-16 text-center">
          <Building2 className="mx-auto mb-2 h-8 w-8 text-slate-300" />
          <p className="text-sm font-bold text-slate-700">No companies yet</p>
          <p className="mt-1 text-xs text-slate-500">Scanned contacts are automatically grouped by company here.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {companies.map((comp) => {
            const open = !!expanded[comp.company_name];
            return (
              <div key={comp.company_name} className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
                <button
                  type="button"
                  onClick={() => toggle(comp.company_name)}
                  className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left transition hover:bg-slate-50"
                >
                  <div className="flex min-w-0 items-center gap-3.5">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                      <Building2 className="h-5 w-5" />
                    </div>
                    <div className="min-w-0">
                      <h2 className="truncate text-base font-bold text-slate-900">{comp.company_name}</h2>
                      <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                        {comp.industry && <span className="font-medium text-indigo-600">{comp.industry}</span>}
                        {comp.gstin && <span className="font-mono">GSTIN: {comp.gstin}</span>}
                        {comp.website && (
                          <span className="inline-flex items-center gap-1">
                            <Globe className="h-3 w-3" /> {comp.website.replace(/^https?:\/\//, '')}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-3">
                    <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-3 py-1 text-xs font-bold text-slate-700">
                      <Users className="h-3.5 w-3.5 text-slate-400" /> {comp.contact_count}
                    </span>
                    {open ? (
                      <ChevronDown className="h-4 w-4 text-slate-400" />
                    ) : (
                      <ChevronRight className="h-4 w-4 text-slate-400" />
                    )}
                  </div>
                </button>

                {open && (
                  <div className="border-t border-slate-100 bg-slate-50/50 px-5 py-3">
                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                      {comp.contacts.map((c) => (
                        <button
                          key={c.id}
                          type="button"
                          onClick={() => onSelectContact(c)}
                          className="rounded-xl border border-slate-200 bg-white p-3.5 text-left transition hover:border-blue-300 hover:shadow-sm"
                        >
                          <p className="truncate text-sm font-bold text-slate-900">{c.person_name || 'Unnamed Contact'}</p>
                          {c.designation && <p className="truncate text-xs text-blue-600">{c.designation}</p>}
                          <div className="mt-2 space-y-1 text-xs text-slate-600">
                            {c.mobile_number && (
                              <p className="flex items-center gap-1.5">
                                <Phone className="h-3 w-3 text-slate-400" /> {c.mobile_number}
                              </p>
                            )}
                            {c.email && (
                              <p className="flex items-center gap-1.5 truncate">
                                <Mail className="h-3 w-3 text-slate-400" /> {c.email}
                              </p>
                            )}
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
