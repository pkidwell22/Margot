import React, { useState } from 'react';
import CanvasView from './components/CanvasView';
import { MessageSquare, Network } from 'lucide-react';

function App() {
  const [mode, setMode] = useState<'linear' | 'canvas'>('canvas');

  return (
    <div className="w-screen h-screen flex flex-col bg-margot-bg text-margot-text font-sans overflow-hidden">
      {/* Top Bar */}
      <header className="h-14 border-b border-margot-border bg-margot-surface flex items-center justify-between px-6 z-10 shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 bg-gradient-to-br from-margot-accent to-blue-500 rounded-lg flex items-center justify-center shadow-lg">
             <span className="font-bold text-black text-lg">M</span>
          </div>
          <h1 className="font-bold text-lg tracking-tight">Margot <span className="font-normal text-margot-textDim">Studio</span></h1>
        </div>

        {/* Mode Toggle */}
        <div className="flex bg-zinc-900 p-1 rounded-lg border border-margot-border">
          <button
            onClick={() => setMode('linear')}
            className={`flex items-center gap-2 px-4 py-1.5 rounded-md text-sm font-medium transition-all ${
              mode === 'linear' 
                ? 'bg-zinc-800 text-white shadow-sm' 
                : 'text-zinc-500 hover:text-zinc-300'
            }`}
          >
            <MessageSquare size={16} />
            Linear
          </button>
          <button
            onClick={() => setMode('canvas')}
            className={`flex items-center gap-2 px-4 py-1.5 rounded-md text-sm font-medium transition-all ${
              mode === 'canvas' 
                ? 'bg-zinc-800 text-white shadow-sm' 
                : 'text-zinc-500 hover:text-zinc-300'
            }`}
          >
            <Network size={16} />
            Canvas
          </button>
        </div>

        <div className="w-24 flex justify-end">
           {/* Placeholder for profile or settings */}
           <div className="w-8 h-8 rounded-full bg-zinc-800 border border-zinc-700"></div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 relative">
        {mode === 'canvas' ? (
          <CanvasView />
        ) : (
          <div className="flex items-center justify-center h-full text-margot-textDim">
            <div className="text-center space-y-4">
               <MessageSquare size={48} className="mx-auto opacity-20" />
               <p>Linear Chat Mode is currently disabled for this demo.</p>
               <button 
                 onClick={() => setMode('canvas')}
                 className="text-margot-accent hover:underline"
               >
                 Return to Canvas
               </button>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

export default App;