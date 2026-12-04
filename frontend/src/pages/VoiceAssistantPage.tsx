import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Anchor,
  BookOpen,
  CloudLightning,
  CloudSun,
  Compass,
  MapPin,
  Mic,
  Send,
  ShieldAlert,
  Square,
  Volume2,
  Waves,
} from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { VOICE_GUIDE_COPY } from '../context/voicePrompts';
import {
  askAssistantText,
  askAssistantVoice,
  extractApiError,
  fetchLandingSites,
  getBrowserPosition,
  resolveBackendAudioUrl,
  synthesizeAssistantSpeech,
  type ChatAnswerOut,
  type GeoPositionState,
  type LandingSiteOut,
} from '../services/api';

interface ChatTurn {
  id: string;
  userText: string;
  response: ChatAnswerOut;
}

function pickSupportedRecorderOptions(): { mimeType: string; extension: string } {
  if (typeof MediaRecorder === 'undefined') {
    return { mimeType: 'audio/webm', extension: 'webm' };
  }
  const candidates = [
    { mimeType: 'audio/webm;codecs=opus', extension: 'webm' },
    { mimeType: 'audio/webm', extension: 'webm' },
    { mimeType: 'audio/ogg;codecs=opus', extension: 'ogg' },
    { mimeType: 'audio/mp4', extension: 'm4a' },
  ];
  for (const item of candidates) {
    if (MediaRecorder.isTypeSupported(item.mimeType)) {
      return item;
    }
  }
  return { mimeType: '', extension: 'webm' };
}

export const VoiceAssistantPage: React.FC = () => {
  const { lang, t, speakText, stopSpeech } = useLanguage();
  const voiceUi = VOICE_GUIDE_COPY[lang] ?? VOICE_GUIDE_COPY.en;

  const [recording, setRecording] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [coords, setCoords] = useState<GeoPositionState | null>(null);
  const [activeSite, setActiveSite] = useState<LandingSiteOut | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [textInput, setTextInput] = useState('');
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [playingTurnId, setPlayingTurnId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lastFailedQuery, setLastFailedQuery] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const recordStartedAtRef = useRef<number>(0);
  const activeAudioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    getBrowserPosition()
      .then(async (pos) => {
        if (cancelled) return;
        setCoords(pos);
        const sites = await fetchLandingSites({ lat: pos.lat, lon: pos.lon });
        if (!cancelled && sites.length > 0) {
          setActiveSite(sites[0]);
        }
      })
      .catch(() => {
        // Optional context; assistant handles missing location cleanly
      });

    return () => {
      cancelled = true;
      stopSpeech();
      if (activeAudioRef.current) {
        activeAudioRef.current.pause();
        activeAudioRef.current = null;
      }
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((tr) => tr.stop());
        mediaStreamRef.current = null;
      }
    };
  }, [stopSpeech]);

  const stopAnyAudio = () => {
    stopSpeech();
    if (activeAudioRef.current) {
      activeAudioRef.current.pause();
      activeAudioRef.current.currentTime = 0;
      activeAudioRef.current = null;
    }
    setPlayingTurnId(null);
  };

  const playTurnAudio = async (turnId: string, replyText: string, backendAudioUrl?: string | null) => {
    if (playingTurnId === turnId) {
      stopAnyAudio();
      return;
    }
    stopAnyAudio();
    setPlayingTurnId(turnId);

    const resolvedUrl = resolveBackendAudioUrl(backendAudioUrl);
    if (resolvedUrl) {
      try {
        const audio = new Audio(resolvedUrl);
        activeAudioRef.current = audio;
        audio.onended = () => setPlayingTurnId((curr) => (curr === turnId ? null : curr));
        audio.onerror = () => {
          setPlayingTurnId((curr) => (curr === turnId ? null : curr));
          speakText(replyText);
        };
        await audio.play();
        return;
      } catch {
        // Fall through to backend TTS or browser synthesis
      }
    }

    try {
      const tts = await synthesizeAssistantSpeech(replyText, lang);
      const url = resolveBackendAudioUrl(tts.audio_url);
      if (url) {
        const audio = new Audio(url);
        activeAudioRef.current = audio;
        audio.onended = () => setPlayingTurnId((curr) => (curr === turnId ? null : curr));
        await audio.play();
        return;
      }
    } catch {
      // Fall back to browser SpeechSynthesis
    }
    speakText(replyText);
    setPlayingTurnId(null);
  };

  const getFreshLocation = async (): Promise<{ lat?: number; lon?: number }> => {
    if (coords) {
      return { lat: coords.lat, lon: coords.lon };
    }
    try {
      const pos = await getBrowserPosition();
      setCoords(pos);
      return { lat: pos.lat, lon: pos.lon };
    } catch {
      return {};
    }
  };

  const submitTextQuery = async (queryText: string) => {
    const trimmed = queryText.trim();
    if (!trimmed) return;
    setProcessing(true);
    setErrorMsg(null);
    setLastFailedQuery(null);
    stopAnyAudio();

    try {
      const loc = await getFreshLocation();
      const answer = await askAssistantText({
        query: trimmed,
        language: lang,
        site_id: activeSite?.id ?? null,
        session_id: sessionId,
        lat: loc.lat ?? null,
        lon: loc.lon ?? null,
      });
      const turnId = `turn-${Date.now()}`;
      setSessionId(answer.session_id);
      setTurns((prev) => [{ id: turnId, userText: trimmed, response: answer }, ...prev]);
      setProcessing(false);
      void playTurnAudio(turnId, answer.answer, answer.audio_url);
    } catch (err) {
      setErrorMsg(extractApiError(err));
      setLastFailedQuery(trimmed);
      setProcessing(false);
    }
  };

  const handleToggleMic = async () => {
    if (recording && mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
      setRecording(false);
      return;
    }

    setErrorMsg(null);
    stopAnyAudio();
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      setErrorMsg('Microphone recording unavailable in this browser. Type or tap a quick question below.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      const { mimeType, extension } = pickSupportedRecorderOptions();
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);

      audioChunksRef.current = [];
      recordStartedAtRef.current = Date.now();

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) {
          audioChunksRef.current.push(ev.data);
        }
      };

      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        mediaStreamRef.current = null;
        const elapsedMs = Date.now() - recordStartedAtRef.current;
        const blob = new Blob(audioChunksRef.current, {
          type: mimeType || recorder.mimeType || 'audio/webm',
        });

        if (elapsedMs < 600 || blob.size < 1000) {
          setErrorMsg(voiceUi.micTooShort);
          return;
        }

        setProcessing(true);
        try {
          const loc = await getFreshLocation();
          const answer = await askAssistantVoice({
            audioBlob: blob,
            filename: `voice-query.${extension}`,
            langHint: lang,
            siteId: activeSite?.id ?? null,
            sessionId,
            lat: loc.lat ?? null,
            lon: loc.lon ?? null,
            wantTtsReply: true,
          });
          const turnId = `voice-${Date.now()}`;
          const spokenPrompt = answer.transcript?.trim() || '[Voice Query]';
          setSessionId(answer.session_id);
          setTurns((prev) => [{ id: turnId, userText: spokenPrompt, response: answer }, ...prev]);
          await playTurnAudio(turnId, answer.answer, answer.audio_url);
        } catch (err) {
          setErrorMsg(extractApiError(err));
        } finally {
          setProcessing(false);
        }
      };

      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      setErrorMsg('Microphone permission denied or unavailable. Use quick prompts or type below.');
    }
  };

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = textInput;
    setTextInput('');
    submitTextQuery(q);
  };

  const promptIcons = {
    safeGo: Waves,
    waveWind: CloudSun,
    cyclone: CloudLightning,
    harbour: Compass,
    emergency: ShieldAlert,
  } as const;

  return (
    <div className="max-w-4xl mx-auto px-gutter-md pt-gutter-lg space-y-gutter-lg">
      {/* Tap-to-Speak Microphone Hero */}
      <div className="bg-surface-container-lowest border-2 border-outline-variant rounded-xl p-6 sm:p-8 text-center shadow-sm flex flex-col items-center">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-secondary-container text-on-secondary-container text-label-sm font-bold mb-3">
          <MapPin className="w-3.5 h-3.5" aria-hidden="true" />
          <span>
            {voiceUi.activeSitePrefix}: {activeSite ? `${activeSite.name} (${activeSite.district})` : 'Karwar Sector'}
          </span>
        </div>

        <h1 className="font-display text-headline-lg font-extrabold text-primary">
          {t.voiceHeroTitle}
        </h1>
        <p className="text-body-md text-on-surface-variant font-medium mt-1">{t.voiceHeroSub}</p>

        <button
          type="button"
          onClick={handleToggleMic}
          disabled={processing}
          aria-pressed={recording}
          aria-label={recording ? t.micRecording : t.micIdle}
          className={`mt-6 w-28 h-28 rounded-full shadow-xl flex items-center justify-center border-4 border-primary-container transition active:scale-95 ${
            recording
              ? 'bg-crimson-danger text-on-error animate-pulse'
              : processing
                ? 'bg-secondary text-on-secondary'
                : 'bg-primary text-on-primary hover:bg-slate-800'
          }`}
        >
          {recording ? (
            <Square className="w-10 h-10" aria-hidden="true" />
          ) : (
            <Mic className="w-12 h-12" aria-hidden="true" />
          )}
        </button>

        <p className="text-title-md font-bold text-primary mt-4">
          {recording ? t.micRecording : processing ? t.micProcessing : t.micIdle}
        </p>

        <form onSubmit={handleFormSubmit} className="w-full max-w-xl mt-6 flex gap-2">
          <input
            type="text"
            value={textInput}
            onChange={(e) => setTextInput(e.target.value)}
            placeholder={t.promptPlaceholder}
            className="flex-1 min-h-[48px] px-4 py-2 rounded-lg border-2 border-outline-variant bg-background text-body-md font-medium focus:outline-none focus:border-primary"
          />
          <button
            type="submit"
            disabled={processing || !textInput.trim()}
            className="min-h-[48px] px-5 py-2 rounded-lg bg-primary text-on-primary font-label font-bold flex items-center gap-2 hover:bg-slate-800 disabled:opacity-50"
          >
            <Send className="w-4 h-4" aria-hidden="true" />
            <span>{t.sendTextBtn}</span>
          </button>
        </form>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="p-3.5 rounded-lg bg-caution-container text-on-caution-container border border-amber-caution text-body-md font-semibold flex flex-wrap items-center justify-between gap-3"
        >
          <span>{errorMsg}</span>
          {lastFailedQuery && (
            <button
              type="button"
              onClick={() => submitTextQuery(lastFailedQuery)}
              className="min-h-[40px] px-4 py-1.5 rounded-md bg-primary text-on-primary text-label-md font-bold hover:bg-slate-800"
            >
              {t.retryLabel}
            </button>
          )}
        </div>
      )}

      {/* Voice & Chat Thread */}
      {turns.length > 0 ? (
        <div className="space-y-4">
          {turns.map((turn) => {
            const isPlaying = playingTurnId === turn.id;
            return (
              <div
                key={turn.id}
                className="bg-secondary-container border border-outline-variant rounded-xl p-5 space-y-3 shadow-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-label-sm uppercase font-bold text-secondary">
                    {voiceUi.youAskedLabel}: &ldquo;{turn.userText}&rdquo;
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      playTurnAudio(turn.id, turn.response.answer, turn.response.audio_url)
                    }
                    className={`inline-flex items-center gap-1.5 min-h-[40px] px-3.5 py-1.5 rounded-md text-label-md font-bold transition ${
                      isPlaying
                        ? 'bg-crimson-danger text-on-error'
                        : 'bg-primary text-on-primary hover:bg-slate-800'
                    }`}
                  >
                    <Volume2 className="w-4 h-4" aria-hidden="true" />
                    <span>{isPlaying ? voiceUi.stopBtn : voiceUi.listenBtn}</span>
                  </button>
                </div>

                <p className="text-title-lg font-bold text-on-secondary-container leading-relaxed whitespace-pre-line">
                  {turn.response.answer}
                </p>

                {turn.response.citations.length > 0 && (
                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-outline-variant/60">
                    <span className="text-label-sm font-bold text-secondary flex items-center gap-1">
                      <BookOpen className="w-3.5 h-3.5" aria-hidden="true" />
                      {t.citationsLabel}:
                    </span>
                    {turn.response.citations.map((cit, idx) => (
                      <span
                        key={`${cit.document_id}-${idx}`}
                        className="px-2.5 py-1 rounded-full bg-white/85 border border-outline-variant text-label-sm font-semibold text-primary"
                      >
                        {cit.title} · {cit.source_org}
                      </span>
                    ))}
                  </div>
                )}

                {turn.response.disclaimer && (
                  <p className="text-label-sm text-secondary font-medium">
                    {turn.response.disclaimer}
                  </p>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="bg-secondary-container border border-outline-variant rounded-xl p-5 text-on-secondary-container font-medium">
          {t.promptPlaceholder}
        </div>
      )}

      {/* 5 Localized Fisherman Quick-Ask Cards */}
      <div>
        <h2 className="font-headline text-title-lg font-bold text-primary mb-3">
          {t.quickHeading}
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-md">
          {voiceUi.prompts.map((item) => {
            const IconComponent = promptIcons[item.id] ?? Anchor;
            const isEmergency = item.id === 'emergency';
            return (
              <button
                key={item.id}
                type="button"
                disabled={processing}
                onClick={() => submitTextQuery(item.query)}
                className={`border-2 rounded-xl p-5 flex items-center gap-3 text-left transition min-h-[76px] disabled:opacity-60 ${
                  isEmergency
                    ? 'bg-error-container border-error hover:bg-red-100 text-on-error-container'
                    : 'bg-surface-container-lowest border-outline-variant hover:border-primary text-primary'
                }`}
              >
                <IconComponent className="w-7 h-7 shrink-0" aria-hidden="true" />
                <span className="text-title-md font-bold">{item.label}</span>
              </button>
            );
          })}

          <Link
            to="/emergency-sos"
            className="bg-primary text-on-primary hover:bg-slate-800 rounded-xl p-5 flex items-center gap-3 text-left transition min-h-[76px]"
          >
            <ShieldAlert className="w-7 h-7 text-error-container shrink-0" aria-hidden="true" />
            <span className="text-title-md font-bold">{voiceUi.sosLinkLabel}</span>
          </Link>
        </div>
      </div>
    </div>
  );
};
