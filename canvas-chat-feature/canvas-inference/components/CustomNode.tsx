import React, { memo, useRef, useEffect, useState } from 'react';
import { Handle, Position, NodeProps, NodeResizer } from 'reactflow';
import { createPortal } from 'react-dom';
import { MessageCircle, GitBranch, Bot, User, Loader2, Send, Quote, ExternalLink, ChevronDown } from 'lucide-react';
import { NodeData, Message } from '../types';
import { addMessageToConversation, getConversation, branchConversation, branchConversationFromQuote, updateConversationModel, updateConversationTitle, updateNodeDimensions, clearAutoTrigger } from '../services/store';
import { streamResponse } from '../services/geminiService';
import MarkdownRenderer from './MarkdownRenderer';

const MODELS = [
  { id: 'gemini-2.5-flash', name: 'Gemini 2.5 Flash' },
  { id: 'gemini-3-pro-preview', name: 'Gemini 3.0 Pro' },
];

interface SelectionState {
  text: string;
  messageId: string;
  x: number;
  y: number;
}

const CustomNode = memo(({ id, data, selected }: NodeProps<NodeData>) => {
  const [inputValue, setInputValue] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [selection, setSelection] = useState<SelectionState | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  // Scroll to bottom when messages update
  useEffect(() => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [data.messages.length, isStreaming]);

  // Handle outside click for tooltip
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
       if (selection && !(e.target as HTMLElement).closest('.selection-tooltip')) {
         setSelection(null);
         window.getSelection()?.removeAllRanges();
       }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [selection]);

  const handleRefresh = () => {
    window.dispatchEvent(new CustomEvent('MARGOT_REFRESH_CANVAS'));
  };

  // Core generation logic
  const generateResponse = async () => {
    if (isStreaming) return;
    
    setIsStreaming(true);
    handleRefresh(); // Ensure UI shows loading state if needed

    // Prepare placeholder for model message
    const modelMsgId = addMessageToConversation(data.conversationId, 'model', '').id;
    
    try {
      let accumluatedResponse = '';
      const currentConv = getConversation(data.conversationId);
      // Exclude the empty placeholder we just added from history sent to API
      const messagesForApi = currentConv.messages.slice(0, -1);
      
      await streamResponse(messagesForApi, currentConv.model, (chunk, sources) => {
        accumluatedResponse += chunk;
        
        // Directly update the message in the store (mutable for performance in this demo)
        const conv = getConversation(data.conversationId);
        const msg = conv.messages.find(m => m.id === modelMsgId);
        if (msg) {
          msg.content = accumluatedResponse;
          if (sources) msg.webSources = sources;
        }
        
        handleRefresh(); 
      });

      // Auto-title logic
      const lastUserMsg = currentConv.messages[currentConv.messages.length - 2];
      if (currentConv.messages.length < 6 && lastUserMsg?.role === 'user') {
         const userText = lastUserMsg.content;
         const title = userText.slice(0, 30) + (userText.length > 30 ? '...' : '');
         updateConversationTitle(data.conversationId, title);
      }

    } catch (error) {
      console.error(error);
      addMessageToConversation(data.conversationId, 'system', 'Error generating response.');
    } finally {
      setIsStreaming(false);
      handleRefresh();
    }
  };

  // Check for auto-trigger (e.g. when branched from quote)
  useEffect(() => {
    if (data.autoTrigger) {
      clearAutoTrigger(id); // Consume the flag
      generateResponse();
    }
  }, [data.autoTrigger, id]);

  const handleResizeEnd = (event: any, params: { width: number, height: number }) => {
    updateNodeDimensions(id, params.width, params.height);
  };

  const handleModelChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    updateConversationModel(data.conversationId, e.target.value);
    handleRefresh();
  };

  const handleTextSelection = (e: React.MouseEvent, messageId: string) => {
    const winSelection = window.getSelection();
    if (!winSelection || winSelection.isCollapsed) return;

    const text = winSelection.toString().trim();
    if (text.length > 0) {
      const range = winSelection.getRangeAt(0);
      const rect = range.getBoundingClientRect();
      setSelection({
        text,
        messageId,
        x: rect.left + (rect.width / 2),
        y: rect.top
      });
    }
  };

  const handleDoubleClick = (e: React.MouseEvent, messageId: string) => {
    e.stopPropagation();
    const target = e.currentTarget;
    
    const range = document.createRange();
    range.selectNodeContents(target);
    
    const winSelection = window.getSelection();
    if (winSelection) {
      winSelection.removeAllRanges();
      winSelection.addRange(range);
      
      const text = winSelection.toString().trim();
      if (text.length > 0) {
        const rect = range.getBoundingClientRect();
        setSelection({
          text,
          messageId,
          x: rect.left + (rect.width / 2),
          y: rect.top
        });
      }
    }
  };

  const handleSend = async () => {
    if (!inputValue.trim() || isStreaming) return;

    const userText = inputValue.trim();
    setInputValue('');
    
    // 1. Add user message
    addMessageToConversation(data.conversationId, 'user', userText);
    handleRefresh(); // Update UI immediately

    // 2. Trigger generation
    await generateResponse();
  };

  const handleBranch = (messageId: string) => {
    try {
      branchConversation(data.conversationId, messageId, id);
      handleRefresh();
    } catch (e) {
      console.error(e);
    }
  };

  const handleBranchFromQuote = () => {
    if (!selection) return;
    try {
      branchConversationFromQuote(data.conversationId, selection.messageId, id, selection.text);
      setSelection(null);
      window.getSelection()?.removeAllRanges();
      handleRefresh();
    } catch (e) {
      console.error(e);
    }
  };

  return (
    <>
      <NodeResizer 
        color="#34d399" 
        isVisible={selected} 
        minWidth={350} 
        minHeight={400} 
        onResizeEnd={handleResizeEnd}
      />
      <div 
        ref={containerRef}
        className={`
          w-full h-full flex flex-col bg-margot-surface border-2 rounded-xl overflow-hidden
          ${selected ? 'border-margot-accent shadow-[0_0_25px_rgba(52,211,153,0.2)]' : 'border-margot-border shadow-xl'}
        `}
      >
        {/* Inputs Handle */}
        <Handle type="target" position={Position.Left} className="!bg-margot-accent !w-3 !h-3 !border-margot-bg" />

        {/* Header */}
        <div className="bg-margot-bg/80 backdrop-blur p-3 border-b border-margot-border flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2 overflow-hidden">
            <MessageCircle size={18} className="text-margot-accent flex-shrink-0" />
            <span className="font-bold text-sm truncate text-margot-text">{data.title}</span>
          </div>
          <div className="relative">
             <select
              value={data.model}
              onChange={handleModelChange}
              className="appearance-none bg-zinc-900 border border-zinc-700 hover:border-margot-accent/50 text-[10px] text-zinc-400 hover:text-margot-text rounded px-2 py-1 pr-5 cursor-pointer focus:outline-none transition-colors"
            >
              {MODELS.map(m => (
                <option key={m.id} value={m.id}>{m.name}</option>
              ))}
            </select>
            <ChevronDown size={10} className="absolute right-1.5 top-1/2 -translate-y-1/2 text-zinc-500 pointer-events-none" />
          </div>
        </div>

        {/* Messages Body */}
        <div 
          className="flex-1 p-4 overflow-y-auto custom-scrollbar flex flex-col gap-4 bg-zinc-900/30 nowheel nodrag cursor-default"
          onWheel={(e) => e.stopPropagation()} 
        >
          {data.messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full text-margot-textDim opacity-50">
              <Bot size={32} className="mb-2" />
              <span className="text-xs">Start a conversation...</span>
            </div>
          ) : (
            data.messages.map((msg) => (
              <div key={msg.id} className={`group relative flex gap-3 ${msg.role === 'user' ? 'flex-row-reverse' : ''}`}>
                {/* Avatar */}
                <div className={`w-6 h-6 rounded-full flex items-center justify-center shrink-0 mt-1 ${msg.role === 'user' ? 'bg-blue-600/80' : 'bg-margot-accent/80 text-black'}`}>
                  {msg.role === 'user' ? <User size={12} /> : <Bot size={12} />}
                </div>

                {/* Bubble */}
                <div className={`flex flex-col max-w-[85%] ${msg.role === 'user' ? 'items-end' : 'items-start'}`}>
                  <div 
                    onMouseDown={(e) => e.stopPropagation()}
                    onMouseUp={(e) => handleTextSelection(e, msg.id)}
                    onDoubleClick={(e) => handleDoubleClick(e, msg.id)}
                    className={`nodrag select-text rounded-xl p-2.5 text-xs cursor-text selection:bg-margot-accent selection:text-black ${
                      msg.role === 'user' 
                        ? 'bg-zinc-800 text-white' 
                        : 'bg-zinc-950 border border-white/5 text-margot-text'
                    }`}
                  >
                    {msg.content ? (
                      msg.role === 'user' ? (
                         <p className="whitespace-pre-wrap">{msg.content}</p>
                      ) : (
                         <MarkdownRenderer content={msg.content} />
                      )
                    ) : (
                      <span className="opacity-50 italic flex items-center gap-1"><Loader2 size={10} className="animate-spin"/> Thinking...</span>
                    )}
                  </div>

                  {/* Web Sources */}
                  {msg.role === 'model' && msg.webSources && msg.webSources.length > 0 && (
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {msg.webSources.map((source, idx) => (
                        <a 
                          key={idx} 
                          href={source.uri} 
                          target="_blank" 
                          rel="noopener noreferrer"
                          className="flex items-center gap-1 text-[9px] bg-black/40 hover:bg-black/60 text-margot-textDim hover:text-margot-accent px-1.5 py-0.5 rounded border border-white/5 transition-colors max-w-full"
                          title={source.title}
                        >
                          <ExternalLink size={8} />
                          <span className="truncate max-w-[120px]">{source.title || new URL(source.uri).hostname}</span>
                        </a>
                      ))}
                    </div>
                  )}
                </div>

                {/* Quick Branch Button */}
                <button 
                  onClick={() => handleBranch(msg.id)}
                  className={`absolute top-0 opacity-0 group-hover:opacity-100 transition-opacity p-1 rounded-full bg-margot-surface border border-margot-accent text-margot-accent hover:bg-margot-accent hover:text-black
                    ${msg.role === 'user' ? '-left-8' : '-right-8'}
                  `}
                  title="Branch from here"
                >
                  <GitBranch size={12} />
                </button>
              </div>
            ))
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Input Footer */}
        <div className="p-3 bg-margot-surface border-t border-margot-border shrink-0 nodrag">
          <div className="relative flex items-end gap-2">
             <textarea
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
                placeholder="Type a message..."
                className="w-full bg-zinc-900 border border-margot-border rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-margot-accent resize-none h-[42px] max-h-[100px] custom-scrollbar"
                onWheel={(e) => e.stopPropagation()}
             />
             <button 
               onClick={handleSend}
               disabled={isStreaming || !inputValue.trim()}
               className="p-2.5 rounded-lg bg-margot-accent/10 text-margot-accent hover:bg-margot-accent hover:text-black disabled:opacity-30 disabled:hover:bg-transparent disabled:hover:text-margot-accent transition-all"
             >
               {isStreaming ? <Loader2 size={18} className="animate-spin" /> : <Send size={18} />}
             </button>
          </div>
        </div>

        {/* Output Handle */}
        <Handle type="source" position={Position.Right} className="!bg-margot-accent !w-3 !h-3 !border-margot-bg" />
      </div>

      {/* Selection Tooltip (Portal to Body) */}
      {selection && createPortal(
        <div 
          className="selection-tooltip fixed z-[9999] transform -translate-x-1/2 -translate-y-full mb-2 pointer-events-auto"
          style={{ left: selection.x, top: selection.y - 10 }}
        >
          <button
            onClick={handleBranchFromQuote}
            className="bg-margot-accent text-black px-3 py-1.5 rounded-full shadow-[0_4px_15px_rgba(0,0,0,0.5)] flex items-center gap-2 text-xs font-bold hover:scale-105 transition-transform animate-in fade-in zoom-in duration-200 border border-white/20"
          >
            <Quote size={12} className="fill-black" />
            Branch from selection
          </button>
          {/* Arrow */}
          <div className="absolute left-1/2 -bottom-1 -translate-x-1/2 w-2 h-2 bg-margot-accent rotate-45"></div>
        </div>,
        document.body
      )}
    </>
  );
});

export default CustomNode;
