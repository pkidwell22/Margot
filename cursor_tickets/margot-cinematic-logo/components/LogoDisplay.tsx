import React, { useEffect, useState, useCallback, useRef } from 'react';
import { motion } from 'framer-motion';
import { AnimationSettings } from '../types';

interface LogoDisplayProps {
  settings: AnimationSettings;
  triggerReplay: number; // Incremented to force replay
}

const TARGET_TEXT = "Margot";
const CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@#$%^&*()";

const LogoDisplay: React.FC<LogoDisplayProps> = ({ settings, triggerReplay }) => {
  const [displayText, setDisplayText] = useState(TARGET_TEXT);
  const [isDecoding, setIsDecoding] = useState(false);
  
  // Ref to manage the decoding interval to prevent overlap
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const startDecoding = useCallback(() => {
    if (intervalRef.current) clearInterval(intervalRef.current);
    setIsDecoding(true);
    
    let iterations = 0;
    
    intervalRef.current = setInterval(() => {
      setDisplayText(prev => 
        TARGET_TEXT.split("")
          .map((letter, index) => {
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

      // Speed of decoding relative to typing speed setting
      // Lower setting = slower (more delay between iterations)
      iterations += 1 / Math.max(1, (50 / settings.typingSpeed)); 
      
    }, 30); // Base tick rate
  }, [settings.typingSpeed]);

  // Trigger animation on mount or when replay triggers
  useEffect(() => {
    startDecoding();
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [triggerReplay, startDecoding]);

  // Dynamic text shadow based on glow intensity
  const textShadow = `0 0 ${settings.glowIntensity}px rgba(34, 197, 94, ${settings.glowIntensity / 20}), 0 0 ${settings.glowIntensity * 2}px rgba(34, 197, 94, 0.5)`;

  // Glitch effect variants
  const glitchVariants = {
    hidden: { x: 0, opacity: 1 },
    visible: {
      x: [0, -2, 2, -1, 1, 0],
      opacity: [1, 0.8, 1, 0.9, 1],
      transition: {
        duration: 0.2,
        repeat: settings.glitchFactor > 0 ? Infinity : 0,
        repeatDelay: Math.max(0.5, 5 - settings.glitchFactor), // Higher factor = more frequent
        repeatType: "mirror" as const
      }
    }
  };

  return (
    <div className="relative z-10 flex flex-col items-center justify-center min-h-[300px]">
      <motion.div
        className="font-bold text-green-500 tracking-tight select-none"
        style={{ 
          fontSize: `${settings.fontSize}px`,
          textShadow: textShadow,
          filter: isDecoding ? 'blur(0.5px)' : 'none'
        }}
        variants={glitchVariants}
        animate="visible"
      >
        {displayText}
      </motion.div>
    </div>
  );
};

export default LogoDisplay;