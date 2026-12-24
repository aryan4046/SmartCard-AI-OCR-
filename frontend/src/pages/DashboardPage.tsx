import React, { useEffect, useState } from 'react';
import {
  Building2,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Hash,
  ScanLine,
  TrendingUp,
  Users,
} from 'lucide-react';
import { api } from '../api';
import { StatCard } from '../components/StatCard';
import type { Contact, DashboardStats } from '../types';
import type { NavTab } from '../components/Layout';

interface DashboardPageProps {
  onNavigate: (tab: NavTab) => void;
  onSelectContact: (contact: Contact) => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({ onNavigate, onSelectContact }) => {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);

  const load = async () => {
    try {
      const data = await api.dashboardStats();
      setStats(data);
    } catch {
      // handled silently on initial load
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleDownloadExcel = async () => {
    setDownloading(true);
    try {
      await api.downloadExcel(stats?.excel.filename || 'smartcard_master.xlsx');
    } finally {
      setDownloading(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-10 w-64 animate-pulse rounded-xl bg-slate-200" />
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-28 animate-pulse rounded-2xl bg-slate-200" />
          ))}
        </div>
      </div>
    );
  }

  const kpis = stats?.kpis;
  const maxTrend = Math.max(1, ...(stats?.scan_trend.map((t) => t.scans) || [1]));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">Dashboard</h1>
          <p className="mt-1 text-sm text-slate-500">Overview of your scanned visiting cards and Excel sync status.</p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <button
            type="button"
            onClick={handleDownloadExcel}
            disabled={downloading}
            className="inline-flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm font-semibold text-emerald-700 transition hover:bg-emerald-100 disabled:opacity-60"
          >
            <Download className="h-4 w-4" />
            {downloading ? 'Downloading...' : 'Master Excel'}
          </button>
          <button
            type="button"
            onClick={() => onNavigate('scan')}
            className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-700"
          >
            <ScanLine className="h-4 w-4" /> Scan New Card
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          title="Total Contacts"
          value={kpis?.total_contacts ?? 0}
          subtitle={`${kpis?.verified_count ?? 0} verified`}
          icon={Users}
          tone="blue"
        />
        <StatCard
          title="Companies"
          value={kpis?.unique_companies ?? 0}
          subtitle="Unique organizations"
          icon={Building2}
          tone="indigo"
        />
        <StatCard
          title="Scanned This Month"
          value={kpis?.scanned_this_month ?? 0}
          subtitle={`${kpis?.scanned_today ?? 0} scanned today`}
          icon={TrendingUp}
          tone="emerald"
        />
        <StatCard
          title="With GSTIN"
          value={kpis?.with_gstin ?? 0}
          subtitle={`${kpis?.with_email ?? 0} with email`}
          icon={Hash}
          tone="amber"
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* 14-day scan trend */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-slate-900">Scanning Activity (Last 14 Days)</h2>
              <p className="text-xs text-slate-500">Daily visiting cards extracted and saved</p>
            </div>
            <span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700">
              {kpis?.scanned_this_month ?? 0} this month
            </span>
          </div>
          <div className="flex h-44 items-end gap-1.5 sm:gap-2.5">
            {(stats?.scan_trend || []).map((pt) => {
              const heightPct = Math.max(pt.scans > 0 ? 12 : 4, (pt.scans / maxTrend) * 100);
              return (
                <div key={pt.date} className="group flex flex-1 flex-col items-center gap-1.5">
                  <span className="text-[10px] font-bold text-slate-500 opacity-0 transition group-hover:opacity-100">
                    {pt.scans}
                  </span>
                  <div className="flex h-32 w-full items-end rounded-lg bg-slate-50 p-0.5">
                    <div
                      style={{ height: `${heightPct}%` }}
                      className={`w-full rounded-md transition-all ${
                        pt.scans > 0 ? 'bg-gradient-to-t from-blue-600 to-indigo-500' : 'bg-slate-200'
                      }`}
                      title={`${pt.date}: ${pt.scans} scan(s)`}
                    />
                  </div>
                  <span className="text-[10px] font-medium text-slate-400">{pt.label}</span>
                </div>
              );
            })}
          </div>
        </div>

        {/* Master Excel Sync Card + Languages */}
        <div className="flex flex-col gap-5">
          <div className="rounded-2xl border border-emerald-200 bg-gradient-to-br from-emerald-50 to-teal-50 p-5 shadow-sm">
            <div className="flex items-start justify-between">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-600 text-white shadow-sm">
                <FileSpreadsheet className="h-5 w-5" />
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-1 text-[11px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
                <CheckCircle2 className="h-3 w-3" /> Auto-Sync Active
              </span>
            </div>
            <h3 className="mt-3 text-base font-bold text-slate-900">Master Excel Workbook</h3>
            <p className="mt-1 truncate text-xs font-medium text-slate-600">{stats?.excel.filename || 'smartcard_master.xlsx'}</p>
            <p className="mt-1 text-[11px] text-slate-500">
              Last synced:{' '}
              {stats?.excel.last_synced_at
                ? new Date(stats.excel.last_synced_at).toLocaleString()
                : 'Ready on first save'}
            </p>
            <button
              type="button"
              onClick={() => onNavigate('excel')}
              className="mt-4 w-full rounded-xl bg-emerald-600 py-2 text-xs font-semibold text-white transition hover:bg-emerald-700"
            >
              Open Workbook Preview
            </button>
          </div>

          <div className="flex-1 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-sm font-bold text-slate-900">Detected Languages</h3>
            <div className="mt-3 space-y-2.5">
              {(stats?.languages || []).length === 0 ? (
                <p className="text-xs text-slate-400">Scan cards to see English, Gujarati & Hindi breakdown.</p>
              ) : (
                stats!.languages.map((lang) => (
                  <div key={lang.name} className="flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-700">{lang.name}</span>
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-bold text-slate-700">
                      {lang.count}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Row: Recent Scans & Top Industries */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900">Recent Scans</h2>
            <button
              type="button"
              onClick={() => onNavigate('contacts')}
              className="text-xs font-semibold text-blue-600 hover:underline"
            >
              View all contacts →
            </button>
          </div>
          {(stats?.recent_contacts || []).length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 py-10 text-center">
              <ScanLine className="mb-2 h-8 w-8 text-slate-300" />
              <p className="text-sm font-semibold text-slate-700">No visiting cards scanned yet</p>
              <p className="mt-1 text-xs text-slate-500">Scan your first card to populate your database and master Excel file.</p>
              <button
                type="button"
                onClick={() => onNavigate('scan')}
                className="mt-4 rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
              >
                Scan First Card
              </button>
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {stats!.recent_contacts.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => onSelectContact(c)}
                  className="flex w-full items-center justify-between gap-4 py-3 text-left transition hover:bg-slate-50 rounded-lg px-2 -mx-2"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-sm font-bold text-blue-700">
                      {(c.person_name || c.company_name || '?').slice(0, 1).toUpperCase()}
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-900">
                        {c.person_name || c.company_name || 'Unnamed Contact'}
                      </p>
                      <p className="truncate text-xs text-slate-500">
                        {[c.designation, c.company_name].filter(Boolean).join(' · ') || c.mobile_number || c.email}
                      </p>
                    </div>
                  </div>
                  <div className="hidden shrink-0 text-right sm:block">
                    <p className="text-xs font-medium text-slate-700">{c.mobile_number || c.email}</p>
                    <p className="text-[11px] text-slate-400">{c.scan_date}</p>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="mb-4 text-base font-bold text-slate-900">Top Industries</h2>
          {(stats?.industries || []).length === 0 ? (
            <p className="text-xs text-slate-400">Industries appear automatically as you scan cards.</p>
          ) : (
            <div className="space-y-3">
              {stats!.industries.map((ind) => {
                const total = Math.max(1, kpis?.total_contacts || 1);
                const pct = Math.round((ind.count / total) * 100);
                return (
                  <div key={ind.name}>
                    <div className="mb-1 flex items-center justify-between text-xs">
                      <span className="truncate font-medium text-slate-700">{ind.name}</span>
                      <span className="font-bold text-slate-900">
                        {ind.count} <span className="font-normal text-slate-400">({pct}%)</span>
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full rounded-full bg-indigo-500" style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
