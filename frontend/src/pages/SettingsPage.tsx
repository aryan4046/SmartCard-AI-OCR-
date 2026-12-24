import React, { useEffect, useState } from 'react';
import { CheckCircle2, Database, KeyRound, Languages, Save, Sparkles, XCircle } from 'lucide-react';
import { api } from '../api';
import { useAuth } from '../context/AuthContext';
import type { HealthStatus } from '../types';

export const SettingsPage: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const [health, setHealth] = useState<HealthStatus | null>(null);

  const [workspaceName, setWorkspaceName] = useState(user?.workspace_name || '');
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [wsSaved, setWsSaved] = useState<string | null>(null);
  const [wsError, setWsError] = useState<string | null>(null);

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [pwMsg, setPwMsg] = useState<string | null>(null);
  const [pwError, setPwError] = useState<string | null>(null);

  const [apiKey, setApiKey] = useState('');
  const [aiModel, setAiModel] = useState('gpt-4o-mini');
  const [aiMsg, setAiMsg] = useState<string | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);
  const [savingAi, setSavingAi] = useState(false);

  const handleSaveAiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    setAiMsg(null);
    setAiError(null);
    setSavingAi(true);
    try {
      const res = await api.saveAiKey({ api_key: apiKey, model: aiModel });
      setAiMsg(`Vision AI activated (${res.model})! English, Gujarati & Hindi card reading is now live.`);
      setApiKey('');
      const updated = await api.health();
      setHealth(updated);
    } catch (err: unknown) {
      setAiError(err instanceof Error ? err.message : 'Failed to save API key.');
    } finally {
      setSavingAi(false);
    }
  };

  useEffect(() => {
    api.health().then(setHealth).catch(() => {});
  }, []);

  const handleSaveWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    setWsSaved(null);
    setWsError(null);
    try {
      await api.updateWorkspace({ workspace_name: workspaceName, full_name: fullName });
      await refreshUser();
      setWsSaved('Workspace details updated and Master Excel banner synced.');
    } catch (err: unknown) {
      setWsError(err instanceof Error ? err.message : 'Failed to update workspace.');
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwMsg(null);
    setPwError(null);
    try {
      const res = await api.changePassword({ current_password: currentPassword, new_password: newPassword });
      setPwMsg(res.message);
      setCurrentPassword('');
      setNewPassword('');
    } catch (err: unknown) {
      setPwError(err instanceof Error ? err.message : 'Failed to change password.');
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">Settings & Integrations</h1>
        <p className="mt-1 text-sm text-slate-500">
          Manage your workspace profile, security, and check live AI, OCR & database engine status.
        </p>
      </div>

      {/* Live System Status */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-4 text-base font-bold text-slate-900">System Engine Status</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <StatusTile
            icon={Database}
            title="Database"
            active={!!health}
            detail={health ? `${health.database.toUpperCase()} active` : 'Checking...'}
          />
          <StatusTile
            icon={Sparkles}
            title="OpenAI Vision AI"
            active={!!health?.ai.openai_configured}
            detail={health?.ai.openai_configured ? `${health.ai.model} ready` : 'Add OPENAI_API_KEY in .env'}
          />
          <StatusTile
            icon={Languages}
            title="Tesseract OCR (Offline)"
            active={!!health?.ocr.tesseract}
            detail={
              health?.ocr.tesseract
                ? `Active: ${(health.ocr.tesseract_languages || []).join(', ').toUpperCase()}`
                : 'Install Tesseract + eng/guj/hin'
            }
          />
          <StatusTile
            icon={Languages}
            title="Windows OCR Fallback"
            active={!!health?.ocr.windows_ocr}
            detail={health?.ocr.windows_ocr ? 'Active & ready (English)' : 'Windows 10/11 only'}
          />
        </div>
        <form onSubmit={handleSaveAiKey} className="mt-4 rounded-xl border border-blue-200 bg-blue-50/70 p-4">
          <p className="text-xs font-bold text-blue-900">
            {health?.ai.openai_configured
              ? 'Update OpenAI Vision Key (Gujarati, Hindi & English Active)'
              : 'Activate High-Accuracy English, Gujarati (ગુજરાતી) & Hindi (हिन्दी) AI Scanning'}
          </p>
          <p className="mt-1 text-[11px] text-blue-800">
            Built-in Windows OCR only reads English. Paste your OpenAI API key below to extract Gujarati, Hindi, colored cards, and stylized fonts accurately — saves directly to <code className="rounded bg-blue-100 px-1 font-mono">backend/.env</code> and activates immediately.
          </p>
          {aiMsg && <p className="mt-2 rounded-lg bg-emerald-100 px-3 py-2 text-xs font-semibold text-emerald-800">{aiMsg}</p>}
          {aiError && <p className="mt-2 rounded-lg bg-red-100 px-3 py-2 text-xs font-semibold text-red-700">{aiError}</p>}
          <div className="mt-3 flex flex-col gap-2 sm:flex-row">
            <input
              type="password"
              required
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="sk-..."
              className="flex-1 rounded-xl border border-blue-200 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
            <select
              value={aiModel}
              onChange={(e) => setAiModel(e.target.value)}
              className="rounded-xl border border-blue-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 focus:border-blue-500 focus:outline-none"
            >
              <option value="gpt-4o-mini">gpt-4o-mini (Fast & Accurate)</option>
              <option value="gpt-4o">gpt-4o (Highest Gujarati/Hindi Accuracy)</option>
            </select>
            <button
              type="submit"
              disabled={savingAi}
              className="rounded-xl bg-blue-600 px-4 py-2 text-xs font-bold text-white hover:bg-blue-700 disabled:opacity-60"
            >
              {savingAi ? 'Saving...' : 'Activate AI'}
            </button>
          </div>
        </form>
      </div>

      {/* Workspace Profile */}
      <form onSubmit={handleSaveWorkspace} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-4 text-base font-bold text-slate-900">Workspace Profile</h2>
        {wsSaved && <p className="mb-3 rounded-lg bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-700">{wsSaved}</p>}
        {wsError && <p className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-xs font-medium text-red-700">{wsError}</p>}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Full Name</label>
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Workspace Name</label>
            <input
              type="text"
              value={workspaceName}
              onChange={(e) => setWorkspaceName(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>
        <button
          type="submit"
          className="mt-4 inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
        >
          <Save className="h-4 w-4" /> Save Profile
        </button>
      </form>

      {/* Security */}
      <form onSubmit={handleChangePassword} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-4 flex items-center gap-2 text-base font-bold text-slate-900">
          <KeyRound className="h-4 w-4 text-slate-400" /> Change Password
        </h2>
        {pwMsg && <p className="mb-3 rounded-lg bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-700">{pwMsg}</p>}
        {pwError && <p className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-xs font-medium text-red-700">{pwError}</p>}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Current Password</label>
            <input
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">New Password</label>
            <input
              type="password"
              required
              minLength={6}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>
        <button
          type="submit"
          className="mt-4 rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
        >
          Update Password
        </button>
      </form>
    </div>
  );
};

const StatusTile: React.FC<{
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  active: boolean;
  detail: string;
}> = ({ icon: Icon, title, active, detail }) => (
  <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
    <div className="flex items-center justify-between">
      <Icon className="h-4 w-4 text-slate-500" />
      {active ? (
        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
      ) : (
        <XCircle className="h-4 w-4 text-slate-400" />
      )}
    </div>
    <p className="mt-2 text-xs font-bold text-slate-900">{title}</p>
    <p className="mt-0.5 text-[11px] text-slate-500">{detail}</p>
  </div>
);
