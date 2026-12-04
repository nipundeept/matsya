export type AppLanguage = 'en' | 'hi' | 'kn' | 'ml' | 'ta';
export type BackendStrictLanguage = 'kn' | 'en' | 'hi';

export interface LanguageMeta {
  code: AppLanguage;
  shortLabel: string;
  nativeName: string;
  speechTag: string;
  backendLang: BackendStrictLanguage;
}

export const SUPPORTED_LANGUAGES: LanguageMeta[] = [
  { code: 'en', shortLabel: 'English', nativeName: 'English', speechTag: 'en-IN', backendLang: 'en' },
  { code: 'hi', shortLabel: 'हिन्दी (Hindi)', nativeName: 'हिन्दी', speechTag: 'hi-IN', backendLang: 'hi' },
  { code: 'kn', shortLabel: 'ಕನ್ನಡ (Kannada)', nativeName: 'ಕನ್ನಡ', speechTag: 'kn-IN', backendLang: 'kn' },
  { code: 'ml', shortLabel: 'മലയാളം (Malayalam)', nativeName: 'മലയാളം', speechTag: 'ml-IN', backendLang: 'en' },
  { code: 'ta', shortLabel: 'தமிழ் (Tamil)', nativeName: 'தமிழ்', speechTag: 'ta-IN', backendLang: 'en' },
];

export interface TranslationBundle {
  brandTitle: string;
  brandSubtitle: string;
  navHeading: string;
  navHome: string;
  navLive: string;
  navWeather: string;
  navRoute: string;
  navVoice: string;
  navSos: string;
  navShore: string;
  navFishingZones: string;
  sosBtn: string;
  voicePill: string;
  toggleSubtitles: string;
  drawerHomeFooter: string;
  drawerShoreFooter: string;
  loadingLabel: string;
  retryLabel: string;
  backendOfflineBanner: string;
  gpsLabel: string;
  gpsBrowser: string;
  gpsFallback: string;
  loginBtn: string;
  logoutBtn: string;
  loggedInBadge: string;

  // Home launcher
  heroTitle: string;
  heroSub: string;
  vesselStatusLabel: string;
  vesselName: string;
  vesselBadge: string;
  vesselCoords: string;
  cardLiveTitle: string;
  cardLiveDesc: string;
  cardLiveBadge: string;
  cardWeatherTitle: string;
  cardWeatherDesc: string;
  cardWeatherBadge: string;
  cardRouteTitle: string;
  cardRouteDesc: string;
  cardRouteBadge: string;
  cardVoiceTitle: string;
  cardVoiceDesc: string;
  cardVoiceBadge: string;
  cardSosTitle: string;
  cardSosDesc: string;
  cardSosBadge: string;
  cardShoreTitle: string;
  cardShoreDesc: string;
  cardShoreBadge: string;
  cardLiveSub: string;
  cardWeatherSub: string;
  cardRouteSub: string;
  cardVoiceSub: string;
  cardSosSub: string;
  cardShoreSub: string;

  // Live Tracking
  livePageTitle: string;
  simLabel: string;
  simSafe: string;
  simBuffer: string;
  simRestricted: string;
  safeBadge: string;
  safeHeadline: string;
  bufferBadge: string;
  bufferHeadline: string;
  dangerBadge: string;
  dangerHeadline: string;
  speakSafe: string;
  speakBuffer: string;
  speakDanger: string;
  readBtn: string;
  legendSafe: string;
  legendBuffer: string;
  legendDanger: string;
  harbourLabel: string;
  boatHeadingLabel: string;
  geofenceBannerLabel: string;

  // Weather & Alerts
  weatherTitle: string;
  weatherUpdated: string;
  weatherAlertBadge: string;
  weatherAlertText: string;
  weatherSpeak: string;
  weatherReadBtn: string;
  m1Label: string;
  m2Label: string;
  m3Label: string;
  m4Label: string;
  forecastHeading: string;
  t1Time: string;
  t1Cond: string;
  t2Time: string;
  t2Cond: string;
  t3Time: string;
  t3Cond: string;

  // Safe Route
  routeTitle: string;
  routeBadge: string;
  routeBannerTitle: string;
  routeSpeak: string;
  routeStartBtn: string;
  routeStopBtn: string;
  routeActiveBtn: string;
  harboursHeading: string;
  h1Name: string;
  h1Sub: string;
  h2Name: string;
  h2Sub: string;
  h3Name: string;
  h3Sub: string;
  recomputeRouteBtn: string;
  selectedHarbourLabel: string;

  // Voice Assistant
  voiceHeroTitle: string;
  voiceHeroSub: string;
  micIdle: string;
  micRecording: string;
  micProcessing: string;
  promptLabel: string;
  promptPlaceholder: string;
  sendTextBtn: string;
  quickHeading: string;
  q1: string;
  q2: string;
  q3: string;
  q4: string;
  playAudioBtn: string;
  citationsLabel: string;

  // Emergency SOS
  sosTitle: string;
  sosSubtitle: string;
  gpsLabelSos: string;
  sosSendBtn: string;
  sosSendingBtn: string;
  sosCancelBtn: string;
  sosSentOk: string;
  sosCoastGuard: string;
  sosNoneReached: string;
  sosFailed: string;
  sosNoLocation: string;
  sosNoLocationSent: string;
  sosCancelNotifyFailed: string;
  templatesHeading: string;
  tplEngineTitle: string;
  tplEngineSub: string;
  tplMedicalTitle: string;
  tplMedicalSub: string;
  tplFloodTitle: string;
  tplFloodSub: string;
  tplStormTitle: string;
  tplStormSub: string;
  sosNotePlaceholder: string;
  helplinesHeading: string;

  // Shore Monitor
  shoreTitle: string;
  shoreSub: string;
  kpiActiveLabel: string;
  kpiSafeLabel: string;
  kpiCautionLabel: string;
  kpiSosLabel: string;
  boatsHeading: string;
  vessel1Meta: string;
  vessel1Btn: string;
  vessel2Meta: string;
  vessel2Btn: string;
  vessel3Meta: string;
  vessel3Btn: string;
  shoreAlertBtn: string;
  shoreToastSent: string;
  shoreMapHeading: string;
  shoreRefreshBtn: string;

  // Fish Aggregation & PFZ Zones
  cardFishTitle: string;
  cardFishDesc: string;
  cardFishBadge: string;
  cardFishSub: string;
  fishPageTitle: string;
  fishPageSub: string;
  fishFilterAll: string;
  fishNavigateBtn: string;
  fishNavigatingBanner: string;
  fishSafeBadge: string;
  fishCautionBadge: string;
  fishHoldBadge: string;
  fishWeatherHoldWarn: string;
  fishSstLabel: string;
  fishChlLabel: string;
  fishDepthLabel: string;
  fishConfidenceLabel: string;
  fishSpeciesLabel: string;
  fishOverlayToggle: string;
  fishEtaLabel: string;
  fishHintDisclaimer: string;
}

export const TRANSLATIONS: Record<AppLanguage, TranslationBundle> = {
  en: {
    brandTitle: 'MATSYA',
    brandSubtitle: 'Sea Safety',
    navHeading: 'Navigation',
    navHome: 'Home',
    navLive: 'Live Tracking',
    navWeather: 'Sea Weather',
    navRoute: 'Safe Route',
    navVoice: 'Voice Guide',
    navSos: 'Emergency SOS',
    navShore: 'Shore Monitor',
    navFishingZones: 'Fishing Zones',
    sosBtn: 'SOS',
    voicePill: 'Tap to Talk',
    toggleSubtitles: 'Bilingual',
    drawerHomeFooter: 'Boat: KA-04-MF-218 · GPS Online',
    drawerShoreFooter: 'Station: Karwar HQ',
    loadingLabel: 'Loading live coastal data...',
    retryLabel: 'Retry',
    backendOfflineBanner: 'Connecting to Matsya backend...',
    gpsLabel: 'GPS',
    gpsBrowser: 'Live Device GPS',
    gpsFallback: 'Coastal Default (Karwar)',
    loginBtn: 'WhatsApp Sign-In',
    logoutBtn: 'Sign Out',
    loggedInBadge: 'Verified Fisher',

    heroTitle: 'Matsya Coastal Safety',
    heroSub: 'Tap a large card below or talk to your voice assistant anytime.',
    vesselStatusLabel: 'Vessel Status',
    vesselName: 'Boat KA-04-MF-218 · Safe Zone',
    vesselBadge: 'GPS Live',
    vesselCoords: '14.8124° N, 74.1290° E · Karwar Offshore',
    cardLiveTitle: 'Live Map & Border',
    cardLiveDesc: 'See boat position & safe zone boundary',
    cardLiveBadge: '14.2 km Safe',
    cardWeatherTitle: 'Sea Weather Alerts',
    cardWeatherDesc: 'Waves, wind speed & storm warnings',
    cardWeatherBadge: '1.8m Wave',
    cardRouteTitle: 'Safe Harbour Route',
    cardRouteDesc: 'Safest path to nearest open harbour',
    cardRouteBadge: 'Karwar 22 km',
    cardVoiceTitle: 'Voice Guide',
    cardVoiceDesc: 'Ask sea questions hands-free in your language',
    cardVoiceBadge: 'Always Ready',
    cardSosTitle: 'Emergency SOS',
    cardSosDesc: 'Send instant distress alert & GPS coordinates',
    cardSosBadge: 'One-Tap Help',
    cardShoreTitle: 'Shore Command',
    cardShoreDesc: 'Monitor fleet locations & active SOS beacons',
    cardShoreBadge: '14 Vessels',
    cardLiveSub: 'ನೇರ ನಕ್ಷೆ ಮತ್ತು ಗಡಿ',
    cardWeatherSub: 'ಸಮುದ್ರ ಹವಾಮಾನ',
    cardRouteSub: 'ಸುರಕ್ಷಿತ ದಾರಿ',
    cardVoiceSub: 'ಧ್ವನಿ ಸಹಾಯಕ',
    cardSosSub: 'ತುರ್ತು ಸಹಾಯ',
    cardShoreSub: 'ಕರಾವಳಿ ನಿಯಂತ್ರಣ',

    livePageTitle: 'Live Tracking',
    simLabel: 'Zone Preview:',
    simSafe: 'Safe Zone',
    simBuffer: 'Buffer (1.8 km)',
    simRestricted: 'Restricted',
    safeBadge: 'SAFE ZONE',
    safeHeadline: '14.2 km from Border',
    bufferBadge: 'APPROACHING BUFFER',
    bufferHeadline: '1.8 km from Border — Turn East',
    dangerBadge: 'RESTRICTED BORDER',
    dangerHeadline: '0.3 km Inside Buffer — Turn Back',
    speakSafe: 'Safe zone. You are 14.2 kilometers from the maritime border.',
    speakBuffer: 'Caution. Approaching border zone, 1.8 kilometers remaining. Steer East.',
    speakDanger: 'Danger. You have entered the restricted maritime border zone. Turn back immediately.',
    readBtn: 'Read Status Aloud',
    legendSafe: 'Safe Fishing Zone',
    legendBuffer: 'Caution Buffer (2 km)',
    legendDanger: 'Restricted Border',
    harbourLabel: 'Karwar Harbour',
    boatHeadingLabel: '042° NE · 8.4 kt',
    geofenceBannerLabel: 'PostGIS Boundary Check',

    weatherTitle: 'Sea Weather & Alerts',
    weatherUpdated: 'Updated 10 mins ago · Karwar Offshore',
    weatherAlertBadge: 'MODERATE WIND CAUTION',
    weatherAlertText: 'Winds rising to 18 kt after 16:00 hrs. Small boats return early.',
    weatherSpeak: 'Moderate wind caution. Waves at 1.8 meters. Winds rising to 18 knots after 4 PM.',
    weatherReadBtn: 'Read Forecast Aloud',
    m1Label: 'Wave Height',
    m2Label: 'Wind Speed',
    m3Label: 'Visibility',
    m4Label: 'Next High Tide',
    forecastHeading: 'Next 6 Hours Forecast',
    t1Time: '12:00 – 15:00',
    t1Cond: '1.8 m Waves · 14 kt NE',
    t2Time: '15:00 – 18:00',
    t2Cond: '2.2 m Waves · 18 kt NE',
    t3Time: '18:00 – 21:00',
    t3Cond: '2.4 m Waves · Squall Risk',

    routeTitle: 'Safe Harbour Route',
    routeBadge: 'SAFEST ROUTE READY',
    routeBannerTitle: 'To Karwar Harbour · 22.4 km (1h 35m)',
    routeSpeak: 'Safest route to Karwar Harbour is 22.4 kilometers, heading zero four two degrees northeast. Estimated time one hour thirty five minutes.',
    routeStartBtn: 'Start Voice Guidance',
    routeStopBtn: 'Stop Voice Guidance',
    routeActiveBtn: 'Voice Guidance Active',
    harboursHeading: 'Nearest Safe Harbours',
    h1Name: 'Karwar Harbour',
    h1Sub: '22.4 km · Calm Entry · Open',
    h2Name: 'Belekeri Jetty',
    h2Sub: '28.1 km · Moderate Swell · Open',
    h3Name: 'Tadri Port',
    h3Sub: '41.6 km · Protected Basin · Open',
    recomputeRouteBtn: 'Compute Safest Route',
    selectedHarbourLabel: 'Recommended Target',

    voiceHeroTitle: 'Tap & Speak Your Sea Question',
    voiceHeroSub: 'Works in English, हिन्दी, ಕನ್ನಡ, മലയാളം, தமிழ்',
    micIdle: 'Tap Microphone to Speak',
    micRecording: 'Listening... Tap to Stop & Send',
    micProcessing: 'Processing audio & checking sea data...',
    promptLabel: 'Latest Voice Response',
    promptPlaceholder: 'Ask: "How far am I from the border?" or type below.',
    sendTextBtn: 'Ask',
    quickHeading: 'Quick Voice Commands',
    q1: 'Where is the border?',
    q2: 'Check sea weather',
    q3: 'Guide me to harbour',
    q4: 'Send SOS help',
    playAudioBtn: 'Play Audio Reply',
    citationsLabel: 'Official Sources',

    sosTitle: 'Emergency SOS Beacon',
    sosSubtitle: 'Alerts your opted-in emergency contacts. It does not contact the Coast Guard: call 1554.',
    gpsLabelSos: 'GPS: 14.8124° N, 74.1290° E',
    sosSendBtn: 'SEND SOS ALERT NOW',
    sosSendingBtn: 'DISPATCHING SOS...',
    sosCancelBtn: 'Cancel Active SOS',
    sosSentOk: 'SOS alert sent to your emergency contacts. Delivery is not confirmed: also call 1554.',
    sosCoastGuard: 'Coast Guard Helpline: 1554 · Call directly',
    sosNoneReached: 'SOS saved, but NO emergency contact was alerted. Call 1554 or 112 now.',
    sosFailed: 'SOS was NOT sent. Call 1554 or 112 now.',
    sosNoLocation: 'Location unavailable',
    sosNoLocationSent: 'Your location was not included. Tell your contacts where you are.',
    sosCancelNotifyFailed: 'Some contacts could not be told about the cancellation. Please call them.',
    templatesHeading: 'One-Tap Distress Type',
    tplEngineTitle: 'Engine Failure',
    tplEngineSub: 'Boat drifting, need tow assistance',
    tplMedicalTitle: 'Medical Emergency',
    tplMedicalSub: 'Injured crew member needs rescue',
    tplFloodTitle: 'Taking On Water',
    tplFloodSub: 'Hull leak, urgent pump/rescue',
    tplStormTitle: 'Lost in Fog / Storm',
    tplStormSub: 'Zero visibility, need bearing guide',
    sosNotePlaceholder: 'Optional extra details (crew count, engine issue)...',
    helplinesHeading: 'Official Coastal Helplines',

    shoreTitle: 'Shore Command Monitor',
    shoreSub: 'Real-time vessel safety telemetry · Karwar Sector',
    kpiActiveLabel: 'Active Boats',
    kpiSafeLabel: 'Safe Zone',
    kpiCautionLabel: 'Buffer Caution',
    kpiSosLabel: 'SOS Alerts',
    boatsHeading: 'Tracked Vessels',
    vessel1Meta: '14.920° N, 73.980° E · 0.3 km to Border · Engine Failure',
    vessel1Btn: 'Respond SOS',
    vessel2Meta: '14.865° N, 74.012° E · 1.8 km to Border · 9.1 kt NW',
    vessel2Btn: 'Hail Boat',
    vessel3Meta: '14.812° N, 74.129° E · 14.2 km Safe · 8.4 kt NE',
    vessel3Btn: 'View Pin',
    shoreAlertBtn: 'Send Coastal Voice Alert',
    shoreToastSent: 'Broadcast sent to active fleet vessels.',
    shoreMapHeading: 'Fleet Spatial Radar',
    shoreRefreshBtn: 'Refresh Telemetry',
    cardFishTitle: 'Fish Aggregation Zones',
    cardFishDesc: 'PFZ thermal fronts, FAD buoys & safety-checked species spots',
    cardFishBadge: 'Active PFZs',
    cardFishSub: 'ಮೀನು ಲಭ್ಯತೆ ವಲಯಗಳು (PFZ / FAD)',
    fishPageTitle: 'Fish Aggregation & PFZ Map',
    fishPageSub: 'Safety-gated PFZ fronts, FAD buoys & natural reefs ranked from your GPS.',
    fishFilterAll: 'All Zones',
    fishNavigateBtn: 'Navigate to Zone',
    fishNavigatingBanner: 'Active Zone Route',
    fishSafeBadge: 'Safe to Fish (GO)',
    fishCautionBadge: 'Caution Required',
    fishHoldBadge: 'Weather / Border Hold',
    fishWeatherHoldWarn: 'Sea conditions or restricted zone advisory prohibits fishing here right now.',
    fishSstLabel: 'Sea Temp (SST)',
    fishChlLabel: 'Chlorophyll-a',
    fishDepthLabel: 'Water Depth',
    fishConfidenceLabel: 'Confidence',
    fishSpeciesLabel: 'Likely Species',
    fishOverlayToggle: 'Fish Zones (PFZ)',
    fishEtaLabel: 'ETA @ 8 kt',
    fishHintDisclaimer: 'Satellite & buoy hint only — follow INCOIS / Coast Guard alerts (1554).',
  },
  hi: {
    brandTitle: 'मत्स्य',
    brandSubtitle: 'समुद्री सुरक्षा',
    navHeading: 'नेविगेशन',
    navHome: 'होम',
    navLive: 'लाइव ट्रैकिंग',
    navWeather: 'समुद्र मौसम',
    navRoute: 'सुरक्षित मार्ग',
    navVoice: 'आवाज़ गाइड',
    navSos: 'आपातकालीन SOS',
    navShore: 'तट नियंत्रण',
    navFishingZones: 'मत्स्य क्षेत्र (PFZ)',
    sosBtn: 'SOS',
    voicePill: 'बोलने के लिए दबाएं',
    toggleSubtitles: 'द्विभाषी',
    drawerHomeFooter: 'नाव: KA-04-MF-218 · GPS चालू',
    drawerShoreFooter: 'केंद्र: कारवार मुख्यालय',
    loadingLabel: 'समुद्री डेटा लोड हो रहा है...',
    retryLabel: 'पुनः प्रयास करें',
    backendOfflineBanner: 'मत्स्य सर्वर से जुड़ रहे हैं...',
    gpsLabel: 'GPS',
    gpsBrowser: 'लाइव डिवाइस GPS',
    gpsFallback: 'कारवार तटीय क्षेत्र',
    loginBtn: 'व्हाट्सएप लॉगिन',
    logoutBtn: 'लॉगआउट',
    loggedInBadge: 'सत्यापित मछुआरा',

    heroTitle: 'मत्स्य तटीय सुरक्षा',
    heroSub: 'नीचे दिए बड़े कार्ड दबाएं या आवाज़ सहायक से बात करें।',
    vesselStatusLabel: 'नाव की स्थिति',
    vesselName: 'नाव KA-04-MF-218 · सुरक्षित क्षेत्र',
    vesselBadge: 'GPS लाइव',
    vesselCoords: '14.8124° N, 74.1290° E · कारवार तट',
    cardLiveTitle: 'लाइव मैप और सीमा',
    cardLiveDesc: 'नाव की स्थिति और सुरक्षित सीमा देखें',
    cardLiveBadge: '14.2 किमी सुरक्षित',
    cardWeatherTitle: 'समुद्री मौसम चेतावनी',
    cardWeatherDesc: 'लहरें, हवा की गति और तूफान अलर्ट',
    cardWeatherBadge: '1.8 मी लहर',
    cardRouteTitle: 'सुरक्षित बंदरगाह मार्ग',
    cardRouteDesc: 'नज़दीकी सुरक्षित बंदरगाह का रास्ता',
    cardRouteBadge: 'कारवार 22 किमी',
    cardVoiceTitle: 'आवाज़ सहायक',
    cardVoiceDesc: 'अपनी भाषा में बोलकर जानकारी पाएं',
    cardVoiceBadge: 'हमेशा तैयार',
    cardSosTitle: 'आपातकालीन SOS',
    cardSosDesc: 'तुरंत मदद और GPS लोकेशन भेजें',
    cardSosBadge: 'एक-टैप मदद',
    cardShoreTitle: 'तट कमान केंद्र',
    cardShoreDesc: 'सभी नावों और SOS अलर्ट की निगरानी',
    cardShoreBadge: '14 नावें',
    cardLiveSub: 'Live Map & Border',
    cardWeatherSub: 'Sea Weather Alerts',
    cardRouteSub: 'Safe Harbour Route',
    cardVoiceSub: 'Voice Guide',
    cardSosSub: 'Emergency SOS',
    cardShoreSub: 'Shore Command',

    livePageTitle: 'लाइव ट्रैकिंग',
    simLabel: 'क्षेत्र जांच:',
    simSafe: 'सुरक्षित क्षेत्र',
    simBuffer: 'बफर (1.8 किमी)',
    simRestricted: 'प्रतिबंधित',
    safeBadge: 'सुरक्षित क्षेत्र',
    safeHeadline: 'सीमा से 14.2 किमी दूर',
    bufferBadge: 'बफर चेतावनी',
    bufferHeadline: 'सीमा से 1.8 किमी — पूर्व मुड़ें',
    dangerBadge: 'प्रतिबंधित सीमा',
    dangerHeadline: 'बफर के भीतर 0.3 किमी — तुरंत वापस मुड़ें',
    speakSafe: 'आप सुरक्षित क्षेत्र में हैं। समुद्री सीमा से 14.2 किलोमीटर दूर।',
    speakBuffer: 'सावधान। आप सीमा बफर के करीब हैं। पूर्व दिशा में मुड़ें।',
    speakDanger: 'खतरा। आप प्रतिबंधित सीमा में प्रवेश कर चुके हैं। तुरंत वापस मुड़ें।',
    readBtn: 'स्थिति सुनें',
    legendSafe: 'सुरक्षित क्षेत्र',
    legendBuffer: 'चेतावनी बफर (2 किमी)',
    legendDanger: 'प्रतिबंधित सीमा',
    harbourLabel: 'कारवार बंदरगाह',
    boatHeadingLabel: '042° NE · 8.4 kt',
    geofenceBannerLabel: 'PostGIS सीमा जांच',

    weatherTitle: 'समुद्री मौसम और अलर्ट',
    weatherUpdated: '10 मिनट पहले अपडेट · कारवार तट',
    weatherAlertBadge: 'तेज़ हवा चेतावनी',
    weatherAlertText: 'शाम 4 बजे के बाद हवा 18 नॉट तक बढ़ेगी। छोटी नावें जल्दी लौटें।',
    weatherSpeak: 'तेज़ हवा चेतावनी। लहरें 1.8 मीटर। शाम 4 बजे के बाद हवा 18 नॉट होगी।',
    weatherReadBtn: 'मौसम सुनें',
    m1Label: 'लहर की ऊंचाई',
    m2Label: 'हवा की गति',
    m3Label: 'दृश्यता',
    m4Label: 'अगला उच्च ज्वार',
    forecastHeading: 'अगले 6 घंटे का मौसम',
    t1Time: '12:00 – 15:00',
    t1Cond: '1.8 मी लहर · 14 kt NE',
    t2Time: '15:00 – 18:00',
    t2Cond: '2.2 मी लहर · 18 kt NE',
    t3Time: '18:00 – 21:00',
    t3Cond: '2.4 मी लहर · तेज़ झोंके',

    routeTitle: 'सुरक्षित बंदरगाह मार्ग',
    routeBadge: 'सुरक्षित मार्ग तैयार',
    routeBannerTitle: 'कारवार बंदरगाह · 22.4 किमी (1 घंटा 35 मिनट)',
    routeSpeak: 'कारवार बंदरगाह का सुरक्षित मार्ग 22.4 किलोमीटर है। उत्तर-पूर्व दिशा में चलें।',
    routeStartBtn: 'आवाज़ मार्गदर्शन शुरू करें',
    routeStopBtn: 'आवाज़ मार्गदर्शन बंद करें',
    routeActiveBtn: 'मार्गदर्शन चालू है',
    harboursHeading: 'नज़दीकी सुरक्षित बंदरगाह',
    h1Name: 'कारवार बंदरगाह',
    h1Sub: '22.4 किमी · शांत प्रवेश · खुला',
    h2Name: 'बेलेकेरी जेटी',
    h2Sub: '28.1 किमी · मध्यम लहरें · खुला',
    h3Name: 'तदरी पोर्ट',
    h3Sub: '41.6 किमी · सुरक्षित क्षेत्र · खुला',
    recomputeRouteBtn: 'सुरक्षित मार्ग खोजें',
    selectedHarbourLabel: 'चयनित बंदरगाह',

    voiceHeroTitle: 'माइक दबाकर सवाल पूछें',
    voiceHeroSub: 'हिन्दी, ಕನ್ನಡ, English, മലയാളം, தமிழ் में बोलें',
    micIdle: 'बोलने के लिए माइक दबाएं',
    micRecording: 'सुन रहे हैं... रोकने के लिए फिर दबाएं',
    micProcessing: 'ऑडियो और समुद्री डेटा जांचा जा रहा है...',
    promptLabel: 'आवाज़ उत्तर',
    promptPlaceholder: 'पूछें: "समुद्री सीमा कितनी दूर है?" या नीचे लिखें।',
    sendTextBtn: 'पूछें',
    quickHeading: 'त्वरित आवाज़ कमांड',
    q1: 'सीमा कहाँ है?',
    q2: 'मौसम जांचें',
    q3: 'बंदरगाह ले चलें',
    q4: 'SOS मदद भेजें',
    playAudioBtn: 'ऑडियो उत्तर सुनें',
    citationsLabel: 'आधिकारिक स्रोत',

    sosTitle: 'आपातकालीन SOS',
    sosSubtitle: 'आपके सहमति देने वाले आपातकालीन संपर्कों को अलर्ट भेजता है। तटरक्षक को सूचना नहीं जाती: 1554 पर कॉल करें।',
    gpsLabelSos: 'GPS: 14.8124° N, 74.1290° E',
    sosSendBtn: 'अभी SOS अलर्ट भेजें',
    sosSendingBtn: 'SOS भेजा जा रहा है...',
    sosCancelBtn: 'SOS रद्द करें',
    sosSentOk: 'SOS अलर्ट आपके आपातकालीन संपर्कों को भेजा गया। पहुँचने की पुष्टि नहीं है: 1554 पर भी कॉल करें।',
    sosCoastGuard: 'तटरक्षक हेल्पलाइन: 1554 · सीधे कॉल करें',
    sosNoneReached: 'SOS दर्ज हुआ, पर किसी संपर्क को अलर्ट नहीं गया। अभी 1554 या 112 पर कॉल करें।',
    sosFailed: 'SOS नहीं भेजा गया। अभी 1554 या 112 पर कॉल करें।',
    sosNoLocation: 'स्थान उपलब्ध नहीं',
    sosNoLocationSent: 'आपका स्थान नहीं भेजा गया। संपर्कों को बताएं कि आप कहाँ हैं।',
    sosCancelNotifyFailed: 'कुछ संपर्कों को रद्द होने की सूचना नहीं मिली। कृपया उन्हें कॉल करें।',
    templatesHeading: 'तुरंत संकट संदेश चुनें',
    tplEngineTitle: 'इंजन खराब',
    tplEngineSub: 'नाव बह रही है, टो मदद चाहिए',
    tplMedicalTitle: 'चिकित्सा आपातकाल',
    tplMedicalSub: 'घायल नाविक को तुरंत मदद चाहिए',
    tplFloodTitle: 'नाव में पानी भर रहा है',
    tplFloodSub: 'तुरंत बचाव और पंप की आवश्यकता',
    tplStormTitle: 'कोहरे / तूफान में फंसे',
    tplStormSub: 'दिशा मार्गदर्शन की आवश्यकता',
    sosNotePlaceholder: 'अतिरिक्त जानकारी (क्रू संख्या, समस्या)...',
    helplinesHeading: 'आधिकारिक आपातकालीन नंबर',

    shoreTitle: 'तट कमान निगरानी',
    shoreSub: 'नावों की लाइव सुरक्षा स्थिति · कारवार सेक्टर',
    kpiActiveLabel: 'सक्रिय नावें',
    kpiSafeLabel: 'सुरक्षित क्षेत्र',
    kpiCautionLabel: 'बफर चेतावनी',
    kpiSosLabel: 'SOS अलर्ट',
    boatsHeading: 'निगरानी में नावें',
    vessel1Meta: '14.920° N, 73.980° E · सीमा से 0.3 किमी · इंजन खराब',
    vessel1Btn: 'SOS जवाब दें',
    vessel2Meta: '14.865° N, 74.012° E · सीमा से 1.8 किमी · 9.1 kt',
    vessel2Btn: 'संपर्क करें',
    vessel3Meta: '14.812° N, 74.129° E · 14.2 किमी सुरक्षित · 8.4 kt',
    vessel3Btn: 'लोकेशन देखें',
    shoreAlertBtn: 'तटीय आवाज़ चेतावनी भेजें',
    shoreToastSent: 'सक्रिय नावों को चेतावनी प्रसारित कर दी गई है।',
    shoreMapHeading: 'फ्लीट रडार मानचित्र',
    shoreRefreshBtn: 'डेटा रीफ़्रेश करें',
    cardFishTitle: 'मत्स्य संभावित क्षेत्र',
    cardFishDesc: 'PFZ थर्मल फ्रंट, FAD बोय और सुरक्षित मछली स्थान',
    cardFishBadge: 'सक्रिय PFZ',
    cardFishSub: 'Fish Aggregation Zones (PFZ)',
    fishPageTitle: 'मत्स्य संभावित क्षेत्र (PFZ / FAD)',
    fishPageSub: 'सुरक्षा जांच के साथ नजदीकी PFZ और FAD मछली स्थान।',
    fishFilterAll: 'सभी क्षेत्र',
    fishNavigateBtn: 'क्षेत्र का मार्ग देखें',
    fishNavigatingBanner: 'सक्रिय मत्स्य मार्ग',
    fishSafeBadge: 'मछली पकड़ना सुरक्षित (GO)',
    fishCautionBadge: 'सावधानी आवश्यक',
    fishHoldBadge: 'मौसम / सीमा रोक (NO-GO)',
    fishWeatherHoldWarn: 'खराब मौसम या प्रतिबंधित सीमा के कारण अभी इस क्षेत्र में न जाएं।',
    fishSstLabel: 'समुद्री तापमान (SST)',
    fishChlLabel: 'क्लोरोफिल-a',
    fishDepthLabel: 'गहराई',
    fishConfidenceLabel: 'विश्वसनीयता',
    fishSpeciesLabel: 'संभावित मछलियां',
    fishOverlayToggle: 'मत्स्य क्षेत्र (PFZ)',
    fishEtaLabel: 'समय (8 नॉट)',
    fishHintDisclaimer: 'केवल उपग्रह संकेत — INCOIS और तटरक्षक (1554) सलाह का पालन करें।',
  },
  kn: {
    brandTitle: 'ಮತ್ಸ್ಯ',
    brandSubtitle: 'ಕಡಲ ಸುರಕ್ಷತೆ',
    navHeading: 'ನ್ಯಾವಿಗೇಷನ್',
    navHome: 'ಮುಖಪುಟ',
    navLive: 'ಲೈವ್ ಟ್ರ್ಯಾಕಿಂಗ್',
    navWeather: 'ಸಮುದ್ರ ಹವಾಮಾನ',
    navRoute: 'ಸುರಕ್ಷಿತ ದಾರಿ',
    navVoice: 'ಧ್ವನಿ ಸಹಾಯಕ',
    navSos: 'ತುರ್ತು SOS',
    navShore: 'ತೀರ ನಿಯಂತ್ರಣ',
    navFishingZones: 'ಮೀನು ವಲಯಗಳು (PFZ)',
    sosBtn: 'SOS',
    voicePill: 'ಮಾತನಾಡಲು ಒತ್ತಿ',
    toggleSubtitles: 'ದ್ವಿಭಾಷಾ',
    drawerHomeFooter: 'ದೋಣಿ: KA-04-MF-218 · GPS ಆನ್‌ಲೈನ್',
    drawerShoreFooter: 'ಕೇಂದ್ರ: ಕಾರವಾರ ಮುಖ್ಯ ಕಚೇರಿ',
    loadingLabel: 'ಸಮುದ್ರ ಮಾಹಿತಿ ಲೋಡ್ ಆಗುತ್ತಿದೆ...',
    retryLabel: 'ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ',
    backendOfflineBanner: 'ಮತ್ಸ್ಯ ಸರ್ವರ್‌ಗೆ ಸಂಪರ್ಕಿಸಲಾಗುತ್ತಿದೆ...',
    gpsLabel: 'GPS',
    gpsBrowser: 'ಲೈವ್ ಸಾಧನ GPS',
    gpsFallback: 'ಕಾರವಾರ ಕರಾವಳಿ',
    loginBtn: 'WhatsApp ಲಾಗಿನ್',
    logoutBtn: 'ಲಾಗ್ ಔಟ್',
    loggedInBadge: 'ದೃಢೀಕೃತ ಮೀನುಗಾರ',

    heroTitle: 'ಮತ್ಸ್ಯ ಕಡಲ ಸುರಕ್ಷತೆ',
    heroSub: 'ದೊಡ್ಡ ಕಾರ್ಡ್ ಒತ್ತಿ ಅಥವಾ ಧ್ವನಿ ಸಹಾಯಕನೊಂದಿಗೆ ಮಾತನಾಡಿ.',
    vesselStatusLabel: 'ದೋಣಿ ಸ್ಥಿತಿ',
    vesselName: 'ದೋಣಿ KA-04-MF-218 · ಸುರಕ್ಷಿತ ವಲಯ',
    vesselBadge: 'GPS ಲೈವ್',
    vesselCoords: '14.8124° N, 74.1290° E · ಕಾರವಾರ ಕರಾವಳಿ',
    cardLiveTitle: 'ಲೈವ್ ನಕ್ಷೆ ಮತ್ತು ಗಡಿ',
    cardLiveDesc: 'ದೋಣಿ ಸ್ಥಳ ಮತ್ತು ಗಡಿ ರೇಖೆ ನೋಡಿ',
    cardLiveBadge: '14.2 ಕಿ.ಮೀ ಸುರಕ್ಷಿತ',
    cardWeatherTitle: 'ಸಮುದ್ರ ಹವಾಮಾನ',
    cardWeatherDesc: 'ಅಲೆಗಳು, ಗಾಳಿಯ ವೇಗ ಮತ್ತು ಚಂಡಮಾರುತ ಎಚ್ಚರಿಕೆ',
    cardWeatherBadge: '1.8ಮೀ ಅಲೆ',
    cardRouteTitle: 'ಸುರಕ್ಷಿತ ಬಂದರು ದಾರಿ',
    cardRouteDesc: 'ಹತ್ತಿರದ ಸುರಕ್ಷಿತ ಬಂದರಿಗೆ ದಾರಿ',
    cardRouteBadge: 'ಕಾರವಾರ 22 ಕಿ.ಮೀ',
    cardVoiceTitle: 'ಧ್ವನಿ ಸಹಾಯಕ',
    cardVoiceDesc: 'ನಿಮ್ಮ ಭಾಷೆಯಲ್ಲಿ ಕಡಲ ಪ್ರಶ್ನೆ ಕೇಳಿ',
    cardVoiceBadge: 'ಯಾವಾಗಲೂ ಸಿದ್ಧ',
    cardSosTitle: 'ತುರ್ತು SOS',
    cardSosDesc: 'ತಕ್ಷಣ ಸಹಾಯ ಮತ್ತು GPS ಸ್ಥಳ ಕಳುಹಿಸಿ',
    cardSosBadge: 'ಒಂದು-ಟ್ಯಾಪ್ ಸಹಾಯ',
    cardShoreTitle: 'ತೀರ ನಿಯಂತ್ರಣ',
    cardShoreDesc: 'ದೋಣಿಗಳು ಮತ್ತು SOS ಎಚ್ಚರಿಕೆಗಳನ್ನು ಗಮನಿಸಿ',
    cardShoreBadge: '14 ದೋಣಿಗಳು',
    cardLiveSub: 'Live Map & Border',
    cardWeatherSub: 'Sea Weather Alerts',
    cardRouteSub: 'Safe Harbour Route',
    cardVoiceSub: 'Voice Guide',
    cardSosSub: 'Emergency SOS',
    cardShoreSub: 'Shore Command',

    livePageTitle: 'ಲೈವ್ ಟ್ರ್ಯಾಕಿಂಗ್',
    simLabel: 'ವಲಯ ಪರೀಕ್ಷೆ:',
    simSafe: 'ಸುರಕ್ಷಿತ ವಲಯ',
    simBuffer: 'ಬಫರ್ (1.8 ಕಿ.ಮೀ)',
    simRestricted: 'ನಿಷೇಧಿತ ಗಡಿ',
    safeBadge: 'ಸುರಕ್ಷಿತ ವಲಯ',
    safeHeadline: 'ಗಡಿಯಿಂದ 14.2 ಕಿ.ಮೀ ದೂರದಲ್ಲಿದೆ',
    bufferBadge: 'ಬಫರ್ ಎಚ್ಚರಿಕೆ',
    bufferHeadline: 'ಗಡಿಯಿಂದ 1.8 ಕಿ.ಮೀ — ಪೂರ್ವಕ್ಕೆ ತಿರುಗಿ',
    dangerBadge: 'ನಿಷೇಧಿತ ಗಡಿ ವಲಯ',
    dangerHeadline: 'ಗಡಿಯ ಒಳಗೆ 0.3 ಕಿ.ಮೀ — ತಕ್ಷಣ ಹಿಂದಿರುಗಿ',
    speakSafe: 'ನೀವು ಸುರಕ್ಷಿತ ವಲಯದಲ್ಲಿದ್ದೀರಿ. ಸಮುದ್ರ ಗಡಿಯಿಂದ 14.2 ಕಿಲೋಮೀಟರ್ ದೂರ.',
    speakBuffer: 'ಎಚ್ಚರಿಕೆ. ಸಮುದ್ರ ಗಡಿಯ ಹತ್ತಿರದಲ್ಲಿದ್ದೀರಿ. ಪೂರ್ವಕ್ಕೆ ತಿರುಗಿ.',
    speakDanger: 'ಅಪಾಯ. ನೀವು ನಿಷೇಧಿತ ಸಮುದ್ರ ಗಡಿಯನ್ನು ಪ್ರವೇಶಿಸಿದ್ದೀರಿ. ತಕ್ಷಣ ಹಿಂದಿರುಗಿ.',
    readBtn: 'ಸ್ಥಿತಿ ಕೇಳಿ',
    legendSafe: 'ಸುರಕ್ಷಿತ ವಲಯ',
    legendBuffer: 'ಎಚ್ಚರಿಕೆ ಬಫರ್ (2 ಕಿ.ಮೀ)',
    legendDanger: 'ನಿಷೇಧಿತ ಗಡಿ',
    harbourLabel: 'ಕಾರವಾರ ಬಂದರು',
    boatHeadingLabel: '042° NE · 8.4 kt',
    geofenceBannerLabel: 'PostGIS ಗಡಿ ಪರಿಶೀಲನೆ',

    weatherTitle: 'ಸಮುದ್ರ ಹವಾಮಾನ ಮತ್ತು ಎಚ್ಚರಿಕೆ',
    weatherUpdated: '10 ನಿಮಿಷಗಳ ಹಿಂದೆ · ಕಾರವಾರ ಕರಾವಳಿ',
    weatherAlertBadge: 'ಮಧ್ಯಮ ಗಾಳಿ ಎಚ್ಚರಿಕೆ',
    weatherAlertText: 'ಸಂಜೆ 4 ಗಂಟೆಯ ನಂತರ ಗಾಳಿ 18 ನಾಟ್‌ಗೆ ಹೆಚ್ಚಾಗಲಿದೆ. ಬೇಗ ಹಿಂತಿರುಗಿ.',
    weatherSpeak: 'ಮಧ್ಯಮ ಗಾಳಿ ಎಚ್ಚರಿಕೆ. ಅಲೆಗಳ ಎತ್ತರ 1.8 ಮೀಟರ್. ಸಂಜೆ 4 ಗಂಟೆಯ ನಂತರ ಗಾಳಿ 18 ನಾಟ್.',
    weatherReadBtn: 'ಹವಾಮಾನ ಕೇಳಿ',
    m1Label: 'ಅಲೆಯ ಎತ್ತರ',
    m2Label: 'ಗಾಳಿಯ ವೇಗ',
    m3Label: 'ದೃಷ್ಟಿಗೋಚರತೆ',
    m4Label: 'ಮುಂದಿನ ಉಬ್ಬರ',
    forecastHeading: 'ಮುಂದಿನ 6 ಗಂಟೆಗಳ ಮುನ್ಸೂಚನೆ',
    t1Time: '12:00 – 15:00',
    t1Cond: '1.8 ಮೀ ಅಲೆ · 14 kt NE',
    t2Time: '15:00 – 18:00',
    t2Cond: '2.2 ಮೀ ಅಲೆ · 18 kt NE',
    t3Time: '18:00 – 21:00',
    t3Cond: '2.4 ಮೀ ಅಲೆ · ಗಾಳಿ ರಭಸ',

    routeTitle: 'ಸುರಕ್ಷಿತ ಬಂದರು ದಾರಿ',
    routeBadge: 'ಸುರಕ್ಷಿತ ದಾರಿ ಸಿದ್ಧವಾಗಿದೆ',
    routeBannerTitle: 'ಕಾರವಾರ ಬಂದರು · 22.4 ಕಿ.ಮೀ (1 ಗಂಟೆ 35 ನಿ)',
    routeSpeak: 'ಕಾರವಾರ ಬಂದರಿಗೆ ಸುರಕ್ಷಿತ ದಾರಿ 22.4 ಕಿಲೋಮೀಟರ್. ಈಶಾನ್ಯ ದಿಕ್ಕಿನಲ್ಲಿ ಚಲಿಸಿ.',
    routeStartBtn: 'ಧ್ವನಿ ಮಾರ್ಗದರ್ಶನ ಪ್ರಾರಂಭಿಸಿ',
    routeStopBtn: 'ಧ್ವನಿ ಮಾರ್ಗದರ್ಶನ ನಿಲ್ಲಿಸಿ',
    routeActiveBtn: 'ಮಾರ್ಗದರ್ಶನ ಸಕ್ರಿಯವಾಗಿದೆ',
    harboursHeading: 'ಹತ್ತಿರದ ಸುರಕ್ಷಿತ ಬಂದರುಗಳು',
    h1Name: 'ಕಾರವಾರ ಬಂದರು',
    h1Sub: '22.4 ಕಿ.ಮೀ · ಶಾಂತ ಪ್ರವೇಶ · ತೆರೆದಿದೆ',
    h2Name: 'ಬೇಲೇಕೇರಿ ಜೆಟ್ಟಿ',
    h2Sub: '28.1 ಕಿ.ಮೀ · ಮಧ್ಯಮ ಅಲೆ · ತೆರೆದಿದೆ',
    h3Name: 'ತದ್ರಿ ಬಂದರು',
    h3Sub: '41.6 ಕಿ.ಮೀ · ಸುರಕ್ಷಿತ ವಲಯ · ತೆರೆದಿದೆ',
    recomputeRouteBtn: 'ಸುರಕ್ಷಿತ ದಾರಿ ಹುಡುಕಿ',
    selectedHarbourLabel: 'ಆಯ್ಕೆಯಾದ ಬಂದರು',

    voiceHeroTitle: 'ಒತ್ತಿ ಮಾತನಾಡಿ',
    voiceHeroSub: 'ಕನ್ನಡ, English, हिन्दी, മലയാളം, தமிழ் ಭಾಷೆಗಳಲ್ಲಿ ಲಭ್ಯ',
    micIdle: 'ಮಾತನಾಡಲು ಮೈಕ್ ಒತ್ತಿ',
    micRecording: 'ಕೇಳುತ್ತಿದೆ... ನಿಲ್ಲಿಸಲು ಮತ್ತೆ ಒತ್ತಿ',
    micProcessing: 'ಮಾತನ್ನು ಪರಿಶೀಲಿಸಲಾಗುತ್ತಿದೆ...',
    promptLabel: 'ಧ್ವನಿ ಉತ್ತರ',
    promptPlaceholder: 'ಕೇಳಿ: "ಗಡಿ ಎಷ್ಟು ದೂರದಲ್ಲಿದೆ?" ಅಥವಾ ಕೆಳಗೆ ಟೈಪ್ ಮಾಡಿ.',
    sendTextBtn: 'ಕೇಳಿ',
    quickHeading: 'ತ್ವರಿತ ಧ್ವನಿ ಆದೇಶಗಳು',
    q1: 'ಗಡಿ ಎಲ್ಲಿದೆ?',
    q2: 'ಹವಾಮಾನ ನೋಡಿ',
    q3: 'ಬಂದರಿಗೆ ದಾರಿ ತೋರಿಸಿ',
    q4: 'SOS ಸಹಾಯ ಕಳುಹಿಸಿ',
    playAudioBtn: 'ಧ್ವನಿ ಉತ್ತರ ಕೇಳಿ',
    citationsLabel: 'ಅಧಿಕೃತ ಮೂಲಗಳು',

    sosTitle: 'ತುರ್ತು SOS ಎಚ್ಚರಿಕೆ',
    sosSubtitle: 'ನಿಮ್ಮ ಒಪ್ಪಿಗೆ ನೀಡಿದ ತುರ್ತು ಸಂಪರ್ಕಗಳಿಗೆ ಎಚ್ಚರಿಕೆ ಕಳುಹಿಸುತ್ತದೆ. ಕರಾವಳಿ ಕಾವಲು ಪಡೆಗೆ ಹೋಗುವುದಿಲ್ಲ: 1554 ಕ್ಕೆ ಕರೆ ಮಾಡಿ.',
    gpsLabelSos: 'GPS: 14.8124° N, 74.1290° E',
    sosSendBtn: 'ಈಗ SOS ಎಚ್ಚರಿಕೆ ಕಳುಹಿಸಿ',
    sosSendingBtn: 'SOS ಕಳುಹಿಸಲಾಗುತ್ತಿದೆ...',
    sosCancelBtn: 'SOS ರದ್ದುಗೊಳಿಸಿ',
    sosSentOk: 'SOS ಎಚ್ಚರಿಕೆಯನ್ನು ನಿಮ್ಮ ತುರ್ತು ಸಂಪರ್ಕಗಳಿಗೆ ಕಳುಹಿಸಲಾಗಿದೆ. ತಲುಪಿದ್ದು ಖಚಿತವಾಗಿಲ್ಲ: 1554 ಕ್ಕೂ ಕರೆ ಮಾಡಿ.',
    sosCoastGuard: 'ಕೋಸ್ಟ್ ಗಾರ್ಡ್ ಸಹಾಯವಾಣಿ: 1554 · ನೇರವಾಗಿ ಕರೆ ಮಾಡಿ',
    sosNoneReached: 'SOS ದಾಖಲಾಗಿದೆ, ಆದರೆ ಯಾವುದೇ ಸಂಪರ್ಕಕ್ಕೆ ಎಚ್ಚರಿಕೆ ಹೋಗಿಲ್ಲ. ಈಗಲೇ 1554 ಅಥವಾ 112 ಕ್ಕೆ ಕರೆ ಮಾಡಿ.',
    sosFailed: 'SOS ಕಳುಹಿಸಲಾಗಿಲ್ಲ. ಈಗಲೇ 1554 ಅಥವಾ 112 ಕ್ಕೆ ಕರೆ ಮಾಡಿ.',
    sosNoLocation: 'ಸ್ಥಳ ಲಭ್ಯವಿಲ್ಲ',
    sosNoLocationSent: 'ನಿಮ್ಮ ಸ್ಥಳವನ್ನು ಕಳುಹಿಸಲಾಗಿಲ್ಲ. ನೀವು ಎಲ್ಲಿದ್ದೀರಿ ಎಂದು ಸಂಪರ್ಕಗಳಿಗೆ ತಿಳಿಸಿ.',
    sosCancelNotifyFailed: 'ಕೆಲವು ಸಂಪರ್ಕಗಳಿಗೆ ರದ್ದತಿ ಮಾಹಿತಿ ಹೋಗಿಲ್ಲ. ದಯವಿಟ್ಟು ಅವರಿಗೆ ಕರೆ ಮಾಡಿ.',
    templatesHeading: 'ಒಂದು-ಟ್ಯಾಪ್ ತುರ್ತು ಸಂದೇಶ',
    tplEngineTitle: 'ಎಂಜಿನ್ ವೈಫಲ್ಯ',
    tplEngineSub: 'ದೋಣಿ ತೇಲುತ್ತಿದೆ, ಎಳೆಯಲು ಸಹಾಯ ಬೇಕು',
    tplMedicalTitle: 'ವೈದ್ಯಕೀಯ ತುರ್ತು',
    tplMedicalSub: 'ಗಾಯಗೊಂಡ ಸಿಬ್ಬಂದಿಗೆ ತಕ್ಷಣ ಸಹಾಯ ಬೇಕು',
    tplFloodTitle: 'ದೋಣಿಗೆ ನೀರು ನುಗ್ಗುತ್ತಿದೆ',
    tplFloodSub: 'ತಕ್ಷಣ ರಕ್ಷಣೆ ಮತ್ತು ಪಂಪ್ ಅಗತ್ಯವಿದೆ',
    tplStormTitle: 'ಮಂಜು / ಚಂಡಮಾರುತದಲ್ಲಿ ದಾರಿ ತಪ್ಪಿದೆ',
    tplStormSub: 'ದಿಕ್ಕಿನ ಮಾರ್ಗದರ್ಶನ ಬೇಕಾಗಿದೆ',
    sosNotePlaceholder: 'ಹೆಚ್ಚುವರಿ ವಿವರಗಳು (ಸಿಬ್ಬಂದಿ ಸಂಖ್ಯೆ, ಸಮಸ್ಯೆ)...',
    helplinesHeading: 'ಅಧಿಕೃತ ತುರ್ತು ಸಹಾಯವಾಣಿ',

    shoreTitle: 'ತೀರ ನಿಯಂತ್ರಣ ಕೇಂದ್ರ',
    shoreSub: 'ದೋಣಿಗಳ ಲೈವ್ ಸುರಕ್ಷತಾ ಮಾಹಿತಿ · ಕಾರವಾರ ವಲಯ',
    kpiActiveLabel: 'ಸಕ್ರಿಯ ದೋಣಿಗಳು',
    kpiSafeLabel: 'ಸುರಕ್ಷಿತ ವಲಯ',
    kpiCautionLabel: 'ಬಫರ್ ಎಚ್ಚರಿಕೆ',
    kpiSosLabel: 'SOS ಎಚ್ಚರಿಕೆಗಳು',
    boatsHeading: 'ಗಮನದಲ್ಲಿರುವ ದೋಣಿಗಳು',
    vessel1Meta: '14.920° N, 73.980° E · ಗಡಿಗೆ 0.3 ಕಿ.ಮೀ · ಎಂಜಿನ್ ವೈಫಲ್ಯ',
    vessel1Btn: 'SOS ಸ್ಪಂದಿಸಿ',
    vessel2Meta: '14.865° N, 74.012° E · ಗಡಿಗೆ 1.8 ಕಿ.ಮೀ · 9.1 kt',
    vessel2Btn: 'ದೋಣಿಗೆ ಕರೆ ಮಾಡಿ',
    vessel3Meta: '14.812° N, 74.129° E · 14.2 ಕಿ.ಮೀ ಸುರಕ್ಷಿತ · 8.4 kt',
    vessel3Btn: 'ಸ್ಥಳ ನೋಡಿ',
    shoreAlertBtn: 'ಕರಾವಳಿ ಧ್ವನಿ ಎಚ್ಚರಿಕೆ ಕಳುಹಿಸಿ',
    shoreToastSent: 'ಎಲ್ಲಾ ದೋಣಿಗಳಿಗೆ ಎಚ್ಚರಿಕೆ ಕಳುಹಿಸಲಾಗಿದೆ.',
    shoreMapHeading: 'ದೋಣಿಗಳ ರೇಡಾರ್ ನಕ್ಷೆ',
    shoreRefreshBtn: 'ಮಾಹಿತಿ ನವೀಕರಿಸಿ',
    cardFishTitle: 'ಮೀನು ಲಭ್ಯತೆ ವಲಯಗಳು',
    cardFishDesc: 'PFZ ಉಷ್ಣ ರೇಖೆಗಳು, FAD ಬೋಯ್ ಮತ್ತು ಸುರಕ್ಷಿತ ಮೀನುಗಾರಿಕೆ ತಾಣಗಳು',
    cardFishBadge: 'ಸಕ್ರಿಯ PFZ',
    cardFishSub: 'Fish Aggregation Zones (PFZ)',
    fishPageTitle: 'ಮೀನು ಲಭ್ಯತೆ ಮತ್ತು PFZ ನಕ್ಷೆ',
    fishPageSub: 'ಸುರಕ್ಷತಾ ಪರಿಶೀಲನೆಯೊಂದಿಗೆ ಹತ್ತಿರದ PFZ ಮತ್ತು FAD ವಲಯಗಳು.',
    fishFilterAll: 'ಎಲ್ಲಾ ವಲಯಗಳು',
    fishNavigateBtn: 'ವಲಯಕ್ಕೆ ಮಾರ್ಗ ತೋರಿಸಿ',
    fishNavigatingBanner: 'ಸಕ್ರಿಯ ಮೀನು ವಲಯ ಮಾರ್ಗ',
    fishSafeBadge: 'ಮೀನುಗಾರಿಕೆ ಸುರಕ್ಷಿತ (GO)',
    fishCautionBadge: 'ಎಚ್ಚರಿಕೆ ಅಗತ್ಯ',
    fishHoldBadge: 'ಹವಾಮಾನ / ಗಡಿ ತಡೆ (NO-GO)',
    fishWeatherHoldWarn: 'ಪ್ರತಿಕೂಲ ಹವಾಮಾನ ಅಥವಾ ನಿರ್ಬಂಧಿತ ಗಡಿಯಿಂದಾಗಿ ಇಲ್ಲಿ ಮೀನುಗಾರಿಕೆ ನಿಷೇಧಿಸಲಾಗಿದೆ.',
    fishSstLabel: 'ಸಮುದ್ರ ಉಷ್ಣತೆ (SST)',
    fishChlLabel: 'ಕ್ಲೋರೋಫಿಲ್-a',
    fishDepthLabel: 'ಆಳ',
    fishConfidenceLabel: 'ನಂಬಿಕೆ ಮಟ್ಟ',
    fishSpeciesLabel: 'ಪ್ರಮುಖ ಮೀನು ಪ್ರಭೇದಗಳು',
    fishOverlayToggle: 'ಮೀನು ವಲಯಗಳು (PFZ)',
    fishEtaLabel: 'ಪ್ರಯಾಣ ಸಮಯ (8 kt)',
    fishHintDisclaimer: 'ಉಪಗ್ರಹ ಮಾಹಿತಿ ಮಾತ್ರ — INCOIS / ಕರಾವಳಿ ರಕ್ಷಣಾ (1554) ಎಚ್ಚರಿಕೆ ಪಾಲಿಸಿ.',
  },
  ml: {
    brandTitle: 'മത്സ്യ',
    brandSubtitle: 'കടൽ സുരക്ഷ',
    navHeading: 'നാവിഗേഷൻ',
    navHome: 'ഹോം',
    navLive: 'ലൈവ് ട്രാക്കിംഗ്',
    navWeather: 'കടൽ കാലാവസ്ഥ',
    navRoute: 'സുരക്ഷിത വഴി',
    navVoice: 'ശബ്ദ സഹായി',
    navSos: 'അടിയന്തര SOS',
    navShore: 'തീര നിയന്ത്രണം',
    navFishingZones: 'മത്സ്യ മേഖലകൾ (PFZ)',
    sosBtn: 'SOS',
    voicePill: 'സംസാരിക്കാൻ അമർത്തുക',
    toggleSubtitles: 'ദ്വിഭാഷ',
    drawerHomeFooter: 'ബോട്ട്: KA-04-MF-218 · GPS ഓൺലൈൻ',
    drawerShoreFooter: 'സ്റ്റേഷൻ: കാർവാർ HQ',
    loadingLabel: 'കടൽ വിവരങ്ങൾ ലോഡ് ചെയ്യുന്നു...',
    retryLabel: 'വീണ്ടും ശ്രമിക്കുക',
    backendOfflineBanner: 'മത്സ്യ സെർവറുമായി ബന്ധപ്പെടുന്നു...',
    gpsLabel: 'GPS',
    gpsBrowser: 'ലൈവ് ഉപകരണ GPS',
    gpsFallback: 'കാർവാർ തീരം',
    loginBtn: 'WhatsApp ലോഗിൻ',
    logoutBtn: 'ലോഗൗട്ട്',
    loggedInBadge: 'സാധൂകരിച്ച മത്സ്യത്തൊഴിലാളി',

    heroTitle: 'മത്സ്യ തീരദേശ സുരക്ഷ',
    heroSub: 'വലിയ കാർഡ് അമർത്തുക അല്ലെങ്കിൽ ശബ്ദ സഹായിയോട് സംസാരിക്കുക.',
    vesselStatusLabel: 'ബോട്ട് നില',
    vesselName: 'ബോട്ട് KA-04-MF-218 · സുരക്ഷിത മേഖല',
    vesselBadge: 'GPS ലൈവ്',
    vesselCoords: '14.8124° N, 74.1290° E · കാർവാർ തീരം',
    cardLiveTitle: 'ലൈവ് മാപ്പും അതിർത്തിയും',
    cardLiveDesc: 'ബോട്ട് സ്ഥാനവും സുരക്ഷിത അതിർത്തിയും കാണുക',
    cardLiveBadge: '14.2 കി.മീ സുരക്ഷിതം',
    cardWeatherTitle: 'കടൽ കാലാവസ്ഥ മുന്നറിയിപ്പ്',
    cardWeatherDesc: 'തിരമാല, കാറ്റിന്റെ വേഗത, ചുഴലിക്കാറ്റ്',
    cardWeatherBadge: '1.8മീ തിരമാല',
    cardRouteTitle: 'സുരക്ഷിത ഹാർബർ വഴി',
    cardRouteDesc: 'അടുത്തുള്ള സുരക്ഷിത ഹാർബറിലേക്ക്',
    cardRouteBadge: 'കാർവാർ 22 കി.മീ',
    cardVoiceTitle: 'ശബ്ദ സഹായി',
    cardVoiceDesc: 'നിങ്ങളുടെ ഭാഷയിൽ സംശയങ്ങൾ ചോദിക്കൂ',
    cardVoiceBadge: 'എപ്പോഴും തയ്യാർ',
    cardSosTitle: 'അടിയന്തര SOS',
    cardSosDesc: 'ഉടൻ സഹായവും GPS ലൊക്കേഷനും അയയ്ക്കൂ',
    cardSosBadge: 'ഒറ്റ ടാപ്പ് സഹായം',
    cardShoreTitle: 'തീരദേശ കമാൻഡ്',
    cardShoreDesc: 'ബോട്ടുകളും SOS അലേർട്ടുകളും നിരീക്ഷിക്കൂ',
    cardShoreBadge: '14 ബോട്ടുകൾ',
    cardLiveSub: 'Live Map & Border',
    cardWeatherSub: 'Sea Weather Alerts',
    cardRouteSub: 'Safe Harbour Route',
    cardVoiceSub: 'Voice Guide',
    cardSosSub: 'Emergency SOS',
    cardShoreSub: 'Shore Command',

    livePageTitle: 'ലൈവ് ട്രാക്കിംഗ്',
    simLabel: 'മേഖല പരിശോധന:',
    simSafe: 'സുരക്ഷിത മേഖല',
    simBuffer: 'ബഫർ (1.8 കി.മീ)',
    simRestricted: 'നിരോധിത അതിർത്തി',
    safeBadge: 'സുരക്ഷിത മേഖല',
    safeHeadline: 'അതിർത്തിയിൽ നിന്ന് 14.2 കി.മീ അകലെ',
    bufferBadge: 'ബഫർ മുന്നറിയിപ്പ്',
    bufferHeadline: 'അതിർത്തിയിൽ നിന്ന് 1.8 കി.മീ — കിഴക്കോട്ട് തിരിയുക',
    dangerBadge: 'നിരോധിത അതിർത്തി',
    dangerHeadline: 'ബഫറിനുള്ളിൽ 0.3 കി.മീ — ഉടൻ മടങ്ങുക',
    speakSafe: 'സുരക്ഷിത മേഖല. സമുദ്ര അതിർത്തിയിൽ നിന്ന് 14.2 കിലോമീറ്റർ അകലെയാണ്.',
    speakBuffer: 'ജാഗ്രത. അതിർത്തിക്ക് അടുത്താണ്. കിഴക്കോട്ട് തിരിയുക.',
    speakDanger: 'അപകടം. നിരോധിത മേഖലയിൽ പ്രവേശിച്ചു. ഉടൻ മടങ്ങുക.',
    readBtn: 'നില വായിക്കുക',
    legendSafe: 'സുരക്ഷിത മേഖല',
    legendBuffer: 'ജാഗ്രതാ ബഫർ (2 കി.മീ)',
    legendDanger: 'നിരോധിത അതിർത്തി',
    harbourLabel: 'കാർവാർ ഹാർബർ',
    boatHeadingLabel: '042° NE · 8.4 kt',
    geofenceBannerLabel: 'PostGIS അതിർത്തി പരിശോധന',

    weatherTitle: 'കടൽ കാലാവസ്ഥയും മുന്നറിയിപ്പും',
    weatherUpdated: '10 മിനിറ്റ് മുമ്പ് · കാർവാർ തീരം',
    weatherAlertBadge: 'മിതമായ കാറ്റ് മുന്നറിയിപ്പ്',
    weatherAlertText: 'വൈകിട്ട് 4 മണിക്ക് ശേഷം കാറ്റ് 18 നോട്ടാകും. നേരത്തെ മടങ്ങുക.',
    weatherSpeak: 'മിതമായ കാറ്റ് മുന്നറിയിപ്പ്. തിരമാല 1.8 മീറ്റർ. 4 മണിക്ക് ശേഷം കാറ്റ് 18 നോട്ട്.',
    weatherReadBtn: 'കാലാവസ്ഥ കേൾക്കുക',
    m1Label: 'തിരമാല ഉയരം',
    m2Label: 'കാറ്റിന്റെ വേഗത',
    m3Label: 'ദൃശ്യപരത',
    m4Label: 'അടുത്ത വേലിയേറ്റം',
    forecastHeading: 'അടുത്ത 6 മണിക്കൂർ',
    t1Time: '12:00 – 15:00',
    t1Cond: '1.8 മീ തിരമാല · 14 kt NE',
    t2Time: '15:00 – 18:00',
    t2Cond: '2.2 മീ തിരമാല · 18 kt NE',
    t3Time: '18:00 – 21:00',
    t3Cond: '2.4 മീ തിരമാല · ശക്തമായ കാറ്റ്',

    routeTitle: 'സുരക്ഷിത ഹാർബർ വഴി',
    routeBadge: 'സുരക്ഷിത വഴി തയ്യാർ',
    routeBannerTitle: 'കാർവാർ ഹാർബർ · 22.4 കി.മീ (1മ 35മി)',
    routeSpeak: 'കാർവാർ ഹാർബറിലേക്കുള്ള വഴി 22.4 കിലോമീറ്ററാണ്. വടക്കുകിഴക്ക് ദിശയിൽ പോകുക.',
    routeStartBtn: 'ശബ്ദ നിർദ്ദേശം തുടങ്ങുക',
    routeStopBtn: 'ശബ്ദ നിർദ്ദേശം നിർത്തുക',
    routeActiveBtn: 'ശബ്ദ നിർദ്ദേശം സജീവം',
    harboursHeading: 'അടുത്തുള്ള സുരക്ഷിത ഹാർബറുകൾ',
    h1Name: 'കാർവാർ ഹാർബർ',
    h1Sub: '22.4 കി.മീ · ശാന്തം · തുറന്നത്',
    h2Name: 'ബേലേക്കേരി ജെട്ടി',
    h2Sub: '28.1 കി.മീ · മിതമായ തിര · തുറന്നത്',
    h3Name: 'തദ്രി പോർട്ട്',
    h3Sub: '41.6 കി.മീ · സുരക്ഷിതം · തുറന്നത്',
    recomputeRouteBtn: 'സുരക്ഷിത വഴി കണ്ടെത്തുക',
    selectedHarbourLabel: 'തിരഞ്ഞെടുത്ത ഹാർബർ',

    voiceHeroTitle: 'അമർത്തി ചോദ്യം ചോദിക്കുക',
    voiceHeroSub: 'മലയാളം, English, हिन्दी, ಕನ್ನಡ, தமிழ் പിന്തുണ',
    micIdle: 'സംസാരിക്കാൻ മൈക്ക് അമർത്തുക',
    micRecording: 'ശ്രദ്ധിക്കുന്നു... നിർത്താൻ വീണ്ടും അമർത്തുക',
    micProcessing: 'ഓഡിയോയും കടൽ വിവരങ്ങളും പരിശോധിക്കുന്നു...',
    promptLabel: 'ശബ്ദ മറുപടി',
    promptPlaceholder: 'ചോദിക്കുക: "അതിർത്തി എത്ര ദൂരെയാണ്?" അല്ലെങ്കിൽ ടൈപ്പ് ചെയ്യുക.',
    sendTextBtn: 'ചോദിക്കുക',
    quickHeading: 'വേഗത്തിലുള്ള കമാൻഡുകൾ',
    q1: 'അതിർത്തി എവിടെയാണ്?',
    q2: 'കടൽ കാലാവസ്ഥ നോക്കുക',
    q3: 'ഹാർബറിലേക്ക് നയിക്കുക',
    q4: 'SOS സഹായം അയയ്ക്കുക',
    playAudioBtn: 'ശബ്ദ മറുപടി കേൾക്കുക',
    citationsLabel: 'ഔദ്യോഗിക സ്രോതസ്സുകൾ',

    sosTitle: 'അടിയന്തര SOS അലേർട്ട്',
    sosSubtitle: 'സമ്മതം നൽകിയ അടിയന്തര കോൺടാക്റ്റുകൾക്ക് അലേർട്ട് അയയ്ക്കുന്നു. കോസ്റ്റ് ഗാർഡിനെ അറിയിക്കുന്നില്ല: 1554-ൽ വിളിക്കുക.',
    gpsLabelSos: 'GPS: 14.8124° N, 74.1290° E',
    sosSendBtn: 'ഇപ്പോൾ SOS അയയ്ക്കുക',
    sosSendingBtn: 'SOS അയയ്ക്കുന്നു...',
    sosCancelBtn: 'SOS റദ്ദാക്കുക',
    sosSentOk: 'SOS അലേർട്ട് നിങ്ങളുടെ അടിയന്തര കോൺടാക്റ്റുകൾക്ക് അയച്ചു. ലഭിച്ചെന്ന് ഉറപ്പില്ല: 1554-ലും വിളിക്കുക.',
    sosCoastGuard: 'കോസ്റ്റ് ഗാർഡ് ഹെൽപ്പ്‌ലൈൻ: 1554 · നേരിട്ട് വിളിക്കുക',
    sosNoneReached: 'SOS രേഖപ്പെടുത്തി, പക്ഷേ ഒരു കോൺടാക്റ്റിനും അലേർട്ട് പോയില്ല. ഉടൻ 1554 അല്ലെങ്കിൽ 112-ൽ വിളിക്കുക.',
    sosFailed: 'SOS അയച്ചിട്ടില്ല. ഉടൻ 1554 അല്ലെങ്കിൽ 112-ൽ വിളിക്കുക.',
    sosNoLocation: 'സ്ഥാനം ലഭ്യമല്ല',
    sosNoLocationSent: 'നിങ്ങളുടെ സ്ഥാനം അയച്ചിട്ടില്ല. നിങ്ങൾ എവിടെയാണെന്ന് കോൺടാക്റ്റുകളെ അറിയിക്കുക.',
    sosCancelNotifyFailed: 'ചില കോൺടാക്റ്റുകളെ റദ്ദാക്കിയത് അറിയിക്കാനായില്ല. ദയവായി അവരെ വിളിക്കുക.',
    templatesHeading: 'ഒറ്റ ടാപ്പ് അപകട സന്ദേശം',
    tplEngineTitle: 'എഞ്ചിൻ തകരാർ',
    tplEngineSub: 'ബോട്ട് ഒഴുകുന്നു, സഹായം വേണം',
    tplMedicalTitle: 'ആരോഗ്യ അടിയന്തരം',
    tplMedicalSub: 'പരിക്കേറ്റ ജീവനക്കാരന് സഹായം വേണം',
    tplFloodTitle: 'ബോട്ടിൽ വെള്ളം കയറുന്നു',
    tplFloodSub: 'ഉടൻ രക്ഷാപ്രവർത്തനം ആവശ്യമാണ്',
    tplStormTitle: 'മൂടൽമഞ്ഞിൽ / കൊടുങ്കാറ്റിൽ കുടുങ്ങി',
    tplStormSub: 'ദിശാ സഹായം ആവശ്യമാണ്',
    sosNotePlaceholder: 'കൂടുതൽ വിവരങ്ങൾ (ക്രൂ എണ്ണം, പ്രശ്നം)...',
    helplinesHeading: 'ഔദ്യോഗിക അടിയന്തര നമ്പറുകൾ',

    shoreTitle: 'തീരദേശ കമാൻഡ് മോണിറ്റർ',
    shoreSub: 'ബോട്ടുകളുടെ തത്സമയ സുരക്ഷാ വിവരങ്ങൾ · കാർവാർ',
    kpiActiveLabel: 'സജീവ ബോട്ടുകൾ',
    kpiSafeLabel: 'സുരക്ഷിതം',
    kpiCautionLabel: 'ബഫർ ജാഗ്രത',
    kpiSosLabel: 'SOS അലേർട്ടുകൾ',
    boatsHeading: 'നിരീക്ഷണത്തിലുള്ള ബോട്ടുകൾ',
    vessel1Meta: '14.920° N, 73.980° E · അതിർത്തി 0.3 കി.മീ · എഞ്ചിൻ തകരാർ',
    vessel1Btn: 'SOS പ്രതികരിക്കുക',
    vessel2Meta: '14.865° N, 74.012° E · അതിർത്തി 1.8 കി.മീ · 9.1 kt',
    vessel2Btn: 'വിളിക്കുക',
    vessel3Meta: '14.812° N, 74.129° E · 14.2 കി.മീ സുരക്ഷിതം · 8.4 kt',
    vessel3Btn: 'സ്ഥലം കാണുക',
    shoreAlertBtn: 'തീരദേശ ശബ്ദ മുന്നറിയിപ്പ് അയയ്ക്കുക',
    shoreToastSent: 'സജീവ ബോട്ടുകളിലേക്ക് മുന്നറിയിപ്പ് അയച്ചു.',
    shoreMapHeading: 'ഫ്ലീറ്റ് റഡാർ മാപ്പ്',
    shoreRefreshBtn: 'പുതുക്കുക',
    cardFishTitle: 'മത്സ്യ ലഭ്യതാ മേഖലകൾ',
    cardFishDesc: 'PFZ താപ മേഖലകൾ, FAD ബോയ്, സുരക്ഷിത മത്സ്യബന്ധന സ്ഥലങ്ങൾ',
    cardFishBadge: 'സജീവ PFZ',
    cardFishSub: 'Fish Aggregation Zones (PFZ)',
    fishPageTitle: 'മത്സ്യ ലഭ്യതാ (PFZ / FAD) ഭൂപടം',
    fishPageSub: 'സുരക്ഷാ പരിശോധനയോടെ അടുത്തുള്ള PFZ, FAD കേന്ദ്രങ്ങൾ.',
    fishFilterAll: 'എല്ലാ മേഖലകളും',
    fishNavigateBtn: 'മേഖലയിലേക്കുള്ള വഴി',
    fishNavigatingBanner: 'സജീവ മേഖല പാത',
    fishSafeBadge: 'സുരക്ഷിതം (GO)',
    fishCautionBadge: 'ജാഗ്രത വേണം',
    fishHoldBadge: 'കാലാവസ്ഥ / അതിർത്തി തടസ്സം',
    fishWeatherHoldWarn: 'മോശം കാലാവസ്ഥയോ നിരോധിത മേഖലയോ കാരണം ഇപ്പോൾ ഇവിടെ പോകരുത്.',
    fishSstLabel: 'കടൽ താപനില (SST)',
    fishChlLabel: 'ക്ലോറോഫിൽ-a',
    fishDepthLabel: 'ആഴം',
    fishConfidenceLabel: 'വിശ്വാസ്യത',
    fishSpeciesLabel: 'പ്രധാന മത്സ്യങ്ങൾ',
    fishOverlayToggle: 'മത്സ്യ മേഖലകൾ (PFZ)',
    fishEtaLabel: 'സമയം (8 നോട്ട്)',
    fishHintDisclaimer: 'ഉപഗ്രഹ സൂചന മാത്രം — INCOIS / കോസ്റ്റ് ഗാർഡ് (1554) മുന്നറിയിപ്പ് പാലിക്കുക.',
  },
  ta: {
    brandTitle: 'மத்ஸ்யா',
    brandSubtitle: 'கடல் பாதுகாப்பு',
    navHeading: 'வழிசெலுத்தல்',
    navHome: 'முகப்பு',
    navLive: 'நேரலை கண்காணிப்பு',
    navWeather: 'கடல் வானிலை',
    navRoute: 'பாதுகாப்பான வழி',
    navVoice: 'குரல் வழிகாட்டி',
    navSos: 'அவசர SOS',
    navShore: 'கரை கட்டுப்பாடு',
    navFishingZones: 'மீன் மண்டலங்கள் (PFZ)',
    sosBtn: 'SOS',
    voicePill: 'பேச தட்டவும்',
    toggleSubtitles: 'இருமொழி',
    drawerHomeFooter: 'படகு: KA-04-MF-218 · GPS ஆன்லைன்',
    drawerShoreFooter: 'நிலையம்: கார்வார் தலைமையகம்',
    loadingLabel: 'கடல் தகவல் ஏற்றப்படுகிறது...',
    retryLabel: 'மீண்டும் முயற்சிக்கவும்',
    backendOfflineBanner: 'மத்ஸ்யா சேவையகத்துடன் இணைக்கிறது...',
    gpsLabel: 'GPS',
    gpsBrowser: 'நேரலை சாதன GPS',
    gpsFallback: 'கார்வார் கடற்கரை',
    loginBtn: 'WhatsApp உள்நுழைவு',
    logoutBtn: 'வெளியேறு',
    loggedInBadge: 'சரிபார்க்கப்பட்ட மீனவர்',

    heroTitle: 'மத்ஸ்யா கடல் பாதுகாப்பு',
    heroSub: 'பெரிய கார்டை தட்டவும் அல்லது குரல் உதவியாளரிடம் பேசவும்.',
    vesselStatusLabel: 'படகு நிலை',
    vesselName: 'படகு KA-04-MF-218 · பாதுகாப்பான பகுதி',
    vesselBadge: 'GPS நேரலை',
    vesselCoords: '14.8124° N, 74.1290° E · கார்வார் கடற்கரை',
    cardLiveTitle: 'நேரலை வரைபடம் & எல்லை',
    cardLiveDesc: 'படகு இருப்பிடம் & எல்லை கோட்டைப் பார்க்கவும்',
    cardLiveBadge: '14.2 கி.மீ பாதுகாப்பானது',
    cardWeatherTitle: 'கடல் வானிலை எச்சரிக்கை',
    cardWeatherDesc: 'அலைகள், காற்று வேகம் & புயல் தகவல்',
    cardWeatherBadge: '1.8மீ அலை',
    cardRouteTitle: 'பாதுகாப்பான துறைமுக வழி',
    cardRouteDesc: 'அருகிலுள்ள பாதுகாப்பான துறைமுகத்திற்கு வழி',
    cardRouteBadge: 'கார்வார் 22 கி.மீ',
    cardVoiceTitle: 'குரல் வழிகாட்டி',
    cardVoiceDesc: 'உங்கள் மொழியில் கடல் தகவலை கேளுங்கள்',
    cardVoiceBadge: 'எப்போதும் தயார்',
    cardSosTitle: 'அவசர SOS',
    cardSosDesc: 'உடனடி உதவி & GPS இருப்பிடம் அனுப்பவும்',
    cardSosBadge: 'ஒற்றை தட்டு உதவி',
    cardShoreTitle: 'கரை கட்டுப்பாட்டு அறை',
    cardShoreDesc: 'படகுகள் & SOS எச்சரிக்கைகளை கண்காணிக்கவும்',
    cardShoreBadge: '14 படகுகள்',
    cardLiveSub: 'Live Map & Border',
    cardWeatherSub: 'Sea Weather Alerts',
    cardRouteSub: 'Safe Harbour Route',
    cardVoiceSub: 'Voice Guide',
    cardSosSub: 'Emergency SOS',
    cardShoreSub: 'Shore Command',

    livePageTitle: 'நேரலை கண்காணிப்பு',
    simLabel: 'மண்டல சோதனை:',
    simSafe: 'பாதுகாப்பான பகுதி',
    simBuffer: 'பஃபர் (1.8 கி.மீ)',
    simRestricted: 'தடை செய்யப்பட்ட எல்லை',
    safeBadge: 'பாதுகாப்பான பகுதி',
    safeHeadline: 'எல்லையிலிருந்து 14.2 கி.மீ தொலைவில்',
    bufferBadge: 'பஃபர் எச்சரிக்கை',
    bufferHeadline: 'எல்லையிலிருந்து 1.8 கி.மீ — கிழக்கே திரும்பவும்',
    dangerBadge: 'தடை செய்யப்பட்ட எல்லை',
    dangerHeadline: 'எல்லைக்குள் 0.3 கி.மீ — உடனே திரும்பவும்',
    speakSafe: 'பாதுகாப்பான பகுதி. கடல் எல்லையிலிருந்து 14.2 கிலோமீட்டர் தொலைவில் உள்ளீர்கள்.',
    speakBuffer: 'எச்சரிக்கை. எல்லையை நெருங்குகிறீர்கள். கிழக்கு நோக்கித் திரும்பவும்.',
    speakDanger: 'ஆபத்து. தடை செய்யப்பட்ட எல்லைக்குள் நுழைந்துவிட்டீர்கள். உடனே திரும்பவும்.',
    readBtn: 'நிலையை கேளுங்கள்',
    legendSafe: 'பாதுகாப்பான பகுதி',
    legendBuffer: 'எச்சரிக்கை பகுதி (2 கி.மீ)',
    legendDanger: 'தடை செய்யப்பட்ட எல்லை',
    harbourLabel: 'கார்வார் துறைமுகம்',
    boatHeadingLabel: '042° NE · 8.4 kt',
    geofenceBannerLabel: 'PostGIS எல்லை சோதனை',

    weatherTitle: 'கடல் வானிலை & எச்சரிக்கை',
    weatherUpdated: '10 நிமிடம் முன் · கார்வார் கடற்கரை',
    weatherAlertBadge: 'மிதமான காற்று எச்சரிக்கை',
    weatherAlertText: 'மாலை 4 மணிக்கு மேல் காற்று 18 நாட் ஆகும். விரைவில் திரும்பவும்.',
    weatherSpeak: 'மிதமான காற்று எச்சரிக்கை. அலை 1.8 மீட்டர். மாலை 4 மணிக்கு காற்று 18 நாட்.',
    weatherReadBtn: 'வானிலை கேளுங்கள்',
    m1Label: 'அலை உயரம்',
    m2Label: 'காற்று வேகம்',
    m3Label: 'பார்வைத்திறன்',
    m4Label: 'அடுத்த உயர் அலை',
    forecastHeading: 'அடுத்த 6 மணி நேர வானிலை',
    t1Time: '12:00 – 15:00',
    t1Cond: '1.8 மீ அலை · 14 kt NE',
    t2Time: '15:00 – 18:00',
    t2Cond: '2.2 மீ அலை · 18 kt NE',
    t3Time: '18:00 – 21:00',
    t3Cond: '2.4 மீ அலை · பலத்த காற்று',

    routeTitle: 'பாதுகாப்பான துறைமுக வழி',
    routeBadge: 'பாதுகாப்பான வழி தயார்',
    routeBannerTitle: 'கார்வார் துறைமுகம் · 22.4 கி.மீ (1ம 35நி)',
    routeSpeak: 'கார்வார் துறைமுகத்திற்கான பாதுகாப்பான வழி 22.4 கிலோமீட்டர். வடகிழக்கு திசையில் செல்லவும்.',
    routeStartBtn: 'குரல் வழிகாட்டியை தொடங்கு',
    routeStopBtn: 'குரல் வழிகாட்டியை நிறுத்து',
    routeActiveBtn: 'குரல் வழிகாட்டி இயங்குகிறது',
    harboursHeading: 'அருகிலுள்ள பாதுகாப்பான துறைமுகங்கள்',
    h1Name: 'கார்வார் துறைமுகம்',
    h1Sub: '22.4 கி.மீ · அமைதியான நுழைவு · திறந்துள்ளது',
    h2Name: 'பெலேகேரி ஜெட்டி',
    h2Sub: '28.1 கி.மீ · மிதமான அலை · திறந்துள்ளது',
    h3Name: 'தத்ரி துறைமுகம்',
    h3Sub: '41.6 கி.மீ · பாதுகாப்பான இடம் · திறந்துள்ளது',
    recomputeRouteBtn: 'பாதுகாப்பான வழியைக் கணக்கிடு',
    selectedHarbourLabel: 'தேர்ந்தெடுக்கப்பட்ட துறைமுகம்',

    voiceHeroTitle: 'தட்டி உங்கள் கேள்வியை கேளுங்கள்',
    voiceHeroSub: 'தமிழ், English, हिन्दी, ಕನ್ನಡ, മലയാളം ஆதரவு',
    micIdle: 'பேச மைக்கை தட்டவும்',
    micRecording: 'கேட்கிறது... நிறுத்த மீண்டும் தட்டவும்',
    micProcessing: 'ஒலி & கடல் தரவு சரிபார்க்கப்படுகிறது...',
    promptLabel: 'குரல் பதில்',
    promptPlaceholder: 'கேளுங்கள்: "எல்லை எவ்வளவு தூரத்தில் உள்ளது?" அல்லது தட்டச்சு செய்யவும்.',
    sendTextBtn: 'கேள்',
    quickHeading: 'விரைவு குரல் கட்டளைகள்',
    q1: 'எல்லை எங்கே?',
    q2: 'வானிலை சரிபார்',
    q3: 'துறைமுகம் வழி காட்டு',
    q4: 'SOS உதவி அனுப்பு',
    playAudioBtn: 'குரல் பதிலை கேளுங்கள்',
    citationsLabel: 'அதிகாரப்பூர்வ ஆதாரங்கள்',

    sosTitle: 'அவசர SOS எச்சரிக்கை',
    sosSubtitle: 'ஒப்புதல் அளித்த அவசர தொடர்புகளுக்கு எச்சரிக்கை அனுப்பும். கடலோர காவல்படைக்குச் செல்லாது: 1554-ஐ அழைக்கவும்.',
    gpsLabelSos: 'GPS: 14.8124° N, 74.1290° E',
    sosSendBtn: 'இப்போது SOS அனுப்பவும்',
    sosSendingBtn: 'SOS அனுப்பப்படுகிறது...',
    sosCancelBtn: 'SOS ரத்து செய்',
    sosSentOk: 'SOS எச்சரிக்கை உங்கள் அவசர தொடர்புகளுக்கு அனுப்பப்பட்டது. சென்றடைந்தது உறுதியாகவில்லை: 1554-ஐயும் அழைக்கவும்.',
    sosCoastGuard: 'கடலோர காவல்படை: 1554 · நேரடியாக அழைக்கவும்',
    sosNoneReached: 'SOS பதிவானது, ஆனால் எந்தத் தொடர்புக்கும் எச்சரிக்கை செல்லவில்லை. உடனே 1554 அல்லது 112-ஐ அழைக்கவும்.',
    sosFailed: 'SOS அனுப்பப்படவில்லை. உடனே 1554 அல்லது 112-ஐ அழைக்கவும்.',
    sosNoLocation: 'இடம் கிடைக்கவில்லை',
    sosNoLocationSent: 'உங்கள் இடம் அனுப்பப்படவில்லை. நீங்கள் எங்கே உள்ளீர்கள் என்று தொடர்புகளிடம் சொல்லுங்கள்.',
    sosCancelNotifyFailed: 'சில தொடர்புகளுக்கு ரத்து தகவல் செல்லவில்லை. அவர்களை அழைக்கவும்.',
    templatesHeading: 'ஒற்றை தட்டு அவசர செய்தி',
    tplEngineTitle: 'இயந்திரக் கோளாறு',
    tplEngineSub: 'படகு இழுத்துச் செல்ல உதவி தேவை',
    tplMedicalTitle: 'மருத்துவ அவசரம்',
    tplMedicalSub: 'காயமடைந்த மீனவருக்கு உடனடி உதவி தேவை',
    tplFloodTitle: 'படகில் நீர் புகுந்துள்ளது',
    tplFloodSub: 'உடனடி மீட்பு மற்றும் பம்ப் தேவை',
    tplStormTitle: 'பனிமூட்டம் / புயலில் சிக்கியது',
    tplStormSub: 'திசை வழிகாட்டுதல் தேவை',
    sosNotePlaceholder: 'கூடுதல் விவரங்கள் (மீனவர் எண்ணிக்கை, பிரச்சனை)...',
    helplinesHeading: 'அதிகாரப்பூர்வ அவசர எண்கள்',

    shoreTitle: 'கரை கட்டுப்பாட்டு கண்காணிப்பு',
    shoreSub: 'படகுகளின் நேரலை பாதுகாப்பு நிலை · கார்வார்',
    kpiActiveLabel: 'செயலில் படகுகள்',
    kpiSafeLabel: 'பாதுகாப்பானவை',
    kpiCautionLabel: 'பஃபர் எச்சரிக்கை',
    kpiSosLabel: 'SOS எச்சரிக்கைகள்',
    boatsHeading: 'கண்காணிக்கப்படும் படகுகள்',
    vessel1Meta: '14.920° N, 73.980° E · எல்லை 0.3 கி.மீ · இயந்திரக் கோளாறு',
    vessel1Btn: 'SOS பதிலளி',
    vessel2Meta: '14.865° N, 74.012° E · எல்லை 1.8 கி.மீ · 9.1 kt',
    vessel2Btn: 'படகில் பேசவும்',
    vessel3Meta: '14.812° N, 74.129° E · 14.2 கி.மீ பாதுகாப்பானது · 8.4 kt',
    vessel3Btn: 'இருப்பிடம் பார்',
    shoreAlertBtn: 'கடற்கரை குரல் எச்சரிக்கை அனுப்பவும்',
    shoreToastSent: 'செயலில் உள்ள படகுகளுக்கு எச்சரிக்கை அனுப்பப்பட்டது.',
    shoreMapHeading: 'படகுகள் ரேடார் வரைபடம்',
    shoreRefreshBtn: 'புதுப்பிக்கவும்',
    cardFishTitle: 'மீன் செறிவு மண்டலங்கள்',
    cardFishDesc: 'PFZ வெப்ப முனைகள், FAD மிதவைகள் மற்றும் பாதுகாப்பான இடங்கள்',
    cardFishBadge: 'செயலில் PFZ',
    cardFishSub: 'Fish Aggregation Zones (PFZ)',
    fishPageTitle: 'மீன் செறிவு & PFZ வரைபடம்',
    fishPageSub: 'பாதுகாப்பு சோதனையுடன் அருகிலுள்ள PFZ மற்றும் FAD பகுதிகள்.',
    fishFilterAll: 'அனைத்து மண்டலங்களும்',
    fishNavigateBtn: 'மண்டலத்திற்கு வழி காட்டு',
    fishNavigatingBanner: 'செயலில் உள்ள வழித்தடம்',
    fishSafeBadge: 'மீன்பிடிக்க பாதுகாப்பானது (GO)',
    fishCautionBadge: 'எச்சரிக்கை தேவை',
    fishHoldBadge: 'வானிலை / எல்லை தடை (NO-GO)',
    fishWeatherHoldWarn: 'மோசமான வானிலை அல்லது தடை செய்யப்பட்ட எல்லை காரணமாக இங்கு செல்ல வேண்டாம்.',
    fishSstLabel: 'கடல் வெப்பம் (SST)',
    fishChlLabel: 'குளோரோபில்-a',
    fishDepthLabel: 'ஆழம்',
    fishConfidenceLabel: 'நம்பகத்தன்மை',
    fishSpeciesLabel: 'முக்கிய மீன் வகைகள்',
    fishOverlayToggle: 'மீன் மண்டலங்கள் (PFZ)',
    fishEtaLabel: 'நேரம் (8 நாட்)',
    fishHintDisclaimer: 'செயற்கைக்கோள் தகவல் மட்டுமே — INCOIS / கடலோர காவல்படை (1554) எச்சரிக்கையைப் பின்பற்றவும்.',
  },
};
