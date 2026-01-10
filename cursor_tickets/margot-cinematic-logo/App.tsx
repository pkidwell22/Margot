import React, { useState } from 'react';
import LogoDisplay from './components/LogoDisplay';
import { AnimationSettings } from './types';
import { generateBrandSlogan } from './services/geminiService';
import { Terminal, Play, Sparkles } from 'lucide-react';

const App: React.FC = () => {
  // Locked-in "Ideal" Settings
  const [settings] = useState<AnimationSettings>({
    glowIntensity: 35,   // Enhanced glow for black background
    glitchFactor: 0.3,   // Subtle, professional glitch
    typingSpeed: 40,     // Snappy decoding
    showScanlines: true, // Texture
    fontSize: 120,       // Large impact
  });

  const [replayTrigger, setReplayTrigger] = useState(0);
  const [slogan, setSlogan] = useState<string | null>(null);
  const [isGeneratingSlogan, setIsGeneratingSlogan] = useState(false);

  const handleReplay = () => {
    setReplayTrigger(prev => prev + 1);
  };

  const handleGenerateSlogan = async () => {
    setIsGeneratingSlogan(true);
    const mood = "Clean, Professional, Tech, Minimalist";
    const result = await generateBrandSlogan(mood);
    setSlogan(result.slogan);
    setIsGeneratingSlogan(false);
  };

  return (
    <div className="relative min-h-screen w-full bg-black overflow-hidden flex flex-col items-center justify-center font-sans">
      
      {/* CRT Scanline Overlay */}
      {settings.showScanlines && (
        <div className="absolute inset-0 pointer-events-none z-50 bg-[url('https://grainy-gradients.vercel.app/noise.svg')] opacity-[0.03]">
            <div className="absolute inset-0 bg-gradient-to-b from-transparent via-green-900/5 to-transparent bg-[length:100%_4px] animate-scanlines pointer-events-none" />
        </div>
      )}

      <div className="absolute top-8 left-8 text-green-900/40 font-mono text-[10px] tracking-widest hidden md:block select-none">
           MARGOT_OS // V.2.1 // STABLE
      </div>

      {/* Main Display Area */}
      <main className="relative z-10 flex flex-col items-center justify-center">
        
        <LogoDisplay settings={settings} triggerReplay={replayTrigger} />

        {/* Slogan Display */}
        <div className="h-16 mt-6 flex items-center justify-center">
            {slogan ? (
                <div className="font-mono text-green-500/80 tracking-[0.2em] text-xs uppercase animate-in fade-in slide-in-from-bottom-2 duration-700">
                    {slogan}
                </div>
            ) : (
                 <div className="h-4 w-4 bg-green-900/20 rounded-full animate-pulse" />
            )}
        </div>

        {/* Minimal Controls */}
        <div className="mt-12 flex items-center gap-6 opacity-0 hover:opacity-100 transition-opacity duration-500 p-4 rounded-full bg-neutral-900/50 border border-neutral-800 backdrop-blur-sm">
            <button 
                onClick={handleReplay}
                className="flex items-center gap-2 text-xs font-mono text-green-700 hover:text-green-400 transition-colors uppercase tracking-wider"
            >
                <Play size={12} /> Replay
            </button>
            <div className="w-px h-4 bg-green-900/50" />
            <button 
                onClick={handleGenerateSlogan}
                disabled={isGeneratingSlogan}
                className="flex items-center gap-2 text-xs font-mono text-green-700 hover:text-green-400 transition-colors uppercase tracking-wider disabled:opacity-50"
            >
                <Sparkles size={12} /> {isGeneratingSlogan ? 'Thinking...' : 'Identify'}
            </button>
        </div>

      </main>

      <style>{`
        @keyframes scan {
            0% { background-position: 0% 0%; }
            100% { background-position: 0% 100%; }
        }
        .animate-scanlines {
            animation: scan 8s linear infinite;
        }
      `}</style>
    </div>
  );
};

export default App;