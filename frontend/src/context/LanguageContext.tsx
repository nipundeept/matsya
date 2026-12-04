import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  type AppLanguage,
  type BackendStrictLanguage,
  SUPPORTED_LANGUAGES,
  type TranslationBundle,
  TRANSLATIONS,
} from './translations';

interface LanguageContextValue {
  lang: AppLanguage;
  setLang: (next: AppLanguage) => void;
  bilingual: boolean;
  setBilingual: (next: boolean) => void;
  toggleBilingual: () => void;
  t: TranslationBundle;
  speechTag: string;
  backendLang: BackendStrictLanguage;
  speakText: (text: string) => void;
  stopSpeech: () => void;
}

const LanguageContext = createContext<LanguageContextValue | undefined>(undefined);

const STORAGE_LANG_KEY = 'matsya_lang';
const STORAGE_BILINGUAL_KEY = 'matsya_bilingual';

function readInitialLang(): AppLanguage {
  const saved = typeof window !== 'undefined' ? window.localStorage.getItem(STORAGE_LANG_KEY) : null;
  if (saved && SUPPORTED_LANGUAGES.some((item) => item.code === saved)) {
    return saved as AppLanguage;
  }
  return 'en';
}

function readInitialBilingual(): boolean {
  const saved =
    typeof window !== 'undefined' ? window.localStorage.getItem(STORAGE_BILINGUAL_KEY) : null;
  return saved === 'true';
}

export const LanguageProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [lang, setLangState] = useState<AppLanguage>(readInitialLang);
  const [bilingual, setBilingualState] = useState<boolean>(readInitialBilingual);

  useEffect(() => {
    document.documentElement.lang = lang;
    try {
      window.localStorage.setItem(STORAGE_LANG_KEY, lang);
    } catch {
      // Ignore private browsing storage errors
    }
  }, [lang]);

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_BILINGUAL_KEY, String(bilingual));
    } catch {
      // Ignore private browsing storage errors
    }
  }, [bilingual]);

  const setLang = useCallback((next: AppLanguage) => {
    setLangState(next);
  }, []);

  const setBilingual = useCallback((next: boolean) => {
    setBilingualState(next);
  }, []);

  const toggleBilingual = useCallback(() => {
    setBilingualState((prev) => !prev);
  }, []);

  const meta = useMemo(
    () => SUPPORTED_LANGUAGES.find((item) => item.code === lang) ?? SUPPORTED_LANGUAGES[0],
    [lang],
  );

  const speakText = useCallback(
    (text: string) => {
      if (typeof window === 'undefined' || !('speechSynthesis' in window) || !text.trim()) {
        return;
      }
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = meta.speechTag;
      utterance.rate = 0.92;
      window.speechSynthesis.speak(utterance);
    },
    [meta.speechTag],
  );

  const stopSpeech = useCallback(() => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
  }, []);

  const value = useMemo<LanguageContextValue>(
    () => ({
      lang,
      setLang,
      bilingual,
      setBilingual,
      toggleBilingual,
      t: TRANSLATIONS[lang] ?? TRANSLATIONS.en,
      speechTag: meta.speechTag,
      backendLang: meta.backendLang,
      speakText,
      stopSpeech,
    }),
    [lang, setLang, bilingual, setBilingual, toggleBilingual, meta, speakText, stopSpeech],
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
};

export function useLanguage(): LanguageContextValue {
  const ctx = useContext(LanguageContext);
  if (!ctx) {
    throw new Error('useLanguage must be used within a LanguageProvider');
  }
  return ctx;
}
