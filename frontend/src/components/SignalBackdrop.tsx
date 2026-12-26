import { useEffect, useRef } from "react";
import FloatingLines from "./FloatingLines";

const STRAND_SPREAD = [-36, -28, -20, -12, -4, 4, 12, 20, 28, 36];
const STRAND_COLORS = ["#b9e86b", "#89994c", "#78a992", "#b9e86b", "#8da66d"];
const SILK_PATH = "M-120 170 C180 170 330 730 730 460 S1190 190 1560 730";

/** Shared, click-through atmospheric background for the app and auth screens. */
export function SignalBackdrop({ placement = "viewport" }: { placement?: "viewport" | "dashboard" }) {
  const glowRef = useRef<HTMLSpanElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const mouseEffects =
    typeof window !== "undefined" &&
    window.matchMedia("(pointer: fine)").matches &&
    !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  useEffect(() => {
    if (placement !== "dashboard" || !mouseEffects || !glowRef.current || !rootRef.current) return;
    const glow = glowRef.current;
    const root = rootRef.current;
    let frame = 0;
    let x = -300;
    let y = -300;
    let targetX = x;
    let targetY = y;
    let active = false;
    const tick = () => {
      x += (targetX - x) * 0.18;
      y += (targetY - y) * 0.18;
      glow.style.transform = `translate3d(${x}px, ${y}px, 0) translate(-50%, -50%)`;
      glow.style.opacity = active ? "1" : "0";
      if (Math.abs(targetX - x) > 0.3 || Math.abs(targetY - y) > 0.3) {
        frame = requestAnimationFrame(tick);
      } else {
        frame = 0;
      }
    };
    const move = (event: PointerEvent) => {
      if (event.pointerType !== "mouse") return;
      const bounds = glow.parentElement?.getBoundingClientRect();
      if (!bounds || event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) {
        active = false;
      } else {
        targetX = event.clientX - bounds.left;
        targetY = event.clientY - bounds.top;
        active = true;
        root.style.setProperty("--trail-shift-x", `${((targetX / bounds.width) - 0.5) * 12}px`);
        root.style.setProperty("--trail-shift-y", `${((targetY / bounds.height) - 0.5) * 8}px`);
      }
      if (!frame) frame = requestAnimationFrame(tick);
    };
    const leave = () => {
      active = false;
      targetX = -300;
      targetY = -300;
      root.style.setProperty("--trail-shift-x", "0px");
      root.style.setProperty("--trail-shift-y", "0px");
      if (!frame) frame = requestAnimationFrame(tick);
    };
    window.addEventListener("pointermove", move, { passive: true });
    window.addEventListener("blur", leave);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("blur", leave);
      if (frame) cancelAnimationFrame(frame);
    };
  }, [mouseEffects, placement]);

  return (
    <div ref={rootRef} className={`signal-backdrop signal-backdrop-${placement}`} aria-hidden="true">
      <FloatingLines
        className="signal-backdrop-lines"
        linesGradient={["#b9ee70", "#899648", "#729f8a", "#b9ee70"]}
        lineCount={[16, 19, 16]}
        lineDistance={[2.8, 2.4, 2.8]}
        animationSpeed={0.2}
        amplitude={1.35}
        lineWidth={0.85}
        glow={0.82}
        brightness={0.72}
        depthOfField={0.18}
        edgeFade={0.12}
        interactive={mouseEffects}
        bendRadius={7}
        bendStrength={-0.38}
        mouseDamping={0.075}
        parallax={mouseEffects}
        parallaxStrength={0.1}
        clickSwirl={false}
        intro={false}
        opacity={0.58}
        mixBlendMode="screen"
      />
      {placement === "dashboard" && (
        <svg className="dashboard-light-trails" viewBox="0 0 1440 900" preserveAspectRatio="none">
          <g className="dashboard-light-trails-shift" fill="none" strokeLinecap="round">
            {STRAND_SPREAD.flatMap((offset, strandIndex) => {
              const color = STRAND_COLORS[strandIndex % STRAND_COLORS.length];
              const transform = `translate(0 ${offset})`;
              const delay = `${-(strandIndex * 1.35)}s`;
              return [
                <path key={`halo-${strandIndex}`} className="dashboard-trail-halo" d={SILK_PATH} transform={transform} style={{ stroke: color }} />,
                <path key={`base-${strandIndex}`} className="dashboard-trail-base" d={SILK_PATH} transform={transform} style={{ stroke: color }} />,
                <path key={`flow-${strandIndex}`} className="dashboard-trail-flow" d={SILK_PATH} transform={transform} style={{ stroke: color, animationDelay: delay }} />
              ];
            })}
          </g>
        </svg>
      )}
      <span className="signal-cursor-glow" ref={glowRef} />
    </div>
  );
}
