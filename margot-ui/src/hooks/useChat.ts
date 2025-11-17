import { useState, useCallback, useRef } from 'react';
import { Message } from '../types';
// import { fetch as tauriFetch } from '@tauri-apps/plugin-http';  // Disabled - using browser fetch for better streaming support
import { getToolMessage } from '../utils/toolMessages';
import { getUserId, generateConversationId } from '../utils/userManager';

const API_URL = 'http://127.0.0.1:8000/api/chat/completions';

// Always use browser fetch for better streaming support
// Tauri's HTTP plugin may not fully support ReadableStream
const fetchFn = fetch;

export const useChat = () => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [toolStatus, setToolStatus] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<string>(() => generateConversationId());
  const messagesRef = useRef<Message[]>([]);
  const userIdRef = useRef<string>(getUserId());

  // Keep ref in sync with state
  const updateMessages = (newMessages: Message[]) => {
    messagesRef.current = newMessages;
    setMessages(newMessages);
  };

  const sendMessage = useCallback(async (content: string) => {
    console.log('[STREAM] ========== sendMessage called ==========');
    console.log('[STREAM] Content:', content);
    console.log('[STREAM] isStreaming:', isStreaming);

    if (!content.trim() || isStreaming) {
      console.log('[STREAM] Message rejected:', { reason: !content.trim() ? 'empty' : 'already streaming' });
      return;
    }

    const trimmedContent = content.trim();
    console.log('[STREAM] Starting stream for message:', trimmedContent.substring(0, 50) + '...');

    // Add user message
    const userMessage: Message = { 
      role: 'user', 
      content: trimmedContent,
      timestamp: new Date()
    };
    const messagesToSend = [...messagesRef.current, userMessage];
    updateMessages(messagesToSend);

    // All messages go through chat endpoint (which routes through coordinator)
    setIsStreaming(true);
    let assistantMessage = '';
    let chunkCount = 0;
    let lineCount = 0;

    try {
      console.log('[STREAM] Fetching from:', API_URL);
      console.log('[STREAM] Using fetch function: Browser (native fetch)');
      console.log('[STREAM] User ID:', userIdRef.current);
      console.log('[STREAM] Conversation ID:', conversationId);
      const response = await fetchFn(API_URL, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          messages: messagesToSend.map(m => ({
            role: m.role,
            content: m.content
          })),
          stream: true,
          user_id: userIdRef.current,
          conversation_id: conversationId,
          enable_memory: true
        })
      });

      console.log('[STREAM] Response status:', response.status, response.statusText);
      console.log('[STREAM] Response headers:', response.headers);
      console.log('[STREAM] Response body type:', typeof response.body);
      console.log('[STREAM] Response body:', response.body);

      if (!response.ok) {
        const errorText = await response.text();
        console.error('[STREAM] Error response body:', errorText);
        throw new Error(`HTTP error! status: ${response.status} - ${errorText}`);
      }

      const reader = response.body?.getReader();
      if (!reader) {
        console.error('[STREAM] Response body is not readable');
        console.error('[STREAM] Attempting to read as text instead...');
        const text = await response.text();
        console.error('[STREAM] Got text response:', text.substring(0, 200));
        throw new Error('Response body is not readable - streaming not supported');
      }

      console.log('[STREAM] Reader obtained, starting to read stream...');
      const decoder = new TextDecoder();

      // Add empty assistant message for streaming
      updateMessages([...messagesRef.current, { 
        role: 'assistant', 
        content: '',
        timestamp: new Date()
      }]);

      let streamDone = false;
      
      try {
        while (true) {
          console.log(`[STREAM] Reading chunk #${++chunkCount}...`);
          const { done, value } = await reader.read();
          
          if (done) {
            console.log('[STREAM] [OK] Stream complete (done=true)');
            streamDone = true;
            break;
          }

          console.log(`[STREAM] Chunk #${chunkCount} received, length:`, value?.length || 0);
          const chunk = decoder.decode(value, { stream: true });
          console.log(`[STREAM] Decoded chunk (first 200 chars):`, chunk.substring(0, 200));
          const lines = chunk.split('\n');
          console.log(`[STREAM] Split into ${lines.length} lines`);

          for (const line of lines) {
            if (!line.trim()) {
              continue;
            }
            
            lineCount++;
            if (line.startsWith('data: ')) {
              const data = line.slice(6).trim();
              console.log(`[STREAM] Line #${lineCount} - data:`, data.substring(0, 100));
              
              if (data === '[DONE]') {
                console.log('[STREAM] [OK] Received [DONE] signal');
                streamDone = true;
                break;
              }

              if (!data) {
                console.log(`[STREAM] Line #${lineCount} - empty data, skipping`);
                continue;
              }

              try {
                const parsed = JSON.parse(data);
                console.log(`[STREAM] Line #${lineCount} - parsed JSON:`, JSON.stringify(parsed).substring(0, 200));
                
                // Handle tool execution status
                if (parsed.status === 'executing_tool') {
                  const toolName = parsed.tool || '';
                  const query = parsed.query || '';
                  const statusMessage = getToolMessage(toolName, query);
                  console.log(`[STREAM] [TOOL] Tool execution status: ${statusMessage}`);
                  setToolStatus(statusMessage);
                  continue;
                }
                
                // Handle status updates (searching, accessing files, etc.)
                if (parsed.status) {
                  console.log(`[STREAM] 📊 Status update:`, parsed.status, parsed.query ? `query: ${parsed.query}` : '');
                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];
                  
                  // Determine loading message based on status or tool type
                  let loadingMessage = 'Thinking...';
                  if (parsed.status === 'searching') {
                    loadingMessage = 'Searching web...';
                  } else if (parsed.status === 'accessing_files' || parsed.tool === 'list_directory' || parsed.tool === 'read_file') {
                    loadingMessage = 'Accessing files...';
                  }
                  console.log(`[STREAM] Loading message: ${loadingMessage}`);
                  
                  if (lastMsg?.role === 'assistant') {
                    current[current.length - 1] = {
                      role: 'assistant',
                      content: '',
                      isSearching: parsed.status === 'searching',
                      searchQuery: parsed.query || '',
                      timestamp: lastMsg.timestamp || new Date()
                    };
                  } else {
                    current.push({
                      role: 'assistant',
                      content: '',
                      isSearching: parsed.status === 'searching',
                      searchQuery: parsed.query || '',
                      timestamp: new Date()
                    });
                  }
                  updateMessages(current);
                  continue;
                }
                
                // Handle tool calls (transparent - don't show to user, just keep loading)
                const toolCalls = parsed.choices?.[0]?.delta?.tool_calls;
                if (toolCalls) {
                  console.log('[STREAM] [TOOL] Tool call detected:', toolCalls);
                  
                  // Detect tool type from function name
                  const toolCall = toolCalls[0];
                  const functionName = toolCall?.function?.name || '';
                  console.log(`[STREAM] Tool function name: ${functionName}`);
                  
                  // Update loading message based on tool type
                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];
                  
                  // Desktop Commander tools: list_directory, read_file, search_files, start_process, write_file
                  const desktopCommanderTools = ['list_directory', 'read_file', 'search_files', 'start_process', 'write_file'];
                  const isDesktopCommander = desktopCommanderTools.includes(functionName);
                  const isSearchWeb = functionName === 'search_web';
                  
                  console.log(`[STREAM] Tool type - Desktop Commander: ${isDesktopCommander}, Search Web: ${isSearchWeb}`);
                  
                  if (lastMsg?.role === 'assistant') {
                    // Update loading state based on tool type
                    // Note: tool call arguments may be partial during streaming, so don't parse yet
                    current[current.length - 1] = {
                      role: 'assistant',
                      content: '',
                      isSearching: isSearchWeb,
                      searchQuery: '', // Will be set when status update arrives
                      timestamp: lastMsg.timestamp || new Date()
                    };
                    updateMessages(current);
                  }
                  
                  // Keep loading, don't create message - tool execution happens server-side
                  continue;
                }
                
                // Handle content (the actual response)
                const content = parsed.content || parsed.choices?.[0]?.delta?.content;
                if (content) {
                  console.log(`[STREAM] 📝 Content received (${content.length} chars):`, content.substring(0, 100));
                  // Clear tool status when content starts streaming
                  setToolStatus(null);
                  assistantMessage += content;
                  console.log(`[STREAM] Total assistant message length: ${assistantMessage.length}`);

                  // Update assistant message in real-time
                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];

                  if (lastMsg?.role === 'assistant') {
                    current[current.length - 1] = {
                      role: 'assistant',
                      content: assistantMessage,
                      isSearching: false,
                      timestamp: lastMsg.timestamp || new Date()
                    };
                  } else {
                    current.push({
                      role: 'assistant',
                      content: assistantMessage,
                      isSearching: false,
                      timestamp: new Date()
                    });
                  }
                  updateMessages(current);
                } else {
                  console.log(`[STREAM] Line #${lineCount} - No content in parsed data`);
                }
              } catch (e) {
                console.error(`[STREAM] [ERROR] Parse error on line #${lineCount}:`, e);
                console.error(`[STREAM] Raw data that failed to parse:`, data);
                // Continue, don't close stream
              }
            } else {
              console.log(`[STREAM] Line #${lineCount} - Not a data line:`, line.substring(0, 50));
            }
          }
          
          // Break outer loop if [DONE] was received
          if (streamDone) {
            console.log('[STREAM] Breaking outer loop due to streamDone flag');
            break;
          }
        }
        console.log(`[STREAM] [OK] Stream reading loop completed. Total chunks: ${chunkCount}, Total lines: ${lineCount}`);
      } finally {
        // CRITICAL: Always release reader lock and clear loading state
        console.log('[STREAM] Releasing reader lock...');
        reader.releaseLock();
        console.log('[STREAM] Reader lock released');
      }
    } catch (error) {
      console.error('[STREAM] [ERROR] Chat error:', error);
      console.error('[STREAM] Error type:', typeof error);
      console.error('[STREAM] Error constructor:', error?.constructor?.name);
      console.error('[STREAM] Error instanceof Error:', error instanceof Error);
      console.error('[STREAM] Error stack:', error instanceof Error ? error.stack : 'No stack trace');
      console.error('[STREAM] Error keys:', error ? Object.keys(error) : 'null/undefined');
      console.error('[STREAM] Error JSON:', JSON.stringify(error, null, 2));

      // Determine error message with more detail
      let errorMessage = 'Unknown error';
      if (error instanceof Error) {
        errorMessage = error.message;
      } else if (error && typeof error === 'object') {
        errorMessage = JSON.stringify(error);
      } else if (error) {
        errorMessage = String(error);
      }

      // Clear tool status on error
      setToolStatus(null);
      // Add error message
      const current = [...messagesRef.current];
      const lastMsg = current[current.length - 1];
      if (lastMsg?.role === 'assistant' && lastMsg.content === '') {
        current[current.length - 1] = {
          role: 'assistant',
          content: `Error: ${errorMessage}`,
          timestamp: lastMsg.timestamp || new Date()
        };
      } else {
        current.push({
          role: 'assistant',
          content: `Error: ${errorMessage}`,
          timestamp: new Date()
        });
      }
      updateMessages(current);
    } finally {
      console.log('[STREAM] Setting isStreaming to false');
      setIsStreaming(false);
      // Clear tool status when stream completes
      setToolStatus(null);
      console.log('[STREAM] [OK] Stream handling complete');
    }
  }, [isStreaming]);

  const clearMessages = useCallback(() => {
    updateMessages([]);
    setToolStatus(null);
  }, []);

  const newConversation = useCallback(() => {
    updateMessages([]);
    setToolStatus(null);
    const newConvId = generateConversationId();
    setConversationId(newConvId);
    console.log('[MEMORY] Started new conversation:', newConvId);
  }, []);

  return {
    messages,
    sendMessage,
    isStreaming,
    clearMessages,
    newConversation,
    conversationId,
    toolStatus
  };
};

