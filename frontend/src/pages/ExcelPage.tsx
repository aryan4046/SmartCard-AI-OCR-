import React, { useEffect, useState } from 'react';
import { CheckCircle2, Download, FileSpreadsheet, RefreshCw } from 'lucide-react';
import { api } from '../api';
import type { ExcelStatus } from '../types';

interface ExcelPageProps {
  refreshKey: number;
}

export const ExcelPage: React.FC<ExcelPageProps> = ({ refreshKey }) => {
  const [status, setStatus] = useState<ExcelStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [rebuilding, setRebuilding] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const data = await api.excelStatus();
      setStatus(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshKey]);

  const handleRebuild = async () => {
    setRebuilding(true);
    setMessage(null);
    try {
      const res = await api.rebuildExcel();
      setMessage(`Rebuilt ${res.filename} with ${res.contact_count} contact(s).`);
      await load();
    } finally {
      setRebuilding(false);
    }
  };

  const handleDownload = async () => {
    setDownloading(true);
    try {
      await api.downloadExcel(status?.filename || 'smartcard_master.xlsx');
    } finally {
      setDownloading(false);
    }
  };

  const formatBytes = (bytes: number) => {
    if (!bytes) return '0 KB';
    if (bytes < 1024) return `${bytes} B`;
    return `${(bytes / 1024).toFixed(1)} KB`;
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">Master Excel Workbook</h1>
          <p className="mt-1 text-sm text-slate-500">
            Automatically updated after every contact scan, edit, or deletion — powered by OpenPyXL.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <button
            type="button"
            onClick={handleRebuild}
            disabled={rebuilding}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${rebuilding ? 'animate-spin' : ''}`} />
            {rebuilding ? 'Rebuilding...' : 'Force Sync'}
          </button>
          <button
            type="button"
            onClick={handleDownload}
            disabled={downloading}
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-emerald-700 disabled:opacity-60"
          >
            <Download className="h-4 w-4" />
            {downloading ? 'Downloading...' : 'Download Latest .xlsx'}
          </button>
        </div>
      </div>

      {message && (
        <div className="flex items-center gap-2 rounded-xl bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800 ring-1 ring-emerald-200">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" /> {message}
        </div>
      )}

      {loading ? (
        <div className="h-36 animate-pulse rounded-2xl bg-slate-200" />
      ) : (
        <>
          {/* Workbook Summary Banner */}
          <div className="grid grid-cols-1 gap-4 rounded-2xl border border-emerald-200 bg-gradient-to-br from-emerald-50 to-teal-50 p-5 sm:grid-cols-4">
            <div className="sm:col-span-2">
              <div className="flex items-center gap-3">
                <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-600 text-white shadow-sm">
                  <FileSpreadsheet className="h-6 w-6" />
                </div>
                <div className="min-w-0">
                  <p className="truncate text-sm font-bold text-slate-900">{status?.filename}</p>
                  <p className="text-xs text-emerald-700">
                    Sheets: {(status?.sheets || ['Contacts', 'Summary', 'Companies']).join(' · ')}
                  </p>
                </div>
              </div>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Rows Synced</p>
              <p className="mt-1 text-2xl font-extrabold text-slate-900">{status?.total_contacts ?? 0}</p>
              <p className="text-xs text-slate-500">{formatBytes(status?.size_bytes || 0)}</p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Last Auto-Sync</p>
              <p className="mt-1 text-sm font-bold text-slate-900">
                {status?.last_synced_at ? new Date(status.last_synced_at).toLocaleString() : 'Not synced yet'}
              </p>
              <p className="text-xs text-emerald-700">Live & up to date</p>
            </div>
          </div>

          {/* Live Preview Table */}
          <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <h2 className="text-sm font-bold text-slate-900">Live Workbook Preview (Contacts Sheet)</h2>
              <span className="text-xs text-slate-500">Showing latest {status?.preview.length ?? 0} row(s)</span>
            </div>
            {(status?.preview || []).length === 0 ? (
              <div className="py-12 text-center text-sm text-slate-500">
                No rows in the workbook yet. Scan and save your first visiting card to see it appear here instantly!
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[980px] text-left text-xs">
                  <thead className="bg-slate-900 text-white">
                    <tr>
                      <th className="px-3 py-2.5">ID</th>
                      <th className="px-3 py-2.5">Person Name</th>
                      <th className="px-3 py-2.5">Designation</th>
                      <th className="px-3 py-2.5">Company</th>
                      <th className="px-3 py-2.5">Mobile</th>
                      <th className="px-3 py-2.5">Email</th>
                      <th className="px-3 py-2.5">Industry</th>
                      <th className="px-3 py-2.5">GSTIN</th>
                      <th className="px-3 py-2.5">Scan Date</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {status!.preview.map((c, idx) => (
                      <tr key={c.id} className={idx % 2 === 1 ? 'bg-slate-50' : 'bg-white'}>
                        <td className="px-3 py-2 font-mono text-slate-500">{c.id}</td>
                        <td className="px-3 py-2 font-semibold text-slate-900">{c.person_name}</td>
                        <td className="px-3 py-2 text-slate-600">{c.designation}</td>
                        <td className="px-3 py-2 font-medium text-slate-800">{c.company_name}</td>
                        <td className="px-3 py-2 text-slate-700">{c.mobile_number}</td>
                        <td className="px-3 py-2 text-blue-600">{c.email}</td>
                        <td className="px-3 py-2 text-slate-600">{c.industry}</td>
                        <td className="px-3 py-2 font-mono text-slate-600">{c.gstin}</td>
                        <td className="px-3 py-2 text-slate-500">{c.scan_date}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
};
