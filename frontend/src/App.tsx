import React, { useState } from 'react';
import { AuthProvider, useAuth } from './context/AuthContext';
import { Layout, type NavTab } from './components/Layout';
import { ContactModal } from './components/ContactModal';
import { DashboardPage } from './pages/DashboardPage';
import { ScanPage } from './pages/ScanPage';
import { ContactsPage } from './pages/ContactsPage';
import { CompaniesPage } from './pages/CompaniesPage';
import { ExcelPage } from './pages/ExcelPage';
import { SettingsPage } from './pages/SettingsPage';
import type { Contact } from './types';

const AppContent: React.FC = () => {
  const { loading } = useAuth();
  const [activeTab, setActiveTab] = useState<NavTab>('dashboard');
  const [selectedContact, setSelectedContact] = useState<Contact | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const bumpRefresh = () => setRefreshKey((k) => k + 1);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="flex flex-col items-center gap-3">
          <div className="h-10 w-10 animate-spin rounded-full border-4 border-blue-200 border-t-blue-600" />
          <p className="text-sm font-semibold text-slate-600">Loading SmartCard AI...</p>
        </div>
      </div>
    );
  }

  return (
    <Layout activeTab={activeTab} onTabChange={setActiveTab}>
      {activeTab === 'dashboard' && (
        <DashboardPage onNavigate={setActiveTab} onSelectContact={setSelectedContact} />
      )}
      {activeTab === 'scan' && (
        <ScanPage onContactSaved={bumpRefresh} onSelectContact={setSelectedContact} />
      )}
      {activeTab === 'contacts' && (
        <ContactsPage
          refreshKey={refreshKey}
          onSelectContact={setSelectedContact}
          onNavigate={setActiveTab}
        />
      )}
      {activeTab === 'companies' && (
        <CompaniesPage refreshKey={refreshKey} onSelectContact={setSelectedContact} />
      )}
      {activeTab === 'excel' && <ExcelPage refreshKey={refreshKey} />}
      {activeTab === 'settings' && <SettingsPage />}

      <ContactModal
        contact={selectedContact}
        isOpen={!!selectedContact}
        onClose={() => setSelectedContact(null)}
        onSaved={() => bumpRefresh()}
        onDeleted={() => bumpRefresh()}
      />
    </Layout>
  );
};

export function App() {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  );
}

export default App;
