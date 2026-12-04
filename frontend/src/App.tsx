import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { LanguageProvider } from './context/LanguageContext';
import { HomePage } from './pages/HomePage';
import { LiveTrackingPage } from './pages/LiveTrackingPage';
import { WeatherAlertsPage } from './pages/WeatherAlertsPage';
import { SafeRoutePage } from './pages/SafeRoutePage';
import { VoiceAssistantPage } from './pages/VoiceAssistantPage';
import { EmergencySosPage } from './pages/EmergencySosPage';
import { FishingZonesPage } from './pages/FishingZonesPage';
import { ShoreDashboardPage } from './pages/ShoreDashboardPage';

export const App: React.FC = () => {
  return (
    <LanguageProvider>
      <BrowserRouter>
        <Layout>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/live-tracking" element={<LiveTrackingPage />} />
            <Route path="/fishing-zones" element={<FishingZonesPage />} />
            <Route path="/sea-weather" element={<WeatherAlertsPage />} />
            <Route path="/safe-route" element={<SafeRoutePage />} />
            <Route path="/voice-guide" element={<VoiceAssistantPage />} />
            <Route path="/emergency-sos" element={<EmergencySosPage />} />
            <Route path="/shore-monitor" element={<ShoreDashboardPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Layout>
      </BrowserRouter>
    </LanguageProvider>
  );
};

export default App;
