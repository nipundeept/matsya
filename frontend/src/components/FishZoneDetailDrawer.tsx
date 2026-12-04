import React from 'react';
import {
  Anchor,
  Compass,
  Droplets,
  Fish,
  Navigation,
  ShieldAlert,
  ShieldCheck,
  AlertTriangle,
  Thermometer,
  Waves,
  X,
} from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import type { FishZoneOut, FishZoneRouteOut } from '../services/api';

interface FishZoneDetailDrawerProps {
  zone: FishZoneOut;
  activeRoute: FishZoneRouteOut | null;
  routingLoading: boolean;
  onClose: () => void;
  onNavigate: (zone: FishZoneOut) => void;
}

export const FishZoneDetailDrawer: React.FC<FishZoneDetailDrawerProps> = ({
  zone,
  activeRoute,
  routingLoading,
  onClose,
  onNavigate,
}) => {
  const { t } = useLanguage();
  const isHold = zone.safety_clearance === 'RESTRICTED_NO_GO';
  const isCaution = zone.safety_clearance === 'CAUTION_REQUIRED';

  const clearanceMeta = isHold
    ? {
        box: 'bg-error-container border-error text-on-error-container',
        badge: 'bg-error text-on-error',
        text: t.fishHoldBadge,
        Icon: ShieldAlert,
      }
    : isCaution
      ? {
          box: 'bg-caution-container border-amber-caution text-on-caution-container',
          badge: 'bg-caution text-on-caution',
          text: t.fishCautionBadge,
          Icon: AlertTriangle,
        }
      : {
          box: 'bg-safe-container border-safe text-on-safe-container',
          badge: 'bg-safe text-on-safe',
          text: t.fishSafeBadge,
          Icon: ShieldCheck,
        };

  const StatusIcon = clearanceMeta.Icon;

  return (
    <div
      role="dialog"
      aria-label={zone.name}
      className="bg-surface-container-lowest border-2 border-outline-variant rounded-t-2xl sm:rounded-xl shadow-xl p-5 space-y-4"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-label-sm font-extrabold bg-primary text-on-primary">
              <Fish className="w-3.5 h-3.5" aria-hidden="true" />
              {zone.zone_type}
            </span>
            <span className="px-2.5 py-0.5 rounded-full text-label-sm font-bold bg-secondary-container text-on-secondary-container">
              {t.fishConfidenceLabel}: {zone.confidence_label} ({Math.round(zone.confidence_score * 100)}%)
            </span>
          </div>
          <h3 className="font-headline text-headline-md font-extrabold text-primary">
            {zone.name}
          </h3>
          <p className="text-body-md font-semibold text-on-surface-variant flex flex-wrap items-center gap-3 tabular-nums">
            <span className="inline-flex items-center gap-1">
              <Compass className="w-4 h-4 text-primary" aria-hidden="true" />
              {zone.distance_km.toFixed(1)} km · {Math.round(zone.bearing_deg)}°
            </span>
            <span className="inline-flex items-center gap-1">
              <Anchor className="w-4 h-4 text-secondary" aria-hidden="true" />
              {zone.nearest_harbour} ({zone.harbour_risk})
            </span>
          </p>
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label="Close zone drawer"
          className="w-10 h-10 rounded-full bg-surface-container flex items-center justify-center hover:bg-surface-container-high text-on-surface shrink-0"
        >
          <X className="w-5 h-5" aria-hidden="true" />
        </button>
      </div>

      {/* Live Weather / Geofence Safety Banner */}
      <div className={`rounded-lg border-2 p-3.5 flex items-start gap-3 ${clearanceMeta.box}`}>
        <span className={`w-9 h-9 rounded-md flex items-center justify-center shrink-0 ${clearanceMeta.badge}`}>
          <StatusIcon className="w-5 h-5" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <p className="text-label-md font-extrabold uppercase tracking-wide">{clearanceMeta.text}</p>
          <p className="text-body-md font-semibold mt-0.5">
            {zone.safety_warning ?? (isHold ? t.fishWeatherHoldWarn : zone.advisory_note ?? t.fishHintDisclaimer)}
          </p>
        </div>
      </div>

      {/* Target Species Tags */}
      {zone.target_species.length > 0 && (
        <div>
          <p className="text-label-md font-bold text-outline uppercase tracking-wide mb-1.5">
            {t.fishSpeciesLabel}
          </p>
          <div className="flex flex-wrap gap-2">
            {zone.target_species.map((species) => (
              <span
                key={species}
                className="px-3 py-1 rounded-full bg-primary-container text-on-primary-container text-label-md font-bold"
              >
                {species}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Oceanography Telemetry Tiles */}
      <div className="grid grid-cols-3 gap-2.5">
        <div className="rounded-lg bg-surface-container-low border border-outline-variant p-3">
          <div className="flex items-center gap-1.5 text-label-sm font-bold text-outline">
            <Thermometer className="w-4 h-4 text-primary" aria-hidden="true" />
            <span>{t.fishSstLabel}</span>
          </div>
          <p className="text-title-md font-extrabold text-primary mt-1 tabular-nums">
            {zone.sea_surface_temp_c !== null && zone.sea_surface_temp_c !== undefined
              ? `${zone.sea_surface_temp_c.toFixed(1)} °C`
              : '—'}
          </p>
        </div>

        <div className="rounded-lg bg-surface-container-low border border-outline-variant p-3">
          <div className="flex items-center gap-1.5 text-label-sm font-bold text-outline">
            <Droplets className="w-4 h-4 text-emerald-safe" aria-hidden="true" />
            <span>{t.fishChlLabel}</span>
          </div>
          <p className="text-title-md font-extrabold text-primary mt-1 tabular-nums">
            {zone.chlorophyll_mg_m3 !== null && zone.chlorophyll_mg_m3 !== undefined
              ? `${zone.chlorophyll_mg_m3.toFixed(2)} mg/m³`
              : '—'}
          </p>
        </div>

        <div className="rounded-lg bg-surface-container-low border border-outline-variant p-3">
          <div className="flex items-center gap-1.5 text-label-sm font-bold text-outline">
            <Waves className="w-4 h-4 text-secondary" aria-hidden="true" />
            <span>{t.fishDepthLabel}</span>
          </div>
          <p className="text-title-md font-extrabold text-primary mt-1 tabular-nums">
            {zone.depth_meters !== null && zone.depth_meters !== undefined
              ? `${Math.round(zone.depth_meters)} m`
              : '—'}
          </p>
        </div>
      </div>

      {activeRoute && activeRoute.zone.id === zone.id && (
        <div className="rounded-lg bg-primary-container border border-primary/40 p-3 flex flex-wrap items-center justify-between gap-2 text-on-primary-container">
          <span className="text-label-md font-extrabold">
            {t.fishNavigatingBanner}: {activeRoute.distance_km.toFixed(1)} km · {Math.round(activeRoute.bearing_deg)}°
          </span>
          <span className="text-label-md font-bold tabular-nums">
            {t.fishEtaLabel}: ~{Math.round(activeRoute.estimated_travel_minutes)} min
          </span>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <p className="text-xs font-medium text-outline max-w-md">{t.fishHintDisclaimer}</p>
        <button
          type="button"
          disabled={routingLoading}
          onClick={() => onNavigate(zone)}
          className={`flex items-center gap-2 px-5 py-3 rounded-md font-label text-label-lg font-extrabold shadow transition min-h-[48px] active:scale-95 ${
            isHold
              ? 'bg-error text-on-error hover:bg-red-700'
              : 'bg-primary text-on-primary hover:bg-slate-800'
          }`}
        >
          <Navigation className="w-5 h-5" aria-hidden="true" />
          <span>{routingLoading ? t.loadingLabel : t.fishNavigateBtn}</span>
        </button>
      </div>
    </div>
  );
};
