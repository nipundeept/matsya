import React, { useCallback, useEffect, useState } from 'react';
import { MapContainer, Marker, Polygon, Polyline, Circle, Popup, TileLayer, useMap } from 'react-leaflet';
import {
  AlertTriangle,
  Crosshair,
  Fish,
  ShieldAlert,
  ShieldCheck,
  Volume2,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import {
  checkGeofence,
  extractApiError,
  fetchFishingZoneRoute,
  fetchFishingZones,
  fetchNearbyFishingZones,
  getBrowserPosition,
  resolveBackendAudioUrl,
  synthesizeAssistantSpeech,
  type FishZoneOut,
  type FishZoneRouteOut,
  type GeofenceCheckOut,
  type GeoPositionState,
} from '../services/api';
import {
  createBoatDivIcon,
  createFishingZoneDivIcon,
  createHarbourDivIcon,
} from '../components/CoastalIcons';
import { FishZoneDetailDrawer } from '../components/FishZoneDetailDrawer';

type ZoneState = 'safe' | 'buffer' | 'restricted';

const SIM_COORDS: Record<ZoneState, { lat: number; lon: number }> = {
  safe: { lat: 14.8124, lon: 74.129 },
  buffer: { lat: 14.855, lon: 73.94 },
  restricted: { lat: 14.895, lon: 73.85 },
};

const HARBOUR_COORDS: [number, number] = [14.8136, 74.1295];

// Sample maritime zones off Karwar coast for daylight visual clarity alongside PostGIS API check
const RESTRICTED_ZONE_POLY: [number, number][] = [
  [14.95, 73.76],
  [14.95, 73.9],
  [14.74, 73.9],
  [14.74, 73.76],
];

const BUFFER_ZONE_POLY: [number, number][] = [
  [14.95, 73.9],
  [14.95, 73.98],
  [14.74, 73.98],
  [14.74, 73.9],
];

const MapController: React.FC<{ center: [number, number]; zoom: number }> = ({
  center,
  zoom,
}) => {
  const map = useMap();
  useEffect(() => {
    map.setView(center, zoom);
  }, [map, center, zoom]);
  return null;
};

export const LiveTrackingPage: React.FC = () => {
  const { lang, t, speakText } = useLanguage();
  const [zone, setZone] = useState<ZoneState>('safe');
  const [coords, setCoords] = useState<GeoPositionState>({
    lat: SIM_COORDS.safe.lat,
    lon: SIM_COORDS.safe.lon,
    source: 'fallback',
  });
  const [geofence, setGeofence] = useState<GeofenceCheckOut | null>(null);
  const [fishingZones, setFishingZones] = useState<FishZoneOut[]>([]);
  const [showFishingZones, setShowFishingZones] = useState(true);
  const [selectedFishZone, setSelectedFishZone] = useState<FishZoneOut | null>(null);
  const [zoneRoute, setZoneRoute] = useState<FishZoneRouteOut | null>(null);
  const [zoneRouting, setZoneRouting] = useState(false);
  const [zoom, setZoom] = useState(11);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const runGeofenceCheck = useCallback(async (lat: number, lon: number) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [res, nearbyZones] = await Promise.all([
        checkGeofence(lat, lon),
        fetchNearbyFishingZones(lat, lon, 75).catch(() => [] as FishZoneOut[]),
      ]);
      setGeofence(res);
      if (nearbyZones.length > 0) {
        setFishingZones(nearbyZones);
      } else {
        const allZones = await fetchFishingZones().catch(() => [] as FishZoneOut[]);
        setFishingZones(allZones);
      }
      if (res.in_restricted_zone) {
        setZone('restricted');
      }
    } catch (err) {
      setErrorMsg(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  const handleNavigateZone = async (target: FishZoneOut) => {
    setZoneRouting(true);
    try {
      const res = await fetchFishingZoneRoute(target.id, coords.lat, coords.lon);
      setZoneRoute(res);
      setSelectedFishZone(res.zone);
    } catch (err) {
      setErrorMsg(extractApiError(err));
    } finally {
      setZoneRouting(false);
    }
  };

  useEffect(() => {
    let cancelled = false;
    getBrowserPosition().then((pos) => {
      if (cancelled) return;
      setCoords(pos);
      runGeofenceCheck(pos.lat, pos.lon);
    });
    return () => {
      cancelled = true;
    };
  }, [runGeofenceCheck]);

  const handleSimulateZone = (nextZone: ZoneState) => {
    setZone(nextZone);
    const target = SIM_COORDS[nextZone];
    setCoords((prev) => ({ ...prev, lat: target.lat, lon: target.lon }));
    runGeofenceCheck(target.lat, target.lon);
  };

  const handleRecenter = async () => {
    const pos = await getBrowserPosition();
    setCoords(pos);
    setZoom(12);
    await runGeofenceCheck(pos.lat, pos.lon);
  };

  const effectiveZone: ZoneState = geofence?.in_restricted_zone ? 'restricted' : zone;

  const statusMeta = (() => {
    if (effectiveZone === 'restricted') {
      return {
        bannerClass: 'bg-error-container border-error text-on-error-container',
        badgeClass: 'bg-error text-on-error',
        badgeText: t.dangerBadge,
        headline: t.dangerHeadline,
        speakLine: t.speakDanger,
        boatColor: '#DC2626',
        Icon: ShieldAlert,
      };
    }
    if (effectiveZone === 'buffer') {
      return {
        bannerClass: 'bg-caution-container border-amber-caution text-on-caution-container',
        badgeClass: 'bg-caution text-on-caution',
        badgeText: t.bufferBadge,
        headline: t.bufferHeadline,
        speakLine: t.speakBuffer,
        boatColor: '#D97706',
        Icon: AlertTriangle,
      };
    }
    return {
      bannerClass: 'bg-safe-container border-safe text-on-safe-container',
      badgeClass: 'bg-safe text-on-safe',
      badgeText: t.safeBadge,
      headline: t.safeHeadline,
      speakLine: t.speakSafe,
      boatColor: '#006E2D',
      Icon: ShieldCheck,
    };
  })();

  const handleReadStatus = async () => {
    try {
      const tts = await synthesizeAssistantSpeech(statusMeta.speakLine, lang);
      const url = resolveBackendAudioUrl(tts.audio_url);
      if (url) {
        const audio = new Audio(url);
        await audio.play();
        return;
      }
    } catch {
      // Fallback cleanly to browser SpeechSynthesis
    }
    speakText(statusMeta.speakLine);
  };

  const StatusIcon = statusMeta.Icon;

  return (
    <div className="max-w-5xl mx-auto px-gutter-md pt-gutter-md space-y-gutter-md">
      {/* Title & Zone Simulation Preview */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-headline-lg font-extrabold text-primary">
            {t.livePageTitle}
          </h1>
          <p className="text-body-md text-on-surface-variant tabular-nums">
            {t.gpsLabel}: {coords.lat.toFixed(4)}° N, {coords.lon.toFixed(4)}° E (
            {coords.source === 'browser' ? t.gpsBrowser : t.gpsFallback})
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 bg-surface-container-low p-1.5 rounded-lg border border-outline-variant">
          <span className="text-label-md px-2 text-on-surface-variant font-bold">{t.simLabel}</span>
          <button
            type="button"
            onClick={() => handleSimulateZone('safe')}
            className={`px-3 py-1.5 rounded-md text-label-md font-bold transition ${
              effectiveZone === 'safe'
                ? 'bg-safe text-on-safe shadow-sm'
                : 'text-on-surface hover:bg-surface-container'
            }`}
          >
            {t.simSafe}
          </button>
          <button
            type="button"
            onClick={() => handleSimulateZone('buffer')}
            className={`px-3 py-1.5 rounded-md text-label-md font-bold transition ${
              effectiveZone === 'buffer'
                ? 'bg-caution text-on-caution shadow-sm'
                : 'text-on-surface hover:bg-surface-container'
            }`}
          >
            {t.simBuffer}
          </button>
          <button
            type="button"
            onClick={() => handleSimulateZone('restricted')}
            className={`px-3 py-1.5 rounded-md text-label-md font-bold transition ${
              effectiveZone === 'restricted'
                ? 'bg-error text-on-error shadow-sm'
                : 'text-on-surface hover:bg-surface-container'
            }`}
          >
            {t.simRestricted}
          </button>
          <button
            type="button"
            aria-pressed={showFishingZones}
            onClick={() => setShowFishingZones((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-label-md font-bold transition ${
              showFishingZones
                ? 'bg-emerald-safe text-white shadow-sm'
                : 'text-on-surface hover:bg-surface-container'
            }`}
          >
            <Fish className="w-4 h-4" aria-hidden="true" />
            <span>{t.fishOverlayToggle}</span>
          </button>
        </div>
      </div>

      {/* Geofence Status Banner */}
      <div
        role="status"
        className={`rounded-xl border-2 p-gutter-md flex flex-wrap items-center justify-between gap-4 shadow-sm ${statusMeta.bannerClass}`}
      >
        <div className="flex items-center gap-3">
          <div className={`w-14 h-14 rounded-lg flex items-center justify-center shrink-0 ${statusMeta.badgeClass}`}>
            <StatusIcon className="w-8 h-8" aria-hidden="true" />
          </div>
          <div>
            <span className="inline-block text-label-sm uppercase tracking-wider font-extrabold">
              {statusMeta.badgeText}
            </span>
            <h2 className="font-headline text-headline-md font-extrabold tabular-nums">
              {statusMeta.headline}
            </h2>
            <p className="text-body-md font-semibold mt-0.5">
              {t.geofenceBannerLabel}:{' '}
              {loading
                ? t.loadingLabel
                : geofence
                  ? geofence.in_restricted_zone
                    ? `Restricted zone alert (${geofence.zones.length} zone match)`
                    : geofence.dataset_populated
                      ? 'Clear of restricted marine zones'
                      : 'Monitoring coastal boundary zones'
                  : 'Coastal GPS monitor active'}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={handleReadStatus}
          className="flex items-center gap-2 bg-primary text-on-primary px-4 py-3 rounded-md font-label text-label-lg font-bold shadow min-h-[48px] hover:bg-slate-800 active:scale-95 transition"
        >
          <Volume2 className="w-5 h-5" aria-hidden="true" />
          <span>{t.readBtn}</span>
        </button>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-lg bg-caution-container text-on-caution-container border border-amber-caution text-body-md font-semibold">
          {errorMsg}
        </div>
      )}

      {/* Interactive Leaflet Map */}
      <div className="relative bg-white border-2 border-outline-variant rounded-xl overflow-hidden shadow-md h-[420px] sm:h-[480px]">
        <MapContainer
          center={[coords.lat, coords.lon]}
          zoom={zoom}
          zoomControl={false}
          className="w-full h-full"
        >
          <MapController center={[coords.lat, coords.lon]} zoom={zoom} />
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          <Polygon
            positions={RESTRICTED_ZONE_POLY}
            pathOptions={{
              color: '#DC2626',
              fillColor: '#DC2626',
              fillOpacity: 0.22,
              dashArray: '8 6',
            }}
          />
          <Polygon
            positions={BUFFER_ZONE_POLY}
            pathOptions={{
              color: '#D97706',
              fillColor: '#FEF3C7',
              fillOpacity: 0.25,
              dashArray: '5 5',
            }}
          />

          <Circle
            center={[coords.lat, coords.lon]}
            radius={2500}
            pathOptions={{
              color: statusMeta.boatColor,
              fillColor: statusMeta.boatColor,
              fillOpacity: 0.1,
            }}
          />

          <Marker
            position={HARBOUR_COORDS}
            icon={createHarbourDivIcon(t.harbourLabel)}
          >
            <Popup>{t.harbourLabel}</Popup>
          </Marker>

          <Marker
            position={[coords.lat, coords.lon]}
            icon={createBoatDivIcon(statusMeta.boatColor, t.boatHeadingLabel)}
          >
            <Popup>
              <div className="font-semibold">
                KA-04-MF-218 ({statusMeta.badgeText})
                <br />
                {coords.lat.toFixed(4)}° N, {coords.lon.toFixed(4)}° E
              </div>
            </Popup>
          </Marker>

          {showFishingZones &&
            fishingZones.map((fz) => {
              const fzColor =
                fz.safety_clearance === 'SAFE_TO_FISH'
                  ? '#059669'
                  : fz.safety_clearance === 'CAUTION_REQUIRED'
                    ? '#D97706'
                    : '#DC2626';
              const isSelected = selectedFishZone?.id === fz.id;
              return (
                <React.Fragment key={fz.id}>
                  <Circle
                    center={[fz.latitude, fz.longitude]}
                    radius={fz.radius_km * 1000}
                    pathOptions={{
                      color: fzColor,
                      fillColor: fzColor,
                      fillOpacity: isSelected ? 0.28 : 0.14,
                      weight: isSelected ? 3 : 1.5,
                      dashArray: fz.zone_type === 'FAD' ? '4 4' : undefined,
                    }}
                    eventHandlers={{
                      click: () => setSelectedFishZone(fz),
                    }}
                  />
                  <Marker
                    position={[fz.latitude, fz.longitude]}
                    icon={createFishingZoneDivIcon(fz.zone_type, fz.safety_clearance, isSelected)}
                    eventHandlers={{
                      click: () => setSelectedFishZone(fz),
                    }}
                  />
                </React.Fragment>
              );
            })}

          {zoneRoute && zoneRoute.waypoints.length >= 2 && (
            <Polyline
              positions={zoneRoute.waypoints}
              pathOptions={{
                color: zoneRoute.safety_clearance === 'RESTRICTED_NO_GO' ? '#DC2626' : '#0EA5E9',
                weight: 4,
                dashArray: '8 6',
              }}
            />
          )}
        </MapContainer>

        {/* Map Overlay Controls */}
        <div className="absolute right-4 bottom-4 z-[400] flex flex-col gap-2">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(16, z + 1))}
            aria-label="Zoom In"
            className="w-12 h-12 bg-surface-container-lowest border border-outline-variant rounded-md shadow-md flex items-center justify-center hover:bg-surface-container-low text-primary"
          >
            <ZoomIn className="w-6 h-6" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(7, z - 1))}
            aria-label="Zoom Out"
            className="w-12 h-12 bg-surface-container-lowest border border-outline-variant rounded-md shadow-md flex items-center justify-center hover:bg-surface-container-low text-primary"
          >
            <ZoomOut className="w-6 h-6" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={handleRecenter}
            aria-label="Center Boat"
            className="w-12 h-12 bg-primary text-on-primary rounded-md shadow-md flex items-center justify-center hover:bg-slate-800"
          >
            <Crosshair className="w-6 h-6" aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Zone Detail Drawer when a PFZ / FAD marker is tapped */}
      {selectedFishZone && (
        <FishZoneDetailDrawer
          zone={selectedFishZone}
          activeRoute={zoneRoute}
          routingLoading={zoneRouting}
          onClose={() => setSelectedFishZone(null)}
          onNavigate={handleNavigateZone}
        />
      )}

      {/* Legend Strip */}
      <div className="flex flex-wrap items-center gap-4 text-body-md font-bold text-on-surface bg-surface-container-lowest p-4 rounded-xl border border-outline-variant">
        <span className="flex items-center gap-2">
          <span className="w-4 h-4 rounded-sm bg-emerald-safe inline-block" />
          {t.legendSafe}
        </span>
        <span className="flex items-center gap-2">
          <span className="w-4 h-4 rounded-sm bg-amber-caution inline-block" />
          {t.legendBuffer}
        </span>
        <span className="flex items-center gap-2">
          <span className="w-4 h-4 rounded-sm bg-error inline-block" />
          {t.legendDanger}
        </span>
      </div>
    </div>
  );
};
