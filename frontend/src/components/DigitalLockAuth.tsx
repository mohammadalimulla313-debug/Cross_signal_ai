import { useState, type FormEvent } from "react";
import { AlertTriangle, ArrowRight, Check, Eye, EyeOff, Lock, Mail, User } from "lucide-react";
import AuthSignalGlobe from "./AuthSignalGlobe";
import CrossSignalMark from "../assets/CrossSignalMark.svg";

export type AuthMode = "signup" | "login";

interface DigitalLockAuthProps {
  healthFailed: boolean;
  initialMode?: AuthMode;
  onLogin: (email: string, password: string) => Promise<void>;
  onSignup: (payload: {
    full_name: string;
    email: string;
    password: string;
    confirm_password: string;
  }) => Promise<void>;
  authError: string;
  onClearError: () => void;
}

export function DigitalLockAuth({
  healthFailed,
  initialMode = "signup",
  onLogin,
  onSignup,
  authError,
  onClearError,
}: DigitalLockAuthProps) {
  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [fullName, setFullName] = useState("");
  const [signupEmail, setSignupEmail] = useState("");
  const [signupPassword, setSignupPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [localError, setLocalError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const displayedError = localError || authError;
  const passwordsMatch = mode === "signup" && confirmPassword.length > 0 && signupPassword === confirmPassword;
  const passwordsMismatch = mode === "signup" && confirmPassword.length > 0 && signupPassword !== confirmPassword;

  const switchMode = (next: AuthMode) => {
    setMode(next);
    setLocalError("");
    setShowPassword(false);
    setShowConfirmPassword(false);
    onClearError();
  };

  const clearLocalError = () => {
    if (localError) setLocalError("");
  };

  const handleSignupSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLocalError("");
    onClearError();
    const trimmedName = fullName.trim();
    const trimmedEmail = signupEmail.trim();
    if (trimmedName.length < 2) {
      setLocalError("Please enter your full name (at least 2 characters).");
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setLocalError("Please enter a valid email address.");
      return;
    }
    if (signupPassword.length < 6) {
      setLocalError("Password must be at least 6 characters long.");
      return;
    }
    if (signupPassword !== confirmPassword) {
      setLocalError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      await onSignup({
        full_name: trimmedName,
        email: trimmedEmail,
        password: signupPassword,
        confirm_password: confirmPassword,
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleLoginSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLocalError("");
    onClearError();
    const trimmedEmail = loginEmail.trim();
    if (!trimmedEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setLocalError("Please enter a valid email address.");
      return;
    }
    if (!loginPassword) {
      setLocalError("Please enter your password.");
      return;
    }
    setSubmitting(true);
    try {
      await onLogin(trimmedEmail, loginPassword);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-page">
      <AuthSignalGlobe />
      <main className="auth-layout">
        <section className="auth-intro" aria-label="CrossSignal AI">
          <a className="auth-brand" href="#login" aria-label="CrossSignal AI home">
            <img src={CrossSignalMark} alt="" />
            <span>CrossSignal <em>AI</em></span>
          </a>
          <div className="auth-intro-copy">
            <div className="auth-eyebrow"><span /> CROSS-CHANNEL THREAT INTELLIGENCE</div>
            <h1>Connect the signals.<br /><em>Uncover the pattern.</em></h1>
            <p>Bring reports, indicators and channels into focus. Find the relationships that deserve a closer look.</p>
          </div>
          <div className="auth-intro-foot"><span className="auth-live-dot" /> A workspace for careful investigation</div>
        </section>

        <section className="auth-form-side">
          <div className="auth-form-panel">
            <div className="auth-panel-eyebrow">ACCOUNT ACCESS</div>
            <div className="auth-heading">
              <h2>{mode === "signup" ? "Create your account" : "Sign in to your account"}</h2>
              <p>{mode === "signup" ? "Start your CrossSignal AI workspace." : "Continue to your CrossSignal AI workspace."}</p>
            </div>

            {healthFailed && (
              <div className="auth-alert" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>The API is currently unavailable. Please try again after it is restored.</span>
              </div>
            )}
            {displayedError && (
              <div className="auth-alert" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{displayedError}</span>
              </div>
            )}

            {mode === "signup" ? (
              <form className="auth-form" onSubmit={(event) => void handleSignupSubmit(event)} noValidate>
                <div className="auth-field">
                  <label htmlFor="signup-name">Full name</label>
                  <div className="auth-input-wrap">
                    <User size={16} aria-hidden="true" />
                    <input id="signup-name" type="text" autoComplete="name" placeholder="Your name" value={fullName} onChange={(event) => { setFullName(event.target.value); clearLocalError(); }} required />
                  </div>
                </div>
                <div className="auth-field">
                  <label htmlFor="signup-email">Email</label>
                  <div className="auth-input-wrap">
                    <Mail size={16} aria-hidden="true" />
                    <input id="signup-email" type="email" autoComplete="email" placeholder="you@company.com" value={signupEmail} onChange={(event) => { setSignupEmail(event.target.value); clearLocalError(); }} required />
                  </div>
                </div>
                <div className="auth-field-grid">
                  <div className="auth-field">
                    <label htmlFor="signup-password">Password</label>
                    <div className="auth-input-wrap auth-input-wrap--toggle">
                      <Lock size={16} aria-hidden="true" />
                      <input id="signup-password" type={showPassword ? "text" : "password"} autoComplete="new-password" placeholder="Min. 6 chars" value={signupPassword} onChange={(event) => { setSignupPassword(event.target.value); clearLocalError(); }} required />
                      <button type="button" className="auth-visibility-button" onClick={() => setShowPassword((visible) => !visible)} aria-label={showPassword ? "Hide password" : "Show password"}>{showPassword ? <EyeOff size={16} /> : <Eye size={16} />}</button>
                    </div>
                  </div>
                  <div className="auth-field">
                    <label htmlFor="signup-confirm-password">Confirm password</label>
                    <div className={`auth-input-wrap auth-input-wrap--toggle ${passwordsMismatch ? "is-invalid" : passwordsMatch ? "is-valid" : ""}`}>
                      <Lock size={16} aria-hidden="true" />
                      <input id="signup-confirm-password" type={showConfirmPassword ? "text" : "password"} autoComplete="new-password" placeholder="Re-enter" value={confirmPassword} onChange={(event) => { setConfirmPassword(event.target.value); clearLocalError(); }} required />
                      <button type="button" className="auth-visibility-button" onClick={() => setShowConfirmPassword((visible) => !visible)} aria-label={showConfirmPassword ? "Hide confirm password" : "Show confirm password"}>{showConfirmPassword ? <EyeOff size={16} /> : <Eye size={16} />}</button>
                    </div>
                    {passwordsMismatch && <span className="auth-inline-error">Passwords do not match</span>}
                    {passwordsMatch && <span className="auth-inline-success"><Check size={12} /> Passwords match</span>}
                  </div>
                </div>
                <button className="auth-submit" type="submit" disabled={submitting}>
                  <span>{submitting ? "Creating account…" : "Create account"}</span><ArrowRight size={16} />
                </button>
              </form>
            ) : (
              <form className="auth-form" onSubmit={(event) => void handleLoginSubmit(event)} noValidate>
                <div className="auth-field">
                  <label htmlFor="login-email">Email</label>
                  <div className="auth-input-wrap">
                    <Mail size={16} aria-hidden="true" />
                    <input id="login-email" type="email" autoComplete="email" placeholder="you@company.com" value={loginEmail} onChange={(event) => { setLoginEmail(event.target.value); clearLocalError(); }} required />
                  </div>
                </div>
                <div className="auth-field">
                  <label htmlFor="login-password">Password</label>
                  <div className="auth-input-wrap auth-input-wrap--toggle">
                    <Lock size={16} aria-hidden="true" />
                    <input id="login-password" type={showPassword ? "text" : "password"} autoComplete="current-password" placeholder="Enter your password" value={loginPassword} onChange={(event) => { setLoginPassword(event.target.value); clearLocalError(); }} required />
                    <button type="button" className="auth-visibility-button" onClick={() => setShowPassword((visible) => !visible)} aria-label={showPassword ? "Hide password" : "Show password"}>{showPassword ? <EyeOff size={16} /> : <Eye size={16} />}</button>
                  </div>
                </div>
                <button className="auth-submit" type="submit" disabled={submitting}>
                  <span>{submitting ? "Signing in…" : "Sign in"}</span><ArrowRight size={16} />
                </button>
              </form>
            )}

            <div className="auth-switch">
              {mode === "signup" ? (
                <>Already have an account? <button type="button" onClick={() => switchMode("login")}>Sign in</button></>
              ) : (
                <>New to CrossSignal AI? <button type="button" onClick={() => switchMode("signup")}>Create account</button></>
              )}
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
