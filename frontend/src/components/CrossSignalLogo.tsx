import { useId } from "react";

interface CrossSignalLogoProps {
  size?: "sm" | "md" | "lg";
  showSubtitle?: boolean;
  markOnly?: boolean;
  className?: string;
}

const SIZE_MAP = {
  sm: 34,
  md: 44,
  lg: 52,
} as const;

/**
 * Custom CrossSignal AI brand mark combining a faceted cyber shield,
 * concentric fingerprint/signal arcs, and cross-channel network nodes.
 */
export function CrossSignalLogo({
  size = "md",
  showSubtitle = false,
  markOnly = false,
  className = "",
}: CrossSignalLogoProps) {
  const uid = useId().replace(/:/g, "");
  const iconPx = SIZE_MAP[size];

  return (
    <div className={`cs-logo cs-logo--${size} ${className}`.trim()}>
      <svg
        width={iconPx}
        height={iconPx}
        viewBox="0 0 64 64"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="cs-logo-mark"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id={`cs-shield-stroke-${uid}`} x1="8" y1="6" x2="56" y2="58" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#60a5fa" />
            <stop offset="50%" stopColor="#22d3ee" />
            <stop offset="100%" stopColor="#3b82f6" />
          </linearGradient>
          <linearGradient id={`cs-shield-fill-${uid}`} x1="32" y1="6" x2="32" y2="58" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#0f2547" stopOpacity="0.95" />
            <stop offset="100%" stopColor="#061024" stopOpacity="0.95" />
          </linearGradient>
          <radialGradient id={`cs-core-glow-${uid}`} cx="50%" cy="46%" r="50%">
            <stop offset="0%" stopColor="#22d3ee" stopOpacity="0.35" />
            <stop offset="100%" stopColor="#3b82f6" stopOpacity="0" />
          </radialGradient>
        </defs>

        {/* Outer faceted cyber shield */}
        <path
          d="M32 4.5L54 13.5V29.5C54 43.2 44.6 53.7 32 59.5C19.4 53.7 10 43.2 10 29.5V13.5L32 4.5Z"
          fill={`url(#cs-shield-fill-${uid})`}
          stroke={`url(#cs-shield-stroke-${uid})`}
          strokeWidth="2.1"
          strokeLinejoin="round"
        />

        {/* Inner precision shield bezel */}
        <path
          d="M32 9.5L49 16.5V29.2C49 40.1 41.6 48.8 32 53.7C22.4 48.8 15 40.1 15 29.2V16.5L32 9.5Z"
          fill={`url(#cs-core-glow-${uid})`}
          stroke="rgba(103, 232, 249, 0.24)"
          strokeWidth="1"
          strokeLinejoin="round"
        />

        {/* Digital fingerprint / signal ridge arcs */}
        <path
          d="M22.5 24.5C24.8 20.6 28.2 18.8 32 18.8C35.8 18.8 39.2 20.6 41.5 24.5"
          stroke="#38bdf8"
          strokeWidth="1.5"
          strokeLinecap="round"
          opacity="0.72"
        />
        <path
          d="M21 31.8C22.2 25.4 26.6 22.8 32 22.8C37.4 22.8 41.8 25.4 43 31.8"
          stroke="#22d3ee"
          strokeWidth="1.4"
          strokeLinecap="round"
          strokeDasharray="3.2 2.4"
          opacity="0.82"
        />
        <path
          d="M24.2 38.2C26.1 41.6 28.9 43.4 32 43.4C35.1 43.4 37.9 41.6 39.8 38.2"
          stroke="#60a5fa"
          strokeWidth="1.4"
          strokeLinecap="round"
          opacity="0.75"
        />

        {/* Cross-signal network edges */}
        <path
          d="M21.5 22.5L32 31.5L42.5 22.5M32 31.5V44.5M21.5 38.5L32 31.5L42.5 38.5"
          stroke="#67e8f9"
          strokeWidth="1.35"
          strokeLinecap="round"
          strokeLinejoin="round"
          opacity="0.85"
        />

        {/* Network nodes */}
        <circle cx="21.5" cy="22.5" r="2.2" fill="#38bdf8" stroke="#08142b" strokeWidth="1" />
        <circle cx="42.5" cy="22.5" r="2.2" fill="#38bdf8" stroke="#08142b" strokeWidth="1" />
        <circle cx="21.5" cy="38.5" r="2.1" fill="#60a5fa" stroke="#08142b" strokeWidth="1" />
        <circle cx="42.5" cy="38.5" r="2.1" fill="#60a5fa" stroke="#08142b" strokeWidth="1" />
        <circle cx="32" cy="44.5" r="2.1" fill="#22d3ee" stroke="#08142b" strokeWidth="1" />

        {/* Central signal core */}
        <circle cx="32" cy="31.5" r="3.6" fill="#22d3ee" />
        <circle cx="32" cy="31.5" r="1.5" fill="#f8fafc" />
      </svg>

      {!markOnly && (
        <div className="cs-logo-text-group">
          <div className="cs-logo-wordmark">
            <span className="cs-logo-name">CrossSignal</span>
            <span className="cs-logo-ai">AI</span>
          </div>
          {showSubtitle && (
            <div className="cs-logo-tagline">CYBER THREAT &amp; SCAM FORENSICS</div>
          )}
        </div>
      )}
    </div>
  );
}
