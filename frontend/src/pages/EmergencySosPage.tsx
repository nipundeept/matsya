import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CloudLightning,
  LifeBuoy,
  PhoneCall,
  ShieldAlert,
  Waves,
  Wrench,
} from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import {
  cancelSos,
  extractApiError,
  fetchHelplines,
  getAuthToken,
  getBrowserPosition,
  triggerSos,
  type GeoPositionState,
  type HelplineOut,
  type SosEventOut,
} from '../services/api';

// Use lucide-react valid exports (Wrench / HeartPulse / Waves / CloudLightning) cleanly
export const EmergencySosPage: React.FC = () => {
  const { lang, t, speakText } = useLanguage();
  const [coords, setCoords] = useState<GeoPositionState>({
    lat: 14.8124,
    lon: 74.129,
    source: 'fallback',
  });
  const [selectedTemplate, setSelectedTemplate] = useState<string>('');
  const [customNote, setCustomNote] = useState<string>('');
  const [activeSos, setActiveSos] = useState<SosEventOut | null>(null);
  const [helplines, setHelplines] = useState<HelplineOut[]>([]);
  const [sending, setSending] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getBrowserPosition().then((pos) => {
      if (!cancelled) setCoords(pos);
    });
    fetchHelplines(lang)
      .then((list) => {
        if (!cancelled) setHelplines(list);
      })
      .catch(() => {
        // Helplines fall back to 1554 Coast Guard notice
      });
    return () => {
      cancelled = true;
    };
  }, [lang]);

  const handleDispatchSos = async () => {
    setSending(true);
    setErrorMsg(null);
    const fullNote = [selectedTemplate, customNote.trim()].filter(Boolean).join(' — ') || undefined;

    try {
      const latestPos = await getBrowserPosition();
      setCoords(latestPos);
      // The fallback position is only for drawing maps: never report it as the boat's location.
      const hasFix = latestPos.source === 'browser';
      const sos = await triggerSos({
        lat: hasFix ? latestPos.lat : null,
        lon: hasFix ? latestPos.lon : null,
        note: fullNote,
      });
      setActiveSos(sos);
      speakText(sos.notified_contacts_count > 0 ? t.sosSentOk : t.sosNoneReached);
    } catch (err) {
      const msg = extractApiError(err);
      setActiveSos(null);
      const detail =
        !getAuthToken() || msg.includes('401')
          ? 'Sign in via WhatsApp (top header) to alert your emergency contacts.'
          : msg;
      setErrorMsg(`${t.sosFailed} ${detail}`);
      speakText(t.sosFailed);
    } finally {
      setSending(false);
    }
  };

  const handleCancelSos = async () => {
    if (!activeSos) return;
    setSending(true);
    try {
      const updated = await cancelSos(activeSos.id);
      setActiveSos(updated);
    } catch (err) {
      setErrorMsg(extractApiError(err));
    } finally {
      setSending(false);
    }
  };

  const handleTemplateSelect = (templateTitle: string) => {
    setSelectedTemplate(templateTitle);
    setCustomNote(templateTitle);
  };

  const templates = [
    {
      title: t.tplEngineTitle,
      sub: t.tplEngineSub,
      icon: Wrench,
      tone: 'border-amber-caution bg-caution-container/40 hover:bg-caution-container',
      iconClass: 'text-caution',
    },
    {
      title: t.tplMedicalTitle,
      sub: t.tplMedicalSub,
      icon: LifeBuoy,
      tone: 'border-error bg-error-container/40 hover:bg-error-container',
      iconClass: 'text-error',
    },
    {
      title: t.tplFloodTitle,
      sub: t.tplFloodSub,
      icon: Waves,
      tone: 'border-error bg-error-container/40 hover:bg-error-container',
      iconClass: 'text-error',
    },
    {
      title: t.tplStormTitle,
      sub: t.tplStormSub,
      icon: CloudLightning,
      tone: 'border-outline-variant bg-surface-container-low hover:bg-secondary-container',
      iconClass: 'text-primary',
    },
  ];

  return (
    <div className="max-w-4xl mx-auto px-gutter-md pt-gutter-lg space-y-gutter-lg">
      {/* Urgent Distress Header Card */}
      <div className="bg-error-container border-2 border-error rounded-xl p-6 text-center shadow-sm">
        <div className="w-16 h-16 rounded-full bg-error text-on-error mx-auto flex items-center justify-center shadow">
          <ShieldAlert className="w-9 h-9" aria-hidden="true" />
        </div>
        <h1 className="font-display text-headline-lg font-extrabold text-on-error-container mt-3">
          {t.sosTitle}
        </h1>
        <p className="text-body-lg text-on-error-container/90 font-semibold mt-1">
          {t.sosSubtitle}
        </p>

        <p className="mt-2 inline-block px-3 py-1 rounded-full bg-white text-on-error-container text-label-md font-bold tabular-nums">
          {t.gpsLabel}:{' '}
          {coords.source === 'browser'
            ? `${coords.lat.toFixed(4)}° N, ${coords.lon.toFixed(4)}° E`
            : t.sosNoLocation}
        </p>

        <div className="mt-4 max-w-xl mx-auto">
          <input
            type="text"
            value={customNote}
            onChange={(e) => setCustomNote(e.target.value)}
            placeholder={t.sosNotePlaceholder}
            className="w-full min-h-[48px] px-4 py-2 rounded-lg border border-error/40 bg-white text-body-md font-medium text-on-surface focus:outline-none focus:ring-2 focus:ring-error"
          />
        </div>

        <button
          type="button"
          onClick={handleDispatchSos}
          disabled={sending}
          className="mt-5 w-full max-w-md mx-auto bg-crimson-danger text-on-error font-display text-headline-md font-extrabold py-5 px-6 rounded-xl shadow-lg hover:bg-red-700 active:scale-95 transition flex items-center justify-center gap-3 min-h-[72px] disabled:opacity-70"
        >
          <ShieldAlert className="w-7 h-7" aria-hidden="true" />
          <span>{sending ? t.sosSendingBtn : t.sosSendBtn}</span>
        </button>

        {activeSos && activeSos.status === 'ACTIVE' && (
          <div
            role="alert"
            className={`mt-4 p-4 rounded-xl border-2 font-bold space-y-2 ${
              activeSos.notified_contacts_count > 0
                ? 'bg-safe-container border-safe text-on-safe-container'
                : 'bg-white border-error text-error'
            }`}
          >
            <p>
              {activeSos.notified_contacts_count > 0
                ? `${t.sosSentOk} (${activeSos.notified_contacts_count})`
                : t.sosNoneReached}
            </p>
            {activeSos.lat == null && <p className="text-body-md">{t.sosNoLocationSent}</p>}
            <p className="text-body-md font-medium">{activeSos.disclaimer}</p>
            <button
              type="button"
              onClick={handleCancelSos}
              className="mt-1 min-h-[44px] px-4 py-2 rounded-md bg-white text-primary font-label font-bold border border-outline-variant"
            >
              {t.sosCancelBtn}
            </button>
          </div>
        )}

        {activeSos && activeSos.status === 'CANCELLED' && (
          <div className="mt-4 p-3 rounded-lg bg-white border border-outline-variant text-primary font-bold">
            SOS Cancelled at {new Date(activeSos.cancelled_at || activeSos.triggered_at).toLocaleTimeString()}
            {(activeSos.cancel_notified_contacts_count ?? 0) < activeSos.notified_contacts_count && (
              <p className="text-error mt-1">{t.sosCancelNotifyFailed}</p>
            )}
          </div>
        )}

        {errorMsg && (
          <div
            role="alert"
            className="mt-4 p-3.5 rounded-lg bg-white border border-error text-error font-bold text-body-md flex items-center justify-center gap-2"
          >
            <AlertTriangle className="w-5 h-5 shrink-0" aria-hidden="true" />
            <span>{errorMsg}</span>
          </div>
        )}

        <div className="mt-4 flex flex-wrap items-center justify-center gap-3">
          <a
            href="tel:1554"
            className="inline-flex items-center gap-2 min-h-[48px] px-4 py-2 rounded-lg bg-primary text-on-primary font-label font-bold"
          >
            <PhoneCall className="w-4 h-4" aria-hidden="true" />
            <span>Call 1554 (Coast Guard)</span>
          </a>
          <p className="text-label-md text-on-error-container font-bold">{t.sosCoastGuard}</p>
        </div>
      </div>

      {/* 4 One-Tap Distress Template Buttons */}
      <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-5 shadow-sm">
        <h2 className="font-headline text-title-lg font-bold text-primary mb-4">
          {t.templatesHeading}
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-md">
          {templates.map((tpl) => {
            const IconComponent = tpl.icon;
            const isSelected = selectedTemplate === tpl.title;
            return (
              <button
                key={tpl.title}
                type="button"
                onClick={() => handleTemplateSelect(tpl.title)}
                className={`border-2 rounded-xl p-5 text-left flex items-center gap-3 transition min-h-[84px] ${
                  isSelected ? 'ring-2 ring-error ' : ''
                }${tpl.tone}`}
              >
                <IconComponent className={`w-8 h-8 shrink-0 ${tpl.iconClass}`} aria-hidden="true" />
                <div>
                  <p className="text-title-md font-bold text-on-surface">{tpl.title}</p>
                  <p className="text-body-md text-on-surface-variant">{tpl.sub}</p>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Verified Helplines from Backend */}
      {helplines.length > 0 && (
        <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-5 shadow-sm">
          <h2 className="font-headline text-title-lg font-bold text-primary mb-3">
            {t.helplinesHeading}
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {helplines.map((line) => (
              <a
                key={line.id}
                href={`tel:${line.phone_number}`}
                className="flex items-center justify-between p-4 rounded-lg border border-outline-variant hover:border-primary bg-surface-container-low min-h-[56px]"
              >
                <div>
                  <p className="font-bold text-on-surface">{line.name}</p>
                  <p className="text-label-sm text-secondary">{line.category.replace('_', ' ')}</p>
                </div>
                <span className="font-label font-extrabold text-primary tabular-nums flex items-center gap-1.5">
                  <PhoneCall className="w-4 h-4" aria-hidden="true" />
                  {line.phone_number}
                </span>
              </a>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
