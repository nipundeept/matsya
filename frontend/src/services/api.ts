import axios, { AxiosError } from 'axios';
import type { AppLanguage, BackendStrictLanguage } from '../context/translations';

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.toString().replace(/\/+$/, '') || 'http://localhost:8000';

export const ACCESS_TOKEN_KEY = 'matsya_access_token';
export const REFRESH_TOKEN_KEY = 'matsya_refresh_token';

// Default coastal coordinates (Karwar Offshore, Karnataka) used when device GPS is unavailable
export const DEFAULT_COASTAL_COORDS = {
  lat: 14.8124,
  lon: 74.129,
  source: 'fallback' as const,
};

export interface GeoPositionState {
  lat: number;
  lon: number;
  accuracyM?: number;
  headingDeg?: number | null;
  speedKnots?: number | null;
  source: 'browser' | 'fallback';
}

export function toBackendStrictLang(lang: AppLanguage): BackendStrictLanguage {
  if (lang === 'kn' || lang === 'hi' || lang === 'en') {
    return lang;
  }
  return 'en';
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45000,
});

apiClient.interceptors.request.use((config) => {
  const token =
    typeof window !== 'undefined' ? window.localStorage.getItem(ACCESS_TOKEN_KEY) : null;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export function extractApiError(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const axErr = err as AxiosError<{ detail?: unknown; message?: string }>;
    const status = axErr.response?.status;
    const detail = axErr.response?.data?.detail;
    if (typeof detail === 'string' && detail.trim()) {
      return status ? `(${status}) ${detail}` : detail;
    }
    if (axErr.response?.data?.message) {
      return axErr.response.data.message;
    }
    if (axErr.code === 'ECONNABORTED' || axErr.message?.toLowerCase().includes('timeout')) {
      return 'Request timed out waiting for the coastal voice assistant. Please try again.';
    }
    if (axErr.code === 'ERR_NETWORK') {
      return 'Backend API unreachable at ' + API_BASE_URL;
    }
    return axErr.message;
  }
  if (err instanceof Error) {
    return err.message;
  }
  return 'Unexpected error';
}

export function getAuthToken(): string | null {
  return typeof window !== 'undefined' ? window.localStorage.getItem(ACCESS_TOKEN_KEY) : null;
}

export function saveAuthTokens(accessToken: string, refreshToken?: string | null): void {
  if (typeof window === 'undefined') return;
  window.localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
  if (refreshToken) {
    window.localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
  }
}

export function clearAuthTokens(): void {
  if (typeof window === 'undefined') return;
  window.localStorage.removeItem(ACCESS_TOKEN_KEY);
  window.localStorage.removeItem(REFRESH_TOKEN_KEY);
}

// --- Backend DTO Interfaces matching FastAPI Pydantic schemas ---

export interface HealthResponse {
  status: 'ok' | 'degraded';
  database: boolean;
  scheduler_running: boolean;
}

export interface LandingSiteOut {
  id: string;
  code: string;
  name: string;
  name_en?: string | null;
  name_kn?: string | null;
  name_hi?: string | null;
  district: string;
  state: string;
  harbor_type?: string | null;
  lat: number;
  lon: number;
  exposure_factor: number;
  hazard_radius_m?: number | null;
  is_active: boolean;
}

export type RiskLevel = 'GO' | 'CAUTION' | 'NO_GO' | 'NO_DATA';

export interface StatusSlotOut {
  slot_start: string;
  slot_end: string;
  risk_level: RiskLevel;
  reasons_localized: string[];
  reason_codes: string[];
  source: string;
  is_official: boolean;
  last_updated: string;
  disclaimer: string;
}

export interface SiteStatusResponse {
  site: LandingSiteOut;
  current_status: StatusSlotOut;
  slots_3day: StatusSlotOut[];
  last_updated: string;
  disclaimer: string;
}

export interface ForecastSlotOut {
  slot_start: string;
  slot_end: string;
  wave_height_m?: number | null;
  wave_period_s?: number | null;
  swell_height_m?: number | null;
  wind_speed_ms?: number | null;
  wind_direction_deg?: number | null;
  current_speed_ms?: number | null;
  tide_height_m?: number | null;
  cyclone_warning_flag: boolean;
  incois_warning_flag: boolean;
  source: string;
  is_official: boolean;
  fetched_at: string;
}

export interface SiteRatingOut {
  site_id: string;
  slot_start: string;
  rating: 'Calm' | 'Moderate' | 'Rough';
  score?: number | null;
  disclaimer: string;
  computed_at: string;
}

export interface GeofenceCheckOut {
  in_restricted_zone: boolean;
  zones: Array<Record<string, unknown>>;
  dataset_populated: boolean;
}

export interface SafeLocationOut {
  id: string;
  name: string;
  location_type: 'HARBOUR' | 'LANDING_SITE' | 'RELIEF_SHELTER';
  lat: number;
  lon: number;
  shelter_capacity?: number | null;
  contact_phone?: string | null;
  facilities: Record<string, unknown>;
}

export interface HelplineOut {
  id: string;
  name: string;
  category: 'COAST_GUARD' | 'COASTAL_POLICE' | 'DISASTER_CONTROL' | 'FISHERIES_DEPT' | 'AMBULANCE';
  phone_number: string;
  whatsapp_number?: string | null;
  is_official: boolean;
}

export interface SafeRouteOut {
  hazard_exposure: string[];
  nearest_safe_location: SafeLocationOut;
  distance_km: number;
  bearing_deg: number;
  route_geojson?: {
    type?: string;
    coordinates?: number[][];
    geometry?: { type: string; coordinates: number[][] };
  } | null;
  map_link: string;
  helplines: HelplineOut[];
  disclaimer: string;
}

export interface SosEventOut {
  id: string;
  status: 'ACTIVE' | 'CANCELLED' | 'RESOLVED';
  lat?: number | null;
  lon?: number | null;
  notified_contacts_count: number;
  cancel_notified_contacts_count?: number | null;
  triggered_at: string;
  cancelled_at?: string | null;
  cellular_warning: string;
  disclaimer: string;
}

export interface CitationOut {
  document_id: string;
  title: string;
  source_org: string;
  source_url?: string | null;
  excerpt: string;
}

export interface ChatAnswerOut {
  session_id: string;
  answer: string;
  intent: string;
  transcript?: string | null;
  citations: CitationOut[];
  is_deterministic_status: boolean;
  audio_url?: string | null;
  disclaimer?: string | null;
}

export interface TtsResponseOut {
  audio_id: string;
  audio_url: string;
  mime_type: string;
  provider: string;
}

export interface WebLoginStartOut {
  login_id: string;
  code: string;
  whatsapp_deep_link: string;
  expires_at: string;
  otp_sent?: boolean;
}

export interface WebLoginStatusOut {
  status: 'PENDING' | 'VERIFIED' | 'EXPIRED';
  access_token?: string | null;
  refresh_token?: string | null;
  token_type?: string;
}

export interface CycloneOut {
  imd_id: string;
  name: string;
  category: string;
  status: string;
  advisory_text: string;
  is_official: boolean;
  issued_at: string;
}

export interface AlertEventOut {
  id: string;
  alert_type: 'SOS' | 'TRIP_OVERDUE' | 'SEVERE_WEATHER' | 'DAILY' | 'URGENT';
  severity: 'INFO' | 'CAUTION' | 'HIGH' | 'CRITICAL';
  status: 'TRIGGERED' | 'ACKNOWLEDGED' | 'ESCALATED' | 'RESOLVED';
  lat?: number | null;
  lon?: number | null;
  triggered_at: string;
}

export type SafetyClearance = 'SAFE_TO_FISH' | 'CAUTION_REQUIRED' | 'RESTRICTED_NO_GO';
export type FishZoneType = 'PFZ' | 'FAD' | 'REEF';

export interface FishZoneOut {
  id: string;
  name: string;
  zone_type: FishZoneType;
  site_id: string;
  nearest_harbour: string;
  harbour_risk: RiskLevel;
  latitude: number;
  longitude: number;
  radius_km: number;
  target_species: string[];
  confidence: 'LOW' | 'MEDIUM' | 'HIGH';
  confidence_label: 'High' | 'Medium' | 'Low';
  confidence_score: number;
  sea_surface_temp_c?: number | null;
  chlorophyll_mg_m3?: number | null;
  depth_meters?: number | null;
  advisory_note?: string | null;
  valid_date: string;
  valid_until?: string | null;
  distance_km: number;
  bearing_deg: number;
  safety_clearance: SafetyClearance;
  safety_warning?: string | null;
  in_restricted_zone: boolean;
  is_official: boolean;
  disclaimer: string;
}

export interface FishZoneRouteOut {
  zone: FishZoneOut;
  origin_lat: number;
  origin_lon: number;
  distance_km: number;
  bearing_deg: number;
  estimated_travel_minutes: number;
  travel_speed_knots: number;
  safety_clearance: SafetyClearance;
  safety_warning?: string | null;
  hazard_exposure: string[];
  waypoints: [number, number][];
  disclaimer: string;
}

// --- API Helper Functions ---

export async function fetchHealth(): Promise<HealthResponse> {
  const { data } = await apiClient.get<HealthResponse>('/health');
  return data;
}

export async function fetchLandingSites(params?: {
  district?: string;
  lat?: number;
  lon?: number;
}): Promise<LandingSiteOut[]> {
  const { data } = await apiClient.get<LandingSiteOut[]>('/api/v1/sites', { params });
  return data;
}

export async function fetchSiteStatus(
  siteId: string,
  lang: AppLanguage,
): Promise<SiteStatusResponse> {
  const { data } = await apiClient.get<SiteStatusResponse>(`/api/v1/sites/${siteId}/status`, {
    params: { lang: toBackendStrictLang(lang) },
  });
  return data;
}

export async function fetchSiteForecasts(siteId: string): Promise<ForecastSlotOut[]> {
  const { data } = await apiClient.get<ForecastSlotOut[]>(`/api/v1/sites/${siteId}/forecasts`);
  return data;
}

export async function fetchSiteRating(
  siteId: string,
  lang: AppLanguage,
): Promise<SiteRatingOut> {
  const { data } = await apiClient.get<SiteRatingOut>(`/api/v1/sites/${siteId}/rating`, {
    params: { lang: toBackendStrictLang(lang) },
  });
  return data;
}

export async function checkGeofence(lat: number, lon: number): Promise<GeofenceCheckOut> {
  const { data } = await apiClient.get<GeofenceCheckOut>('/api/v1/safety/geofence/check', {
    params: { lat, lon },
  });
  return data;
}

export async function fetchSafeLocations(lang: AppLanguage): Promise<SafeLocationOut[]> {
  const { data } = await apiClient.get<SafeLocationOut[]>('/api/v1/safety/safe-locations', {
    params: { lang: toBackendStrictLang(lang) },
  });
  return data;
}

export async function computeSafeRoute(payload: {
  lat: number;
  lon: number;
  prefer_type?: 'HARBOUR' | 'LANDING_SITE' | 'RELIEF_SHELTER';
}): Promise<SafeRouteOut> {
  const { data } = await apiClient.post<SafeRouteOut>('/api/v1/safety/route', payload);
  return data;
}

export async function fetchFishingZones(params?: {
  harbour_id?: string;
  zone_type?: FishZoneType;
  species?: string;
}): Promise<FishZoneOut[]> {
  const { data } = await apiClient.get<FishZoneOut[]>('/api/v1/fishing-zones', { params });
  return data;
}

export async function fetchNearbyFishingZones(
  lat: number,
  lon: number,
  radiusKm = 50,
  params?: { zone_type?: FishZoneType; species?: string },
): Promise<FishZoneOut[]> {
  const { data } = await apiClient.get<FishZoneOut[]>('/api/v1/fishing-zones/nearby', {
    params: { lat, lon, radius_km: radiusKm, ...params },
  });
  return data;
}

export async function fetchFishingZoneRoute(
  zoneId: string,
  lat: number,
  lon: number,
): Promise<FishZoneRouteOut> {
  const { data } = await apiClient.get<FishZoneRouteOut>(
    `/api/v1/fishing-zones/${zoneId}/route`,
    { params: { lat, lon } },
  );
  return data;
}

export async function fetchHelplines(lang: AppLanguage): Promise<HelplineOut[]> {
  const { data } = await apiClient.get<HelplineOut[]>('/api/v1/safety/helplines', {
    params: { lang: toBackendStrictLang(lang) },
  });
  return data;
}

export async function triggerSos(payload: {
  lat: number | null;
  lon: number | null;
  trip_id?: string | null;
  note?: string | null;
}): Promise<SosEventOut> {
  const { data } = await apiClient.post<SosEventOut>('/api/v1/safety/sos', payload);
  return data;
}

export async function cancelSos(sosId: string): Promise<SosEventOut> {
  const { data } = await apiClient.post<SosEventOut>(`/api/v1/safety/sos/${sosId}/cancel`);
  return data;
}

export async function askAssistantText(payload: {
  query: string;
  language: AppLanguage;
  site_id?: string | null;
  session_id?: string | null;
  lat?: number | null;
  lon?: number | null;
}): Promise<ChatAnswerOut> {
  const { data } = await apiClient.post<ChatAnswerOut>(
    '/api/v1/assistant/chat',
    {
      query: payload.query,
      language: payload.language,
      site_id: payload.site_id ?? null,
      session_id: payload.session_id ?? null,
      lat: payload.lat ?? null,
      lon: payload.lon ?? null,
    },
    { timeout: 60000 },
  );
  return data;
}

export async function askAssistantVoice(payload: {
  audioBlob: Blob;
  filename?: string;
  langHint?: AppLanguage;
  siteId?: string | null;
  sessionId?: string | null;
  lat?: number | null;
  lon?: number | null;
  wantTtsReply?: boolean;
}): Promise<ChatAnswerOut> {
  const formData = new FormData();
  const ext = payload.filename
    ? payload.filename.split('.').pop() || 'webm'
    : payload.audioBlob.type.includes('wav')
      ? 'wav'
      : payload.audioBlob.type.includes('mp4')
        ? 'm4a'
        : payload.audioBlob.type.includes('ogg')
          ? 'ogg'
          : 'webm';
  formData.append('file', payload.audioBlob, payload.filename || `voice-query.${ext}`);
  if (payload.langHint) formData.append('lang_hint', payload.langHint);
  if (payload.siteId) formData.append('site_id', payload.siteId);
  if (payload.sessionId) formData.append('session_id', payload.sessionId);
  if (payload.lat !== undefined && payload.lat !== null) formData.append('lat', String(payload.lat));
  if (payload.lon !== undefined && payload.lon !== null) formData.append('lon', String(payload.lon));
  formData.append('want_tts_reply', String(payload.wantTtsReply ?? true));

  const { data } = await apiClient.post<ChatAnswerOut>('/api/v1/assistant/voice', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 60000,
  });
  return data;
}

export async function synthesizeAssistantSpeech(
  text: string,
  lang: AppLanguage,
): Promise<TtsResponseOut> {
  const { data } = await apiClient.post<TtsResponseOut>(
    '/api/v1/assistant/tts',
    {
      text: text.slice(0, 4000),
      language: lang,
    },
    { timeout: 60000 },
  );
  return data;
}

export function resolveBackendAudioUrl(audioUrl?: string | null): string | null {
  if (!audioUrl) return null;
  if (audioUrl.startsWith('http://') || audioUrl.startsWith('https://')) {
    return audioUrl;
  }
  return `${API_BASE_URL}${audioUrl.startsWith('/') ? '' : '/'}${audioUrl}`;
}

export async function fetchCyclones(): Promise<CycloneOut[]> {
  const { data } = await apiClient.get<CycloneOut[]>('/api/v1/satellite/cyclones');
  return data;
}

export async function startWhatsappLogin(phone?: string): Promise<WebLoginStartOut> {
  const { data } = await apiClient.post<WebLoginStartOut>(
    '/api/v1/auth/whatsapp/start',
    phone ? { phone } : undefined,
  );
  return data;
}

export async function pollWhatsappLogin(loginId: string): Promise<WebLoginStatusOut> {
  const { data } = await apiClient.get<WebLoginStatusOut>(
    `/api/v1/auth/whatsapp/status/${loginId}`,
  );
  return data;
}

export async function broadcastCoastalAlert(
  message: string,
  phoneNumbers: string[] = [],
): Promise<{ dispatched_count: number }> {
  const { data } = await apiClient.post<{ dispatched_count: number }>(
    '/api/v1/safety/broadcast',
    null,
    { params: { message, phone_numbers: phoneNumbers } },
  );
  return data;
}

export async function devVerifyWhatsappLogin(
  code: string,
  phoneNumber = '+919800000001',
): Promise<{
  verified: boolean;
  access_token?: string | null;
  refresh_token?: string | null;
}> {
  const { data } = await apiClient.post<{
    verified: boolean;
    access_token?: string | null;
    refresh_token?: string | null;
  }>('/api/v1/auth/whatsapp/dev-verify', { code, phone_number: phoneNumber });
  return data;
}

export function getBrowserPosition(): Promise<GeoPositionState> {
  if (typeof navigator === 'undefined' || !navigator.geolocation) {
    return Promise.resolve({ ...DEFAULT_COASTAL_COORDS });
  }
  return new Promise((resolve) => {
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        resolve({
          lat: Number(pos.coords.latitude.toFixed(5)),
          lon: Number(pos.coords.longitude.toFixed(5)),
          accuracyM: Math.round(pos.coords.accuracy),
          headingDeg: pos.coords.heading,
          speedKnots:
            pos.coords.speed !== null && !Number.isNaN(pos.coords.speed)
              ? Number((pos.coords.speed * 1.94384).toFixed(1))
              : null,
          source: 'browser',
        });
      },
      () => {
        resolve({ ...DEFAULT_COASTAL_COORDS });
      },
      { enableHighAccuracy: true, timeout: 4500, maximumAge: 60000 },
    );
  });
}
