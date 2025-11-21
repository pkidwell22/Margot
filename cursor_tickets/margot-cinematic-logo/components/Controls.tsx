import React from 'react';
import { AnimationSettings } from '../types';
import { RefreshCw, Monitor, Zap, Sun, Type } from 'lucide-react';

interface ControlsProps {
  settings: AnimationSettings;
  setSettings: React.Dispatch<React.SetStateAction<AnimationSettings>>;
  onReplay: () => void;
  onGenerateSlogan: () => void;
  isGenerating: boolean;
}

const Controls: React.FC<ControlsProps> = ({ 
  settings, 
  setSettings, 
  onReplay, 
  onGenerateSlogan,
  isGenerating 
}) => {
  
  const handleChange = (key: keyof AnimationSettings, value: number | boolean) => {
    setSettings(prev => ({ ...prev, [key]: value }));
  };

  return (
    <div className="w-full max-w-md bg-neutral-900/80 backdrop-blur-md border border-green-900/50 p-6 rounded-xl shadow-2xl shadow-green-900/20">
      <div className="flex items-center justify-between mb-6 border-b border-green-900/50 pb-4">
        <h2 className="text-green-400 font-mono text-sm tracking-widest uppercase">System Configuration</h2>
        <div className="flex space-x-2">
            <button 
                onClick={onReplay}
                className="p-2 hover:bg-green-900/30 rounded-full transition-colors text-green-500"
                title="Replay Animation"
            >
                <RefreshCw size={16} />
            </button>
        </div>
      </div>

      <div className="space-y-5">
        {/* Glow Intensity */}
        <div className="space-y-2">
          <div className="flex justify-between text-xs text-green-600 font-mono">
            <span className="flex items-center gap-2"><Sun size={12} /> PHOSPHOR_GLOW</span>
            <span>{settings.glowIntensity}%</span>
          </div>
          <input
            type="range"
            min="0"
            max="50"
            value={settings.glowIntensity}
            onChange={(e) => handleChange('glowIntensity', parseInt(e.target.value))}
            className="w-full h-1 bg-green-900 rounded-lg appearance-none cursor-pointer [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:w-4 [&::-webkit-slider-thumb]:h-4 [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-green-500"
          />
        </div>

        {/* Glitch Factor */}
        <div className="space-y-2">
          <div className="flex justify-between text-xs text-green-600 font-mono">
            <span className="flex items-center gap-2"><Zap size={12} /> SIGNAL_NOISE</span>
            <span>{settings.glitchFactor}</span>
          </div>
          <input
            type="range"
            min="0"
            max="5"
            step="0.5"
            value={settings.glitchFactor}
            onChange={(e) => handleChange('glitchFactor', parseFloat(e.target.value))}
            className="w-full h-1 bg-green-900 rounded-lg appearance-none cursor-pointer [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:w-4 [&::-webkit-slider-thumb]:h-4 [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-green-500"
          />
        </div>

        {/* Font Size */}
        <div className="space-y-2">
            <div className="flex justify-between text-xs text-green-600 font-mono">
                <span className="flex items-center gap-2"><Type size={12} /> TEXT_SCALE</span>
                <span>{settings.fontSize}px</span>
            </div>
            <input
                type="range"
                min="40"
                max="150"
                value={settings.fontSize}
                onChange={(e) => handleChange('fontSize', parseInt(e.target.value))}
                className="w-full h-1 bg-green-900 rounded-lg appearance-none cursor-pointer [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:w-4 [&::-webkit-slider-thumb]:h-4 [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-green-500"
            />
        </div>

        {/* Toggles */}
        <div className="flex items-center justify-between pt-2">
            <label className="flex items-center gap-3 cursor-pointer group">
                <div className={`w-10 h-5 rounded-full flex items-center px-1 transition-colors ${settings.showScanlines ? 'bg-green-600' : 'bg-neutral-700'}`}>
                    <div className={`w-3 h-3 bg-white rounded-full shadow-md transform transition-transform ${settings.showScanlines ? 'translate-x-5' : 'translate-x-0'}`} />
                </div>
                <input 
                    type="checkbox" 
                    hidden 
                    checked={settings.showScanlines}
                    onChange={(e) => handleChange('showScanlines', e.target.checked)} 
                />
                <span className="text-xs text-green-600 font-mono group-hover:text-green-400 flex items-center gap-2">
                    <Monitor size={12} /> CRT_MODE
                </span>
            </label>
        </div>

        <div className="pt-4 border-t border-green-900/50">
            <button
                onClick={onGenerateSlogan}
                disabled={isGenerating}
                className="w-full py-3 bg-green-900/20 hover:bg-green-500/20 border border-green-500 text-green-500 font-mono text-sm uppercase tracking-wider transition-all hover:shadow-[0_0_15px_rgba(34,197,94,0.3)] active:scale-[0.98] disabled:opacity-50 disabled:cursor-not-allowed"
            >
                {isGenerating ? 'PROCESSING_DATA...' : 'GENERATE_BRAND_ID [AI]'}
            </button>
        </div>
      </div>
    </div>
  );
};

export default Controls;