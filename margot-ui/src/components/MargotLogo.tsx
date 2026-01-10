import { useEffect, useState, useCallback, useRef } from 'react';
import { motion } from 'framer-motion';

const TARGET_TEXT = "Margot";
const CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@#$%^&*";

interface MargotLogoProps {
  className?: string;
}

export function MargotLogo({ className = '' }: MargotLogoProps) {
  const [displayText, setDisplayText] = useState(TARGET_TEXT);
  const [isDecoding, setIsDecoding] = useState(false);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Animation settings optimized for sidebar
  const settings = {
    glowIntensity: 15,
    glitchFactor: 0.2,
    typingSpeed: 40,
  };

  const startDecoding = useCallback(() => {
    if (intervalRef.current) clearInterval(intervalRef.current);
    setIsDecoding(true);

    let iterations = 0;

    intervalRef.current = setInterval(() => {
      setDisplayText(
        TARGET_TEXT.split("")
          .map((_, index) => {
            if (index < iterations) {
              return TARGET_TEXT[index];
            }
            return CHARS[Math.floor(Math.random() * CHARS.length)];
          })
          .join("")
      );

      if (iterations >= TARGET_TEXT.length) {
        if (intervalRef.current) clearInterval(intervalRef.current);
        setIsDecoding(false);
      }

      iterations += 1 / Math.max(1, (50 / settings.typingSpeed));
    }, 30);
  }, [settings.typingSpeed]);

  useEffect(() => {
    startDecoding();
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [startDecoding]);

  const textShadow = `0 0 ${settings.glowIntensity}px rgba(34, 197, 94, ${settings.glowIntensity / 30}), 0 0 ${settings.glowIntensity * 1.5}px rgba(34, 197, 94, 0.3)`;

  const glitchVariants = {
    hidden: { x: 0, opacity: 1 },
    visible: {
      x: [0, -1, 1, -0.5, 0.5, 0],
      opacity: [1, 0.9, 1, 0.95, 1],
      transition: {
        duration: 0.15,
        repeat: settings.glitchFactor > 0 ? Infinity : 0,
        repeatDelay: Math.max(0.5, 6 - settings.glitchFactor),
        repeatType: "mirror" as const
      }
    }
  };

  return (
    <motion.span
      className={`margot-logo ${className}`}
      style={{
        textShadow: textShadow,
        filter: isDecoding ? 'blur(0.3px)' : 'none',
        color: 'rgb(34, 197, 94)',
        fontWeight: 600,
        letterSpacing: '0.05em',
        fontFamily: 'ui-monospace, SFMono-Regular, "SF Mono", Menlo, Monaco, Consolas, monospace',
      }}
      variants={glitchVariants}
      animate="visible"
    >
      {displayText}
    </motion.span>
  );
}
