import type {
  CompanyGroup,
  Contact,
  DashboardStats,
  DuplicateMatch,
  ExcelStatus,
  ExtractedCard,
  HealthStatus,
  User,
} from './types';

const TOKEN_KEY = 'smartcard_ai_token';

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export function withTokenQuery(url: string | null): string | null {
  if (!url) return null;
  const token = getStoredToken();
  if (!token) return url;
  const sep = url.includes('?') ? '&' : '?';
  return `${url}${sep}token=${encodeURIComponent(token)}`;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has('Content-Type') && options.body) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) {
        message = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // ignore json parse error
    }
    throw new Error(message);
  }
  return res.json();
}

export const api = {
  health: () => request<HealthStatus>('/api/health'),

  saveGroqKey: (payload: { api_key: string; model?: string }) =>
    request<{ status: string; groq_configured: boolean; model: string }>('/api/settings/groq-key', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  saveGeminiKey: (payload: { api_key: string; model?: string }) =>
    request<{ status: string; gemini_configured: boolean; model: string }>('/api/settings/gemini-key', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  saveAiKey: (payload: { api_key: string; model?: string }) =>
    request<{ status: string; openai_configured: boolean; model: string }>('/api/settings/ai-key', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  register: (payload: { full_name: string; email: string; password: string; workspace_name?: string }) =>
    request<{ access_token: string; user: User }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  login: (payload: { email: string; password: string }) =>
    request<{ access_token: string; user: User }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  me: () => request<User>('/api/auth/me'),

  updateWorkspace: (payload: { workspace_name: string; full_name?: string }) =>
    request<User>('/api/auth/workspace', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  changePassword: (payload: { current_password: string; new_password: string }) =>
    request<{ message: string }>('/api/auth/change-password', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  extractCard: (formData: FormData) =>
    request<{
      extracted: ExtractedCard;
      duplicates: DuplicateMatch[];
      warnings: string[];
      capabilities: Record<string, unknown>;
    }>('/api/scan/extract', {
      method: 'POST',
      body: formData,
    }),

  autoScanAndSave: (formData: FormData) =>
    request<{
      saved: boolean;
      contact: Contact | null;
      excel_sync: { last_synced_at: string; contact_count: number; filename: string } | null;
      extracted: ExtractedCard;
      duplicates: DuplicateMatch[];
      warnings: string[];
      capabilities: Record<string, unknown>;
    }>('/api/scan/auto-save', {
      method: 'POST',
      body: formData,
    }),

  parseText: (front_text: string, back_text: string) =>
    request<{ extracted: ExtractedCard; duplicates: DuplicateMatch[] }>('/api/scan/parse-text', {
      method: 'POST',
      body: JSON.stringify({ front_text, back_text }),
    }),

  listContacts: (params: {
    search?: string;
    company?: string;
    industry?: string;
    language?: string;
    has_gstin?: string;
    sort?: string;
  }) => {
    const q = new URLSearchParams();
    if (params.search) q.set('search', params.search);
    if (params.company) q.set('company', params.company);
    if (params.industry) q.set('industry', params.industry);
    if (params.language) q.set('language', params.language);
    if (params.has_gstin === 'true' || params.has_gstin === 'false') q.set('has_gstin', params.has_gstin);
    if (params.sort) q.set('sort', params.sort);
    const qs = q.toString();
    return request<{
      contacts: Contact[];
      total: number;
      facets: { companies: string[]; industries: string[]; languages: string[] };
    }>(`/api/contacts${qs ? `?${qs}` : ''}`);
  },

  listCompanies: () => request<{ companies: CompanyGroup[]; total_companies: number }>('/api/contacts/companies'),

  createContact: (payload: Partial<Contact>) =>
    request<{ contact: Contact; excel_sync: { last_synced_at: string; contact_count: number; filename: string } }>(
      '/api/contacts',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),

  updateContact: (id: number, payload: Partial<Contact>) =>
    request<{ contact: Contact; excel_sync: { last_synced_at: string; contact_count: number; filename: string } }>(
      `/api/contacts/${id}`,
      {
        method: 'PUT',
        body: JSON.stringify(payload),
      }
    ),

  deleteContact: (id: number) =>
    request<{ deleted_id: number; excel_sync: { last_synced_at: string; contact_count: number } }>(
      `/api/contacts/${id}`,
      { method: 'DELETE' }
    ),

  bulkDeleteContacts: (ids: number[]) =>
    request<{ deleted_count: number }>('/api/contacts/bulk-delete', {
      method: 'POST',
      body: JSON.stringify({ ids }),
    }),

  checkDuplicates: (payload: {
    person_name: string;
    company_name: string;
    mobile_number: string;
    email: string;
    exclude_contact_id?: number;
  }) =>
    request<{ duplicates: DuplicateMatch[]; has_duplicates: boolean }>('/api/contacts/check-duplicates', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  dashboardStats: () => request<DashboardStats>('/api/dashboard/stats'),

  excelStatus: () => request<ExcelStatus>('/api/excel/status'),

  rebuildExcel: () =>
    request<{ message: string; filename: string; contact_count: number; last_synced_at: string }>('/api/excel/rebuild', {
      method: 'POST',
    }),

  downloadExcel: async (fallbackFilename = 'smartcard_master.xlsx') => {
    const token = getStoredToken();
    const res = await fetch('/api/excel/download', {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new Error('Failed to download master Excel file.');
    }
    const blob = await res.blob();
    const disposition = res.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : fallbackFilename;

    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
