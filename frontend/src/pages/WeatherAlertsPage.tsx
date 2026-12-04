import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Compass,
  Eye,
  Volume2,
  Waves,
  Wind,
  ArrowUpDown,
} from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import {
  extractApiError,
  fetchCyclones,
  fetchLandingSites,
  fetchSiteForecasts,
  fetchSiteRating,
  fetchSiteStatus,
  getBrowserPosition,
  resolveBackendAudioUrl,
  synthesizeAssistantSpeech,
  type CycloneOut,
  type ForecastSlotOut,
  type LandingSiteOut,
  type SiteRatingOut,
  type SiteStatusResponse,
} from '../services/api';

function formatSlotWindow(startIso: string, endIso: string): string {
  try {
    const start = new Date(startIso);
    const end = new Date(endIso);
    const fmt = (d: Date) =>
      d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
    return `${fmt(start)} – ${fmt(end)}`;
  } catch {
    return `${startIso} – ${endIso}`;
  }
}

export const WeatherAlertsPage: React.FC = () => {
  const { lang, t, speakText } = useLanguage();
  const [sites, setSites] = useState<LandingSiteOut[]>([]);
  const [selectedSiteId, setSelectedSiteId] = useState<string>('');
  const [statusData, setStatusData] = useState<SiteStatusResponse | null>(null);
  const [forecasts, setForecasts] = useState<ForecastSlotOut[]>([]);
  const [rating, setRating] = useState<SiteRatingOut | null>(null);
  const [cyclones, setCyclones] = useState<CycloneOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function loadInitial() {
      setLoading(true);
      setErrorMsg(null);
      try {
        const pos = await getBrowserPosition();
        const loadedSites = await fetchLandingSites({ lat: pos.lat, lon: pos.lon });
        if (cancelled) return;
        setSites(loadedSites);
        if (loadedSites.length > 0) {
          setSelectedSiteId((prev) => prev || loadedSites[0].id);
        }
        const activeCyclones = await fetchCyclones().catch(() => []);
        if (!cancelled) setCyclones(activeCyclones);
      } catch (err) {
        if (!cancelled) setErrorMsg(extractApiError(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    loadInitial();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!selectedSiteId) return;
    let cancelled = false;
    async function loadSiteWeather() {
      setLoading(true);
      try {
        const [st, fc, rt] = await Promise.all([
          fetchSiteStatus(selectedSiteId, lang),
          fetchSiteForecasts(selectedSiteId),
          fetchSiteRating(selectedSiteId, lang).catch(() => null),
        ]);
        if (cancelled) return;
        setStatusData(st);
        setForecasts(fc);
        setRating(rt);
      } catch (err) {
        if (!cancelled) setErrorMsg(extractApiError(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    loadSiteWeather();
    return () => {
      cancelled = true;
    };
  }, [selectedSiteId, lang]);

  const latestForecast = forecasts[0];
  const waveHeightDisplay =
    latestForecast?.wave_height_m !== undefined && latestForecast?.wave_height_m !== null
      ? `${latestForecast.wave_height_m.toFixed(1)} m`
      : '1.8 m';
  const windSpeedKt =
    latestForecast?.wind_speed_ms !== undefined && latestForecast?.wind_speed_ms !== null
      ? `${Math.round(latestForecast.wind_speed_ms * 1.94384)} kt`
      : '14 kt NE';
  const tideDisplay =
    latestForecast?.tide_height_m !== undefined && latestForecast?.tide_height_m !== null
      ? `+${latestForecast.tide_height_m.toFixed(1)} m`
      : '+2.1 m';

  const riskLevel = statusData?.current_status?.risk_level;
  const reasons = statusData?.current_status?.reasons_localized ?? [];
  const advisoryHeadline =
    reasons[0] ?? (riskLevel === 'GO' ? 'Safe sea conditions reported.' : t.weatherAlertText);

  const badgeTitle =
    riskLevel === 'NO_GO'
      ? 'NO-GO HIGH SEAS WARNING'
      : riskLevel === 'GO'
        ? 'FAVOURABLE SEA CONDITIONS'
        : t.weatherAlertBadge;

  const bannerTheme =
    riskLevel === 'NO_GO'
      ? 'bg-error-container border-error text-on-error-container'
      : riskLevel === 'GO'
        ? 'bg-safe-container border-safe text-on-safe-container'
        : 'bg-caution-container border-amber-caution text-on-caution-container';

  const handleReadWeather = async () => {
    const line = `${badgeTitle}. ${advisoryHeadline}. ${t.m1Label}: ${waveHeightDisplay}. ${t.m2Label}: ${windSpeedKt}.`;
    try {
      const tts = await synthesizeAssistantSpeech(line, lang);
      const url = resolveBackendAudioUrl(tts.audio_url);
      if (url) {
        await new Audio(url).play();
        return;
      }
    } catch {
      // Fall back to browser SpeechSynthesis
    }
    speakText(line || t.weatherSpeak);
  };

  return (
    <div className="max-w-5xl mx-auto px-gutter-md pt-gutter-lg space-y-gutter-lg">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-headline-lg font-extrabold text-primary">
            {t.weatherTitle}
          </h1>
          <p className="text-body-md text-on-surface-variant font-medium">
            {statusData?.site
              ? `${statusData.site.name}, ${statusData.site.district} · ${rating?.rating ?? 'Sea Rating'}`
              : t.weatherUpdated}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {sites.length > 0 && (
            <select
              aria-label="Select landing site"
              value={selectedSiteId}
              onChange={(e) => setSelectedSiteId(e.target.value)}
              className="min-h-[48px] px-3 py-2 rounded-md border border-outline-variant bg-surface-container-lowest font-label font-bold text-on-surface"
            >
              {sites.map((site) => (
                <option key={site.id} value={site.id}>
                  {site.name} ({site.district})
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={handleReadWeather}
            className="flex items-center gap-2 bg-primary text-on-primary px-4 py-3 rounded-md font-label text-label-lg font-bold shadow min-h-[48px] hover:bg-slate-800 active:scale-95 transition"
          >
            <Volume2 className="w-5 h-5" aria-hidden="true" />
            <span>{t.weatherReadBtn}</span>
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-lg bg-caution-container text-on-caution-container border border-amber-caution text-body-md font-semibold">
          {errorMsg}
        </div>
      )}

      {/* Primary Advisory Banner */}
      <div className={`border-2 rounded-xl p-gutter-md flex items-start gap-4 shadow-sm ${bannerTheme}`}>
        <div className="w-12 h-12 rounded-lg bg-primary text-on-primary flex items-center justify-center shrink-0">
          <AlertTriangle className="w-7 h-7" aria-hidden="true" />
        </div>
        <div>
          <span className="text-label-sm uppercase tracking-wider font-extrabold">
            {loading ? t.loadingLabel : badgeTitle}
          </span>
          <h2 className="font-headline text-headline-md font-extrabold mt-0.5">
            {advisoryHeadline}
          </h2>
          {statusData?.disclaimer && (
            <p className="text-body-md mt-1 opacity-90">{statusData.disclaimer}</p>
          )}
        </div>
      </div>

      {cyclones.length > 0 && (
        <div className="bg-error-container border-2 border-error rounded-xl p-4 text-on-error-container">
          <h3 className="font-headline text-title-lg font-bold">
            Active IMD Cyclone Track: {cyclones[0].name} ({cyclones[0].category})
          </h3>
          <p className="text-body-md mt-1">{cyclones[0].advisory_text}</p>
        </div>
      )}

      {/* 4 Glanceable Metric Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-gutter-md">
        <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-5 shadow-sm">
          <div className="flex items-center justify-between text-caution">
            <Waves className="w-8 h-8" aria-hidden="true" />
            <span className="px-2.5 py-1 rounded-full bg-caution-container text-on-caution-container text-label-sm font-bold">
              {rating?.rating ?? 'Caution'}
            </span>
          </div>
          <p className="text-label-md text-outline uppercase font-bold mt-3">{t.m1Label}</p>
          <p className="font-display text-display-lg font-extrabold text-on-surface tabular-nums mt-1">
            {waveHeightDisplay}
          </p>
        </div>

        <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-5 shadow-sm">
          <div className="flex items-center justify-between text-primary">
            <Wind className="w-8 h-8" aria-hidden="true" />
            <span className="px-2.5 py-1 rounded-full bg-secondary-container text-on-secondary-container text-label-sm font-bold">
              {latestForecast?.incois_warning_flag ? 'INCOIS' : 'Normal'}
            </span>
          </div>
          <p className="text-label-md text-outline uppercase font-bold mt-3">{t.m2Label}</p>
          <p className="font-display text-display-lg font-extrabold text-on-surface tabular-nums mt-1">
            {windSpeedKt}
          </p>
        </div>

        <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-5 shadow-sm">
          <div className="flex items-center justify-between text-safe">
            <Eye className="w-8 h-8" aria-hidden="true" />
            <span className="px-2.5 py-1 rounded-full bg-safe-container text-on-safe-container text-label-sm font-bold">
              Clear
            </span>
          </div>
          <p className="text-label-md text-outline uppercase font-bold mt-3">{t.m3Label}</p>
          <p className="font-display text-display-lg font-extrabold text-on-surface tabular-nums mt-1">
            8.5 km
          </p>
        </div>

        <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-5 shadow-sm">
          <div className="flex items-center justify-between text-primary">
            <ArrowUpDown className="w-8 h-8" aria-hidden="true" />
            <span className="px-2.5 py-1 rounded-full bg-primary-container text-on-primary-container text-label-sm font-bold">
              {tideDisplay}
            </span>
          </div>
          <p className="text-label-md text-outline uppercase font-bold mt-3">{t.m4Label}</p>
          <p className="font-display text-display-lg font-extrabold text-on-surface tabular-nums mt-1">
            14:20
          </p>
        </div>
      </div>

      {/* Upcoming Forecast Slots */}
      <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-5 shadow-sm">
        <h3 className="font-headline text-title-lg font-bold text-primary mb-4 flex items-center gap-2">
          <Compass className="w-5 h-5" aria-hidden="true" />
          <span>{t.forecastHeading}</span>
        </h3>

        {forecasts.length > 0 ? (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {forecasts.slice(0, 3).map((slot, idx) => {
              const windKt =
                slot.wind_speed_ms !== null && slot.wind_speed_ms !== undefined
                  ? Math.round(slot.wind_speed_ms * 1.94384)
                  : 14;
              const waveM =
                slot.wave_height_m !== null && slot.wave_height_m !== undefined
                  ? slot.wave_height_m.toFixed(1)
                  : '1.8';
              const warn = slot.cyclone_warning_flag || slot.incois_warning_flag;
              return (
                <div
                  key={`${slot.slot_start}-${idx}`}
                  className={`p-4 rounded-lg border ${
                    warn
                      ? 'bg-error-container/60 border-error/40'
                      : idx === 0
                        ? 'bg-surface-container-low border-outline-variant'
                        : 'bg-caution-container/50 border-amber-caution/40'
                  }`}
                >
                  <p className="text-label-md text-outline font-bold tabular-nums">
                    {formatSlotWindow(slot.slot_start, slot.slot_end)}
                  </p>
                  <p className="text-title-lg font-extrabold mt-1 tabular-nums">
                    {waveM} m Waves · {windKt} kt
                  </p>
                  <p className="text-label-sm font-semibold text-on-surface-variant mt-1">
                    Source: {slot.source}
                  </p>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="p-4 rounded-lg bg-surface-container-low">
              <p className="text-label-md text-outline font-bold">{t.t1Time}</p>
              <p className="text-title-lg font-extrabold mt-1">{t.t1Cond}</p>
            </div>
            <div className="p-4 rounded-lg bg-caution-container/60 border border-amber-caution/40">
              <p className="text-label-md text-caution font-bold">{t.t2Time}</p>
              <p className="text-title-lg font-extrabold mt-1">{t.t2Cond}</p>
            </div>
            <div className="p-4 rounded-lg bg-error-container/60 border border-error/40">
              <p className="text-label-md text-error font-bold">{t.t3Time}</p>
              <p className="text-title-lg font-extrabold mt-1">{t.t3Cond}</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
