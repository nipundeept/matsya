import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { MapContainer, Marker, Polyline, Polygon, Popup, TileLayer } from 'react-leaflet';
import { Anchor, CheckCircle2, Compass, Navigation, Volume2 } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import {
  computeSafeRoute,
  extractApiError,
  fetchSafeLocations,
  getBrowserPosition,
  resolveBackendAudioUrl,
  synthesizeAssistantSpeech,
  type GeoPositionState,
  type SafeLocationOut,
  type SafeRouteOut,
} from '../services/api';
import { createBoatDivIcon, createHarbourDivIcon } from '../components/CoastalIcons';

const FALLBACK_HARBOURS: SafeLocationOut[] = [
  {
    id: 'karwar-default',
    name: 'Karwar Harbour',
    location_type: 'HARBOUR',
    lat: 14.8136,
    lon: 74.1295,
    facilities: { status: 'Calm Entry · Open' },
  },
  {
    id: 'belekeri-default',
    name: 'Belekeri Jetty',
    location_type: 'HARBOUR',
    lat: 14.707,
    lon: 74.267,
    facilities: { status: 'Moderate Swell · Open' },
  },
  {
    id: 'tadri-default',
    name: 'Tadri Port',
    location_type: 'HARBOUR',
    lat: 14.521,
    lon: 74.357,
    facilities: { status: 'Protected Basin · Open' },
  },
];

// Hazard polygon overlay avoiding shallow rocks/reef
const SHALLOW_REEF_POLY: [number, number][] = [
  [14.828, 74.055],
  [14.842, 74.085],
  [14.808, 74.095],
  [14.798, 74.065],
];

export const SafeRoutePage: React.FC = () => {
  const { lang, t, speakText, stopSpeech } = useLanguage();
  const [coords, setCoords] = useState<GeoPositionState>({
    lat: 14.785,
    lon: 74.015,
    source: 'fallback',
  });
  const [harbours, setHarbours] = useState<SafeLocationOut[]>([]);
  const [selectedHarbourId, setSelectedHarbourId] = useState<string>('');
  const [routeResult, setRouteResult] = useState<SafeRouteOut | null>(null);
  const [voiceActive, setVoiceActive] = useState(false);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadRoute = useCallback(async (lat: number, lon: number) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [locs, computed] = await Promise.all([
        fetchSafeLocations(lang),
        computeSafeRoute({ lat, lon, prefer_type: 'HARBOUR' }),
      ]);
      const list = locs.length > 0 ? locs : FALLBACK_HARBOURS;
      setHarbours(list);
      setRouteResult(computed);
      setSelectedHarbourId(computed.nearest_safe_location.id);
    } catch (err) {
      setHarbours(FALLBACK_HARBOURS);
      setSelectedHarbourId(FALLBACK_HARBOURS[0].id);
      setErrorMsg(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, [lang]);

  useEffect(() => {
    let cancelled = false;
    getBrowserPosition().then((pos) => {
      if (cancelled) return;
      setCoords(pos);
      loadRoute(pos.lat, pos.lon);
    });
    return () => {
      cancelled = true;
    };
  }, [loadRoute]);

  const activeHarbour = useMemo(() => {
    const pool = harbours.length > 0 ? harbours : FALLBACK_HARBOURS;
    return pool.find((h) => h.id === selectedHarbourId) ?? routeResult?.nearest_safe_location ?? pool[0];
  }, [harbours, selectedHarbourId, routeResult]);

  const polylinePositions = useMemo<[number, number][]>(() => {
    const raw =
      routeResult?.route_geojson?.coordinates ?? routeResult?.route_geojson?.geometry?.coordinates;
    if (raw && raw.length >= 2 && selectedHarbourId === routeResult?.nearest_safe_location?.id) {
      return raw.map(([lon, lat]) => [lat, lon]);
    }
    if (activeHarbour) {
      return [
        [coords.lat, coords.lon],
        [
          Number(((coords.lat + activeHarbour.lat) / 2 - 0.012).toFixed(4)),
          Number(((coords.lon + activeHarbour.lon) / 2 + 0.008).toFixed(4)),
        ],
        [activeHarbour.lat, activeHarbour.lon],
      ];
    }
    return [
      [coords.lat, coords.lon],
      [14.8136, 74.1295],
    ];
  }, [routeResult, selectedHarbourId, activeHarbour, coords]);

  const summaryHeadline = routeResult
    ? `To ${routeResult.nearest_safe_location.name} · ${routeResult.distance_km.toFixed(1)} km · ${Math.round(routeResult.bearing_deg)}°`
    : t.routeBannerTitle;

  const handleToggleVoiceGuidance = async () => {
    if (voiceActive) {
      stopSpeech();
      setVoiceActive(false);
      return;
    }
    setVoiceActive(true);
    const speakMessage = routeResult
      ? `Safe route to ${routeResult.nearest_safe_location.name} is ${routeResult.distance_km.toFixed(1)} kilometers at bearing ${Math.round(routeResult.bearing_deg)} degrees.`
      : t.routeSpeak;

    try {
      const tts = await synthesizeAssistantSpeech(speakMessage, lang);
      const url = resolveBackendAudioUrl(tts.audio_url);
      if (url) {
        const audio = new Audio(url);
        audio.onended = () => setVoiceActive(false);
        await audio.play();
        return;
      }
    } catch {
      // Fallback to SpeechSynthesis
    }
    speakText(speakMessage);
  };

  return (
    <div className="max-w-5xl mx-auto px-gutter-md pt-gutter-lg space-y-gutter-lg">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-headline-lg font-extrabold text-primary">
            {t.routeTitle}
          </h1>
          <p className="text-body-md text-on-surface-variant tabular-nums">
            {t.gpsLabel}: {coords.lat.toFixed(4)}° N, {coords.lon.toFixed(4)}° E
          </p>
        </div>

        <button
          type="button"
          onClick={() => loadRoute(coords.lat, coords.lon)}
          disabled={loading}
          className="inline-flex items-center gap-2 min-h-[48px] px-4 py-2.5 rounded-md bg-secondary-container text-on-secondary-container font-label font-bold hover:bg-primary-container transition"
        >
          <Compass className="w-5 h-5" aria-hidden="true" />
          <span>{loading ? t.loadingLabel : t.recomputeRouteBtn}</span>
        </button>
      </div>

      {/* Safest Route Banner */}
      <div className="bg-safe-container border-2 border-safe rounded-xl p-gutter-md flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-lg bg-safe text-on-safe flex items-center justify-center shrink-0">
            <Navigation className="w-7 h-7" aria-hidden="true" />
          </div>
          <div>
            <span className="text-label-sm uppercase tracking-wider font-extrabold text-on-safe-container">
              {t.routeBadge}
            </span>
            <h2 className="font-headline text-headline-md font-extrabold text-on-safe-container tabular-nums">
              {summaryHeadline}
            </h2>
            {routeResult?.disclaimer && (
              <p className="text-body-md text-on-safe-container/90 mt-0.5">
                {routeResult.disclaimer}
              </p>
            )}
          </div>
        </div>

        <button
          type="button"
          onClick={handleToggleVoiceGuidance}
          className={`px-4 py-3 rounded-md font-label text-label-lg font-bold shadow flex items-center gap-2 min-h-[48px] transition ${
            voiceActive
              ? 'bg-error text-on-error'
              : 'bg-primary text-on-primary hover:bg-slate-800'
          }`}
        >
          <Volume2 className="w-5 h-5" aria-hidden="true" />
          <span>{voiceActive ? t.routeStopBtn : t.routeStartBtn}</span>
        </button>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-lg bg-caution-container text-on-caution-container border border-amber-caution text-body-md font-semibold">
          {errorMsg} — showing baseline harbour coordinates.
        </div>
      )}

      {/* Safe Route Map */}
      <div className="bg-white border-2 border-outline-variant rounded-xl overflow-hidden shadow-md h-[360px] sm:h-[420px]">
        <MapContainer
          center={[coords.lat, coords.lon]}
          zoom={11}
          className="w-full h-full"
        >
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          <Polygon
            positions={SHALLOW_REEF_POLY}
            pathOptions={{
              color: '#DC2626',
              fillColor: '#DC2626',
              fillOpacity: 0.2,
              dashArray: '6 5',
            }}
          >
            <Popup>Avoid: Shallow Reef Hazard</Popup>
          </Polygon>

          <Polyline
            positions={polylinePositions}
            pathOptions={{
              color: '#006E2D',
              weight: 5,
            }}
          />

          <Marker
            position={[coords.lat, coords.lon]}
            icon={createBoatDivIcon('#0F2942', 'Your Boat')}
          >
            <Popup>Current Vessel Position</Popup>
          </Marker>

          {activeHarbour && (
            <Marker
              position={[activeHarbour.lat, activeHarbour.lon]}
              icon={createHarbourDivIcon(activeHarbour.name)}
            >
              <Popup>{activeHarbour.name}</Popup>
            </Marker>
          )}
        </MapContainer>
      </div>

      {/* Quick Harbour Selection Cards */}
      <div>
        <h3 className="font-headline text-title-lg font-bold text-primary mb-3">
          {t.harboursHeading}
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter-md">
          {(harbours.length > 0 ? harbours : FALLBACK_HARBOURS).slice(0, 6).map((loc) => {
            const isSelected = loc.id === activeHarbour?.id;
            return (
              <button
                key={loc.id}
                type="button"
                onClick={() => setSelectedHarbourId(loc.id)}
                className={`text-left rounded-xl p-5 flex items-start gap-3 transition border-2 ${
                  isSelected
                    ? 'bg-surface-container-lowest border-safe shadow-sm'
                    : 'bg-surface-container-lowest border-outline-variant hover:border-primary'
                }`}
              >
                {isSelected ? (
                  <CheckCircle2 className="w-7 h-7 text-safe shrink-0 mt-0.5" aria-hidden="true" />
                ) : (
                  <Anchor className="w-7 h-7 text-primary shrink-0 mt-0.5" aria-hidden="true" />
                )}
                <div>
                  <p className="text-title-lg font-bold text-on-surface">{loc.name}</p>
                  <p className="text-body-md text-on-surface-variant font-medium mt-0.5">
                    {loc.location_type.replace('_', ' ')}
                    {loc.contact_phone ? ` · ${loc.contact_phone}` : ''}
                  </p>
                  {isSelected && (
                    <span className="inline-block mt-2 px-2.5 py-0.5 rounded-full bg-safe-container text-on-safe-container text-label-sm font-bold">
                      {t.selectedHarbourLabel}
                    </span>
                  )}
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};
