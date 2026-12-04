import L from 'leaflet';

export function createBoatDivIcon(color: string, label?: string): L.DivIcon {
  const safeLabel = label ? `<span style="margin-left:4px;font-size:11px;font-weight:800;color:#0F172A;background:rgba(255,255,255,0.92);padding:2px 6px;border-radius:9999px;border:1px solid #CBD5E1;white-space:nowrap;">${label}</span>` : '';
  return L.divIcon({
    className: 'matsya-boat-icon',
    html: `<div style="display:flex;align-items:center;">
      <div style="width:28px;height:28px;border-radius:9999px;background:${color};border:3px solid #FFFFFF;box-shadow:0 2px 6px rgba(15,23,42,0.35);display:flex;align-items:center;justify-content:center;">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 19 21 12 17 5 21 12 2"/></svg>
      </div>
      ${safeLabel}
    </div>`,
    iconSize: [label ? 120 : 28, 28],
    iconAnchor: [14, 14],
  });
}

export function createHarbourDivIcon(label: string): L.DivIcon {
  return L.divIcon({
    className: 'matsya-harbour-icon',
    html: `<div style="display:flex;flex-direction:column;align-items:center;">
      <div style="width:24px;height:24px;border-radius:8px;background:#0F2942;border:2px solid #FFFFFF;box-shadow:0 2px 6px rgba(15,23,42,0.35);display:flex;align-items:center;justify-content:center;">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="5" r="3"/><line x1="12" y1="22" x2="12" y2="8"/><path d="M5 12H2a10 10 0 0 0 20 0h-3"/></svg>
      </div>
      <span style="margin-top:2px;font-size:11px;font-weight:700;color:#0F2942;background:rgba(255,255,255,0.92);padding:1px 6px;border-radius:6px;border:1px solid #CBD5E1;white-space:nowrap;">${label}</span>
    </div>`,
    iconSize: [110, 44],
    iconAnchor: [12, 12],
  });
}

export function createFishingZoneDivIcon(
  zoneType: 'PFZ' | 'FAD' | 'REEF',
  clearance: 'SAFE_TO_FISH' | 'CAUTION_REQUIRED' | 'RESTRICTED_NO_GO',
  selected = false,
): L.DivIcon {
  const color =
    clearance === 'SAFE_TO_FISH'
      ? '#059669'
      : clearance === 'CAUTION_REQUIRED'
        ? '#D97706'
        : '#DC2626';
  const shapeRadius = zoneType === 'FAD' ? '9999px' : zoneType === 'REEF' ? '6px' : '10px';
  const size = selected ? 34 : 28;
  const ring = selected ? '0 0 0 4px rgba(15, 118, 110, 0.35), 0 3px 8px rgba(15,23,42,0.4)' : '0 2px 6px rgba(15,23,42,0.35)';
  const glyph =
    zoneType === 'FAD'
      ? '<circle cx="12" cy="12" r="5" fill="#FFFFFF"/><circle cx="12" cy="4" r="2" fill="#FFFFFF"/>'
      : '<path d="M6.5 12s2.5-5 8-5c2.2 0 4.2 1.2 5.5 3l-2 2 2 2c-1.3 1.8-3.3 3-5.5 3-5.5 0-8-5-8-5z" fill="#FFFFFF"/><path d="M6.5 12 3 9v6l3.5-3z" fill="#FFFFFF"/>';
  return L.divIcon({
    className: 'matsya-fishing-zone-icon',
    html: `<div style="display:flex;flex-direction:column;align-items:center;">
      <div style="width:${size}px;height:${size}px;border-radius:${shapeRadius};background:${color};border:2.5px solid #FFFFFF;box-shadow:${ring};display:flex;align-items:center;justify-content:center;">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none">${glyph}</svg>
      </div>
      <span style="margin-top:2px;font-size:10px;font-weight:800;color:${color};background:rgba(255,255,255,0.95);padding:1px 5px;border-radius:4px;border:1px solid ${color};line-height:1.1;">${zoneType}</span>
    </div>`,
    iconSize: [44, 46],
    iconAnchor: [size / 2, size / 2],
  });
}
