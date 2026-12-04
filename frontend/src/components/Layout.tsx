import React, { useEffect, useState } from 'react';
import { NavLink, Link, useLocation } from 'react-router-dom';
import {
  Anchor,
  Compass,
  CloudSun,
  Fish,
  Home,
  Map as MapIcon,
  Menu,
  Mic,
  Radio,
  ShieldAlert,
  X,
  Wifi,
  WifiOff,
  LogIn,
  LogOut,
} from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { SUPPORTED_LANGUAGES, type AppLanguage } from '../context/translations';
import {
  clearAuthTokens,
  devVerifyWhatsappLogin,
  extractApiError,
  fetchHealth,
  getAuthToken,
  pollWhatsappLogin,
  saveAuthTokens,
  startWhatsappLogin,
  type WebLoginStartOut,
} from '../services/api';

interface LayoutProps {
  children: React.ReactNode;
}

export const Layout: React.FC<LayoutProps> = ({ children }) => {
  const { lang, setLang, t } = useLanguage();
  const location = useLocation();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [backendHealthy, setBackendHealthy] = useState<boolean | null>(null);
  const [isLoggedIn, setIsLoggedIn] = useState<boolean>(() => Boolean(getAuthToken()));
  const [loginModalOpen, setLoginModalOpen] = useState(false);
  const [loginSession, setLoginSession] = useState<WebLoginStartOut | null>(null);
  const [loginStatusMsg, setLoginStatusMsg] = useState<string | null>(null);
  const [loginError, setLoginError] = useState<string | null>(null);
  const [waPhone, setWaPhone] = useState('+918867767385');
  const [sendingCode, setSendingCode] = useState(false);
  const [devPhone, setDevPhone] = useState('+918867767385');
  const [devVerifying, setDevVerifying] = useState(false);

  useEffect(() => {
    setDrawerOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    let cancelled = false;
    fetchHealth()
      .then((res) => {
        if (!cancelled) setBackendHealthy(res.status === 'ok' || res.database);
      })
      .catch(() => {
        if (!cancelled) setBackendHealthy(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!loginModalOpen || !loginSession) return;
    let active = true;
    const timer = window.setInterval(async () => {
      try {
        const res = await pollWhatsappLogin(loginSession.login_id);
        if (!active) return;
        if (res.status === 'VERIFIED' && res.access_token) {
          saveAuthTokens(res.access_token, res.refresh_token);
          setIsLoggedIn(true);
          setLoginModalOpen(false);
          setLoginSession(null);
          setLoginStatusMsg(null);
        } else if (res.status === 'EXPIRED') {
          setLoginStatusMsg('Login code expired. Request a new code.');
          window.clearInterval(timer);
        }
      } catch {
        // Keep polling gracefully on transient hiccups
      }
    }, 3000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [loginModalOpen, loginSession]);

  const handleOpenLogin = async () => {
    setLoginModalOpen(true);
    setLoginError(null);
    setLoginStatusMsg('Starting WhatsApp sign-in...');
    try {
      const data = await startWhatsappLogin();
      setLoginSession(data);
      setLoginStatusMsg('Send the code to your WhatsApp or tap Open WhatsApp below.');
    } catch (err) {
      setLoginError(extractApiError(err));
      setLoginStatusMsg(null);
    }
  };

  const handleSendWhatsAppCode = async () => {
    setSendingCode(true);
    setLoginError(null);
    try {
      const data = await startWhatsappLogin(waPhone.trim());
      setLoginSession(data);
      setLoginStatusMsg(
        data.otp_sent
          ? `Verification code sent to ${waPhone}. Reply LOGIN ${data.code} on WhatsApp.`
          : `Code ready! Tap Open WhatsApp below to send LOGIN ${data.code}.`,
      );
    } catch (err) {
      setLoginError(extractApiError(err));
    } finally {
      setSendingCode(false);
    }
  };

  const handleSignOut = () => {
    clearAuthTokens();
    setIsLoggedIn(false);
  };

  const navItems = [
    { to: '/', label: t.navHome, icon: Home, end: true },
    { to: '/live-tracking', label: t.navLive, icon: MapIcon },
    { to: '/fishing-zones', label: t.navFishingZones, icon: Fish },
    { to: '/sea-weather', label: t.navWeather, icon: CloudSun },
    { to: '/safe-route', label: t.navRoute, icon: Compass },
    { to: '/voice-guide', label: t.navVoice, icon: Mic },
    { to: '/emergency-sos', label: t.navSos, icon: ShieldAlert, danger: true },
    { to: '/shore-monitor', label: t.navShore, icon: Radio },
  ];

  const isShorePage = location.pathname.startsWith('/shore-monitor');

  return (
    <div className="min-h-screen flex flex-col bg-background text-on-background">
      {/* Shared Top Bar */}
      <header className="sticky top-0 z-40 bg-primary text-on-primary shadow-md px-gutter-md py-3">
        <div className="max-w-5xl mx-auto flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open menu"
              aria-expanded={drawerOpen}
              className="flex items-center justify-center w-12 h-12 rounded-md hover:bg-white/10 active:bg-white/20 focus:outline-none focus:ring-2 focus:ring-white shrink-0"
            >
              <Menu className="w-7 h-7" aria-hidden="true" />
            </button>
            <Link to="/" className="flex items-center gap-2 min-w-0">
              <Anchor className="w-7 h-7 text-primary-container shrink-0" aria-hidden="true" />
              <div className="min-w-0">
                <span className="font-display text-lg font-bold tracking-tight block leading-none truncate">
                  {t.brandTitle}
                </span>
                <span className="text-[11px] font-medium text-primary-container block leading-tight mt-0.5 truncate">
                  {t.brandSubtitle}
                </span>
              </div>
            </Link>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {/* API connectivity pill */}
            <span
              title={backendHealthy ? 'API Connected' : 'API Connecting / Offline'}
              className={`hidden sm:inline-flex items-center gap-1 text-xs font-bold px-2.5 py-1.5 rounded-full ${
                backendHealthy
                  ? 'bg-safe-container text-on-safe-container'
                  : 'bg-caution-container text-on-caution-container'
              }`}
            >
              {backendHealthy ? (
                <Wifi className="w-3.5 h-3.5" aria-hidden="true" />
              ) : (
                <WifiOff className="w-3.5 h-3.5" aria-hidden="true" />
              )}
              <span>{backendHealthy ? 'API Live' : 'Offline'}</span>
            </span>

            {/* Auth pill */}
            {isLoggedIn ? (
              <button
                type="button"
                onClick={handleSignOut}
                title={t.logoutBtn}
                className="hidden sm:inline-flex items-center gap-1 min-h-[44px] px-3 rounded-md bg-white/15 hover:bg-white/25 text-xs font-bold"
              >
                <LogOut className="w-4 h-4" aria-hidden="true" />
                <span>{t.loggedInBadge}</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={handleOpenLogin}
                className="hidden sm:inline-flex items-center gap-1 min-h-[44px] px-3 rounded-md bg-white/15 hover:bg-white/25 text-xs font-bold"
              >
                <LogIn className="w-4 h-4" aria-hidden="true" />
                <span>{t.loginBtn}</span>
              </button>
            )}

            {/* Global Language Switcher */}
            <label htmlFor="matsya-lang-select" className="sr-only">
              Select Language
            </label>
            <select
              id="matsya-lang-select"
              value={lang}
              onChange={(e) => setLang(e.target.value as AppLanguage)}
              className="bg-secondary-container text-on-secondary-container font-label text-sm font-bold px-3 py-2.5 rounded-md border border-outline-variant focus:outline-none focus:ring-2 focus:ring-white min-h-[48px] cursor-pointer"
            >
              {SUPPORTED_LANGUAGES.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.shortLabel}
                </option>
              ))}
            </select>

            {/* Persistent Red SOS Header Button */}
            <Link
              to="/emergency-sos"
              className="flex items-center gap-1.5 bg-crimson-danger text-on-error font-label text-sm font-bold px-3.5 py-2.5 rounded-md shadow hover:bg-red-700 active:scale-95 transition min-h-[48px]"
            >
              <ShieldAlert className="w-5 h-5" aria-hidden="true" />
              <span>{t.sosBtn}</span>
            </Link>
          </div>
        </div>
      </header>

      {/* Desktop Persistent Nav Strip */}
      <nav
        aria-label="Desktop Navigation"
        className="hidden md:flex bg-surface-container-low border-b border-outline-variant px-gutter-md py-2"
      >
        <div className="max-w-5xl mx-auto w-full flex items-center gap-2 overflow-x-auto">
          {navItems.map((item) => {
            const IconComponent = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  [
                    'inline-flex items-center gap-1.5 px-3 py-2 rounded-md text-label-md font-bold transition whitespace-nowrap',
                    item.danger
                      ? isActive
                        ? 'bg-error text-on-error'
                        : 'text-error hover:bg-error-container'
                      : isActive
                        ? 'bg-primary text-on-primary'
                        : 'text-on-surface hover:bg-surface-container',
                  ].join(' ')
                }
              >
                <IconComponent className="w-4 h-4" aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </div>
      </nav>

      {/* Slide-Over Mobile Drawer */}
      {drawerOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={t.navHeading}
          className="fixed inset-0 z-50 bg-slate-900/60 flex"
          onClick={() => setDrawerOpen(false)}
        >
          <aside
            className="w-80 max-w-[85vw] bg-surface-container-lowest h-full shadow-2xl flex flex-col justify-between p-gutter-md overflow-y-auto"
            onClick={(e) => e.stopPropagation()}
          >
            <div>
              <div className="flex items-center justify-between pb-4 border-b border-outline-variant">
                <div className="flex items-center gap-2">
                  <Anchor className="w-6 h-6 text-primary" aria-hidden="true" />
                  <span className="font-headline text-title-lg font-bold text-primary">
                    {t.navHeading}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setDrawerOpen(false)}
                  aria-label="Close menu"
                  className="w-12 h-12 flex items-center justify-center rounded-md hover:bg-surface-container-low"
                >
                  <X className="w-6 h-6" aria-hidden="true" />
                </button>
              </div>

              <div className="mt-4 flex flex-col gap-2">
                {navItems.map((item) => {
                  const IconComponent = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.end}
                      className={({ isActive }) =>
                        [
                          'flex items-center gap-3 px-4 py-3.5 rounded-md font-label text-base min-h-[52px] font-bold transition',
                          item.danger
                            ? isActive
                              ? 'bg-error text-on-error'
                              : 'bg-error-container text-on-error-container'
                            : isActive
                              ? 'bg-primary text-on-primary'
                              : 'hover:bg-surface-container-low text-on-surface',
                        ].join(' ')
                      }
                    >
                      <IconComponent className="w-5 h-5" aria-hidden="true" />
                      <span>{item.label}</span>
                    </NavLink>
                  );
                })}
              </div>

              <div className="mt-4 pt-4 border-t border-outline-variant">
                {isLoggedIn ? (
                  <button
                    type="button"
                    onClick={handleSignOut}
                    className="w-full min-h-[48px] px-4 py-2 rounded-md bg-surface-container-low font-label font-bold text-on-surface flex items-center justify-center gap-2"
                  >
                    <LogOut className="w-5 h-5" aria-hidden="true" />
                    <span>{t.logoutBtn}</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => {
                      setDrawerOpen(false);
                      handleOpenLogin();
                    }}
                    className="w-full min-h-[48px] px-4 py-2 rounded-md bg-safe-container text-on-safe-container font-label font-bold flex items-center justify-center gap-2"
                  >
                    <LogIn className="w-5 h-5" aria-hidden="true" />
                    <span>{t.loginBtn}</span>
                  </button>
                )}
              </div>
            </div>

            <div className="pt-4 border-t border-outline-variant text-body-md text-on-surface-variant font-medium">
              <p>{isShorePage ? t.drawerShoreFooter : t.drawerHomeFooter}</p>
            </div>
          </aside>
        </div>
      )}

      {/* WhatsApp Login Modal */}
      {loginModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={t.loginBtn}
          className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4"
        >
          <div className="bg-surface-container-lowest border border-outline-variant rounded-xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-headline text-headline-md font-bold text-primary">
                {t.loginBtn}
              </h2>
              <button
                type="button"
                onClick={() => setLoginModalOpen(false)}
                className="w-10 h-10 rounded-md hover:bg-surface-container-low flex items-center justify-center"
                aria-label="Close"
              >
                <X className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>
            {loginStatusMsg && (
              <p className="text-body-md text-on-surface-variant">{loginStatusMsg}</p>
            )}
            {loginError && (
              <p className="p-3 rounded-md bg-error-container text-on-error-container text-body-md font-semibold">
                {loginError}
              </p>
            )}
            <div className="space-y-2">
              <label htmlFor="wa-phone-input" className="text-label-sm font-bold text-secondary block">
                WhatsApp Number (Sandbox Joined)
              </label>
              <div className="flex gap-2">
                <input
                  id="wa-phone-input"
                  type="tel"
                  value={waPhone}
                  onChange={(e) => setWaPhone(e.target.value)}
                  placeholder="+918867767385"
                  className="flex-1 min-h-[44px] px-3 rounded-md border border-outline-variant bg-white text-body-md font-medium"
                />
                <button
                  type="button"
                  disabled={sendingCode || !waPhone.trim()}
                  onClick={handleSendWhatsAppCode}
                  className="min-h-[44px] px-4 rounded-md bg-primary text-on-primary font-label font-bold text-sm hover:bg-slate-800 disabled:opacity-60 whitespace-nowrap"
                >
                  {sendingCode ? 'Sending...' : 'Send Code to WhatsApp'}
                </button>
              </div>
            </div>

            {loginSession && (
              <div className="bg-secondary-container text-on-secondary-container p-4 rounded-lg space-y-3">
                <p className="text-label-md font-bold uppercase tracking-wider">Login Code</p>
                <p className="text-display-lg font-extrabold tracking-widest tabular-nums">
                  {loginSession.code}
                </p>
                <a
                  href={loginSession.whatsapp_deep_link}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center justify-center w-full min-h-[48px] px-4 py-2 rounded-md bg-safe text-on-safe font-label font-bold"
                >
                  Open WhatsApp
                </a>

                <details className="pt-3 border-t border-outline-variant">
                  <summary className="text-label-sm font-bold text-secondary cursor-pointer select-none">
                    Local Dev Quick Sign-In
                  </summary>
                  <div className="mt-2 flex gap-2">
                    <input
                      type="tel"
                      value={devPhone}
                      onChange={(e) => setDevPhone(e.target.value)}
                      placeholder="+918867767385"
                      className="flex-1 min-h-[44px] px-3 rounded-md border border-outline-variant bg-white text-body-md font-medium"
                    />
                    <button
                      type="button"
                      disabled={devVerifying}
                      onClick={async () => {
                        setDevVerifying(true);
                        setLoginError(null);
                        try {
                          const verifyRes = await devVerifyWhatsappLogin(
                            loginSession.code,
                            devPhone,
                          );
                          if (verifyRes.access_token) {
                            saveAuthTokens(verifyRes.access_token, verifyRes.refresh_token);
                            setIsLoggedIn(true);
                            setLoginModalOpen(false);
                            setLoginSession(null);
                            setLoginStatusMsg(null);
                            return;
                          }
                          const res = await pollWhatsappLogin(loginSession.login_id);
                          if (res.status === 'VERIFIED' && res.access_token) {
                            saveAuthTokens(res.access_token, res.refresh_token);
                            setIsLoggedIn(true);
                            setLoginModalOpen(false);
                            setLoginSession(null);
                          }
                        } catch (err) {
                          setLoginError(extractApiError(err));
                        } finally {
                          setDevVerifying(false);
                        }
                      }}
                      className="min-h-[44px] px-4 rounded-md bg-primary text-on-primary font-label font-bold text-sm hover:bg-slate-800 disabled:opacity-60"
                    >
                      {devVerifying ? 'Verifying...' : 'Verify Locally'}
                    </button>
                  </div>
                </details>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Page Body */}
      <main className="flex-1 w-full pb-24">{children}</main>

      {/* Persistent Bottom-Right Voice Pill */}
      {location.pathname !== '/voice-guide' && (
        <Link
          to="/voice-guide"
          aria-label={t.voicePill}
          className="fixed bottom-5 right-5 z-30 flex items-center gap-2.5 bg-primary text-on-primary px-5 py-3.5 rounded-full shadow-xl border-2 border-white hover:bg-slate-800 active:scale-95 transition min-h-[56px]"
        >
          <Mic className="w-6 h-6 text-primary-container" aria-hidden="true" />
          <span className="font-label text-label-lg font-bold">{t.voicePill}</span>
        </Link>
      )}
    </div>
  );
};
