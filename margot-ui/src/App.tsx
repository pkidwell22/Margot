import React, { useState, useRef, useEffect, useCallback, useMemo } from 'react';
import { logger } from './utils/logger';
import { useChat } from './hooks/useChat';
import { useConversationStore } from './store/conversationStore';
import { useConversationSearch } from './hooks/useConversationSearch';
import { useFileUpload } from './hooks/useFileUpload';
import { Message } from './types';
import { ChatMessage } from './components/ChatMessage';
import { ChatInput, ControlMode } from './components/ChatInput';
import { useBrowserConnection } from './hooks/useBrowserConnection';
import { EmptyState } from './components/EmptyState';
import { TypingIndicator } from './components/TypingIndicator';
import { Sidebar, SidebarPage } from './components/Sidebar';
import { ScheduledTasksPage } from './components/ScheduledTasksPage';
import { CodePage } from './components/CodePage';
import { CodeSidebar } from './components/CodeSidebar';
import { ConfigurationPage } from './components/ConfigurationPage';
import { ConversationList, ConversationListHandle } from './components/ConversationList';
import { ChatLibraryHeader, ChatLibraryHeaderHandle } from './components/ChatLibraryHeader';
import { EditTitleModal } from './components/EditTitleModal';
import { DeleteConfirmModal } from './components/DeleteConfirmModal';
import { BulkDeleteConfirmModal } from './components/BulkDeleteConfirmModal';
import { ToastContainer } from './components/Toast';
import { useToast } from './contexts/ToastContext';
import { setupKeyboardShortcuts } from './utils/keyboardShortcuts';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { LoadingIndicator } from './components/LoadingIndicator';
import { TraceView } from './components/trace/TraceView';
import { LightResearchProgress } from './components/LightResearchProgress';
import { DeepResearchV2Progress } from './components/DeepResearchV2Progress';
import { useAudioPlayback } from './hooks/useAudioPlayback';
import { useLocalStorage } from './hooks/useLocalStorage';
import { VoiceInputButton } from './components/VoiceInputButton';
import { CODE_PROJECTS } from './components/codeWorkspaceData';
import {
  bulkDeleteConversations as apiBulkDeleteConversations,
  bulkExportConversations as apiBulkExportConversations,
  exportConversation as apiExportConversation,
} from './services/conversationsApi';
import { useContacts } from './hooks/useContacts';
import { ContactsPanel } from './components/ContactsPanel';
import { SkillsPanel } from './components/skills/SkillsPanel';
import { recordingApi, RecordingStopResponse } from './services/recordingApi';
import { FlowPreviewModal } from './components/skills/FlowPreviewModal';

const MAX_BULK_SELECTION = 50;
const USE_REST_RECORDING = String(import.meta.env.VITE_USE_REST_RECORDING ?? 'true').toLowerCase() !== 'false';

const HeaderClock = React.memo(function HeaderClock() {
  const [currentTime, setCurrentTime] = useState(() => new Date());

  useEffect(() => {
    const timer = window.setInterval(() => {
      setCurrentTime(new Date());
    }, 1000);

    return () => window.clearInterval(timer);
  }, []);

  return (
    <div className="header-clock">
      {currentTime.toLocaleTimeString('en-US', {
        hour: 'numeric',
        minute: '2-digit',
        second: '2-digit',
        hour12: true,
      })}
    </div>
  );
});

function App() {
  // Conversations management with Zustand store
  const {
    conversations,
    currentId,
    isSelectMode,
    selectedConversationIds,
    loading: conversationsLoading,
    error: conversationsError,
    loadConversations,
    setSelectMode,
    clearSelection,
    toggleConversationSelection,
    toggleGroupSelection,
    togglePin,
    deleteConversation,
    editTitle,
    setCurrentId,
    hasMore,
    isLoadingMore,
    loadMoreConversations,
    accordionState,
    toggleAccordionSection,
    reorderPinnedConversations,
  } = useConversationStore();

  // Chat hook with conversation update callback
  const handleConversationUpdate = useCallback((conversationId: string) => {
    logger.debug('[APP] Conversation update:', conversationId);
    // Refresh conversation list to show new/updated conversation
    loadConversations(true);
    // Set as current conversation
    setCurrentId(conversationId);
  }, [loadConversations, setCurrentId]);

  const { messages, sendMessage, isStreaming, newConversation, loadConversation, toolStatus, statusInfo, conversationId, lightResearchProgress, deepResearchV2Progress, continueDeepResearchV2, traceEntries } = useChat({
    onConversationUpdate: handleConversationUpdate
  });

  const [inputValue, setInputValue] = useState('');

  // File upload hook
  const {
    attachments,
    uploading,
    uploadFiles,
    removeAttachment,
    clearAttachments,
    getAttachmentsForMessage,
  } = useFileUpload({
    conversationId: conversationId || undefined,
    onUploadError: (error, filename) => {
      showToast('error', `Failed to upload ${filename}: ${error.message}`);
    },
    onValidationError: (errors) => {
      errors.forEach((err) => {
        showToast('error', `${err.file.name}: ${err.error}`);
      });
    },
  });
  const [reasoningEnabled, setReasoningEnabled] = useState(false);
  const [nanoBananaEnabled, setNanoBananaEnabled] = useState(false);
  const [veoEnabled, setVeoEnabled] = useState(false);
  const [sora2Enabled, setSora2Enabled] = useState(false);
  const [deepResearchEnabled, setDeepResearchEnabled] = useState(false);  // Light Research (Part 2)
  const [deepResearchV2Enabled, setDeepResearchV2Enabled] = useState(false);  // Deep Research V2 (Part 3)
  const [controlMode, setControlMode] = useState<ControlMode>('none');  // Computer/Browser control mode

  // Browser connection status (for Browser control mode)
  const { status: browserStatus } = useBrowserConnection(controlMode === 'browser');
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const chatLibraryHeaderRef = useRef<ChatLibraryHeaderHandle>(null);
  const conversationListRef = useRef<ConversationListHandle>(null);
  const [sidebarContentElement, setSidebarContentElement] = useState<HTMLDivElement | null>(null);

  // Toast notifications
  const { showToast } = useToast();

  // Sidebar state with localStorage persistence
  const [sidebarOpen, setSidebarOpen] = useLocalStorage('sidebar-open', true);

  // Modal state
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [bulkDeleteModalOpen, setBulkDeleteModalOpen] = useState(false);
  const [selectedConversationId, setSelectedConversationId] = useState<string | null>(null);

  // Search functionality
  const {
    query: searchQuery,
    setQuery: setSearchQuery,
    results: searchResults,
    isSearching: isSearchingConversations,
    clearSearch,
    hasQuery,
  } = useConversationSearch();

  // Filters state
  const [pinnedOnly, setPinnedOnly] = useState(false);

  const selectedConversations = useMemo(
    () =>
      selectedConversationIds
        .map((conversationId) =>
          conversations.find((conversation) => conversation.id === conversationId)
        )
        .filter((conversation): conversation is (typeof conversations)[number] =>
          Boolean(conversation)
        ),
    [selectedConversationIds, conversations]
  );

  const selectedPinnedCount = useMemo(
    () => selectedConversations.filter((conversation) => conversation.is_pinned).length,
    [selectedConversations]
  );

  const isSelectionOverLimit = selectedConversationIds.length > MAX_BULK_SELECTION;

  useEffect(() => {
    if (!isSelectMode || selectedConversationIds.length === 0) {
      setBulkDeleteModalOpen(false);
    }
  }, [isSelectMode, selectedConversationIds.length]);

  // Ads toggle (persisted in localStorage)
  const [adsEnabled, setAdsEnabled] = useState(() => {
    const saved = localStorage.getItem('margot-ads-enabled');
    return saved !== null ? saved === 'true' : true; // Default to enabled
  });

  const handleAdsToggle = () => {
    setAdsEnabled(prev => {
      const newValue = !prev;
      localStorage.setItem('margot-ads-enabled', String(newValue));
      return newValue;
    });
  };

  // Page navigation
  const [currentPage, setCurrentPage] = useState<SidebarPage>('chat');
  const [selectedCodeSessionId, setSelectedCodeSessionId] = useState(CODE_PROJECTS[0].sessions[0].id);

  // Contacts
  const { contacts, addContact, removeContact, updateContact } = useContacts();
  const [contactsPanelOpen, setContactsPanelOpen] = useState(false);

  // Skills panel
  const [skillsPanelOpen, setSkillsPanelOpen] = useState(false);
  const [teachRecording, setTeachRecording] = useState<{
    active: boolean;
    flowName: string | null;
    conversationId: string | null;
  }>({
    active: false,
    flowName: null,
    conversationId: null,
  });
  const [teachPendingFlow, setTeachPendingFlow] = useState<string | null>(null);
  const [teachEventCount, setTeachEventCount] = useState(0);
  const [flowPreviewOpen, setFlowPreviewOpen] = useState(false);
  const [flowPreviewData, setFlowPreviewData] = useState<RecordingStopResponse | null>(null);
  const [teachStopInFlight, setTeachStopInFlight] = useState(false);

  // Voice features
  const { stopPlayback } = useAudioPlayback();

  const sidebarConversations = useMemo(() => {
    if (hasQuery) {
      return searchResults;
    }

    if (!pinnedOnly) {
      return conversations;
    }

    return conversations.filter((conversation) => conversation.is_pinned);
  }, [hasQuery, searchResults, conversations, pinnedOnly]);

  // Check if currently searching
  const isSearching = messages.some(m => m.isSearching);
  const visibleTraceEntries = useMemo(
    () => traceEntries.filter((entry) => entry.anchorMessageIndex >= 0),
    [traceEntries],
  );

  // Load conversations on mount
  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  // Show error toast when conversation error occurs
  useEffect(() => {
    if (conversationsError) {
      showToast('error', conversationsError.message);
    }
  }, [conversationsError, showToast]);

  // Detect fullscreen mode and add class to body
  useEffect(() => {
    const checkFullscreen = async () => {
      try {
        const window = getCurrentWindow();
        const isFullscreen = await window.isFullscreen();
        document.body.classList.toggle('is-fullscreen', isFullscreen);
      } catch {
        // Fallback for non-Tauri environments
      }
    };

    // Check on mount
    checkFullscreen();

    // Listen for resize which may indicate fullscreen change
    const handleResize = () => {
      checkFullscreen();
    };

    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  const handleScroll = useCallback(() => {
    // Scroll handling for auto-scroll behavior
  }, []);

  const handleSubmit = useCallback(async () => {
    if (inputValue.trim() && !isStreaming && !isSearching) {
      // Stop any playing audio when sending new message
      stopPlayback();

      // Get file attachments to include in message
      const fileAttachments = getAttachmentsForMessage();

      // For Nano Banana image editing: Extract base64 image data from image attachments
      let attachedImageData: string[] | undefined;
      if (nanoBananaEnabled && fileAttachments.length > 0) {
        // Filter for image files only
        const imageAttachments = fileAttachments.filter(f =>
          f.mimeType.startsWith('image/')
        );

        if (imageAttachments.length > 0) {
          // Read image files as base64
          // Note: The textContent field contains base64 data for images (from file processor)
          attachedImageData = imageAttachments
            .filter(f => f.textContent) // Only include those with content
            .map(f => f.textContent as string);

          logger.debug(`[APP] Nano Banana: ${attachedImageData.length} image(s) attached for editing`);
        }
      }

      // Build attachment references for server-side resolution (non-image files when not in Nano Banana mode)
      let attachmentRefs: Array<{ id: string; filename: string; mimeType: string }> | undefined;
      if (fileAttachments.length > 0 && !nanoBananaEnabled) {
        attachmentRefs = fileAttachments.map((f) => ({
          id: f.id,
          filename: f.filename,
          mimeType: f.mimeType,
        }));
        logger.debug(`[APP] Built ${attachmentRefs.length} attachment ref(s) for server-side resolution`);
      }

      let messageContent = inputValue;

      // Inject control mode prefix if active (one-shot mode)
      if (controlMode === 'mac') {
        messageContent = `[MAC CONTROL MODE]\n${messageContent}`;
        logger.debug('[APP] Injecting MAC CONTROL MODE prefix');
      } else if (controlMode === 'browser') {
        messageContent = `[BROWSER CONTROL MODE]\n${messageContent}`;
        logger.debug('[APP] Injecting BROWSER CONTROL MODE prefix');
      }

      sendMessage(messageContent, reasoningEnabled, nanoBananaEnabled, attachedImageData, deepResearchEnabled, veoEnabled, deepResearchV2Enabled, sora2Enabled, attachmentRefs);
      setInputValue('');

      // Clear attachments after sending
      clearAttachments();

      // Reset Nano Banana after sending (one-shot mode)
      if (nanoBananaEnabled) {
        setNanoBananaEnabled(false);
      }

      // Reset Light Research after sending (one-shot mode)
      if (deepResearchEnabled) {
        setDeepResearchEnabled(false);
      }

      // Reset Deep Research V2 after sending (one-shot mode)
      if (deepResearchV2Enabled) {
        setDeepResearchV2Enabled(false);
      }

      // Reset control mode after sending (one-shot mode)
      if (controlMode !== 'none') {
        setControlMode('none');
      }
    }
  }, [inputValue, isStreaming, isSearching, sendMessage, stopPlayback, reasoningEnabled, nanoBananaEnabled, deepResearchEnabled, deepResearchV2Enabled, controlMode, getAttachmentsForMessage, clearAttachments]);

  const handleVoiceTranscript = useCallback((text: string) => {
    setInputValue((prev) => prev + (prev ? ' ' : '') + text);
    inputRef.current?.focus();
  }, []);

  const handlePromptClick = useCallback((prompt: string) => {
    setInputValue(prompt);
    inputRef.current?.focus();
  }, []);

  const handleNewChat = useCallback(() => {
    logger.debug('[NEW_CHAT] Starting new chat...');

    // Clear current conversation (no confirmation needed - history is saved)
    newConversation();
    setSelectMode(false);
    setCurrentId(null); // Deselect in sidebar
    loadConversations(true); // Refresh conversation list
    clearAttachments(); // Clear any pending file attachments

    // Focus input and scroll to top for better UX
    setTimeout(() => {
      inputRef.current?.focus();
      messagesContainerRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
    }, 100);

    logger.debug('[NEW_CHAT] New chat started');
  }, [newConversation, setSelectMode, loadConversations, setCurrentId, clearAttachments]);

  const handleSidebarToggle = useCallback(() => {
    setSidebarOpen((prev) => !prev);
  }, [setSidebarOpen]);

  const handleSelectConversation = useCallback((conversationId: string) => {
    logger.debug('[APP] Selecting conversation:', conversationId);
    // Set current conversation
    setCurrentId(conversationId);
    // Load conversation messages
    loadConversation(conversationId);
  }, [setCurrentId, loadConversation]);

  const handleTeachMargotStart = useCallback(async (skillName: string) => {
    if (isStreaming) {
      return;
    }
    const flowName = (skillName === 'linkedin-apply' || skillName === 'linkedin_apply')
      ? 'easy_apply'
      : skillName;

    if (!USE_REST_RECORDING) {
      handleNewChat();
      setTeachPendingFlow(flowName);
      const message = `[BROWSER CONTROL MODE]\nstart recording ${flowName} --skill ${skillName}`;
      await sendMessage(message);
      return;
    }

    try {
      const result = await recordingApi.start(flowName, skillName);
      if (result.success) {
        setTeachRecording({
          active: true,
          flowName: result.flow_name || flowName,
          conversationId: null, // REST path doesn't need a conversation
        });
        showToast('success', `Teach recording started: ${result.flow_name || flowName}`);
      } else if (result.error === 'recording_already_active') {
        const status = await recordingApi.status().catch(() => null);
        setTeachRecording({
          active: true,
          flowName: status?.flow_name || result.flow_name || flowName,
          conversationId: null,
        });
        showToast(
          'warning',
          `Recording already active${result.active_session ? ` (${result.active_session})` : ''}. Use Stop to continue.`
        );
      } else {
        logger.error('[TEACH] Start recording failed:', result.error, result.message);
        showToast('error', result.message || result.error || 'Failed to start Teach recording');
      }
    } catch (err) {
      logger.error('[TEACH] Start recording error:', err);
      showToast('error', 'Teach recording start failed; falling back to chat mode');
      // Fallback to chat-message path
      handleNewChat();
      setTeachPendingFlow(flowName);
      const message = `[BROWSER CONTROL MODE]\nstart recording ${flowName} --skill ${skillName}`;
      sendMessage(message);
    }
  }, [isStreaming, handleNewChat, sendMessage, showToast]);

  const handleTeachMargotStop = useCallback(async () => {
    if (!teachRecording.active || teachStopInFlight) {
      return;
    }

    if (!USE_REST_RECORDING) {
      if (teachRecording.conversationId) {
        if (currentId !== teachRecording.conversationId) {
          setCurrentId(teachRecording.conversationId);
          await loadConversation(teachRecording.conversationId);
        }
        await sendMessage('[BROWSER CONTROL MODE]\nstop recording');
      } else {
        logger.warn('[TEACH] Stop requested without recording conversation in fallback mode');
      }
      setTeachRecording((prev) => ({ ...prev, active: false }));
      return;
    }

    let shouldDeactivate = false;
    setTeachStopInFlight(true);
    try {
      const result = await recordingApi.stop();
      if (result.success && result.steps && result.steps.length > 0) {
        // Show preview modal for user to review/edit before saving
        setFlowPreviewData(result);
        setFlowPreviewOpen(true);
        shouldDeactivate = true;
      } else if (result.success) {
        logger.warn('[TEACH] No steps recorded');
        const detail = typeof result.raw_event_count === 'number' ? ` (${result.raw_event_count} raw events)` : '';
        showToast('warning', `Recording stopped, but no steps were captured${detail}`);
        shouldDeactivate = true;
      } else if (result.error === 'no_events_captured') {
        showToast('warning', result.message || 'No events were captured in this recording run');
        shouldDeactivate = true;
      } else if (result.error === 'not_active' || result.error === 'no_active_recording') {
        const cancelResult = await recordingApi.cancel().catch(() => ({ success: false }));
        if (cancelResult.success) {
          showToast('info', 'Cleared stale Teach recording session');
          shouldDeactivate = true;
        } else {
          showToast('error', 'Teach recording session was stale and could not be cleared automatically');
        }
      } else {
        logger.error('[TEACH] Stop recording failed:', result.error);
        showToast('error', result.message || result.error || 'Failed to stop Teach recording');
      }
    } catch (err) {
      logger.error('[TEACH] Stop recording error:', err);
      // Fallback to chat-message path
      if (teachRecording.conversationId) {
        if (currentId !== teachRecording.conversationId) {
          setCurrentId(teachRecording.conversationId);
          await loadConversation(teachRecording.conversationId);
        }
        await sendMessage('[BROWSER CONTROL MODE]\nstop recording');
        shouldDeactivate = true;
      }
    } finally {
      setTeachStopInFlight(false);
    }

    if (shouldDeactivate) {
      setTeachRecording((prev) => ({ ...prev, active: false }));
    }
  }, [teachRecording, teachStopInFlight, currentId, setCurrentId, loadConversation, sendMessage, showToast]);

  // Restore active Teach session across UI refreshes.
  useEffect(() => {
    if (!USE_REST_RECORDING) {
      return;
    }
    let cancelled = false;

    const restore = async () => {
      try {
        const status = await recordingApi.status();
        if (cancelled || !status.active) {
          return;
        }
        setTeachRecording({
          active: true,
          flowName: status.flow_name || null,
          conversationId: null,
        });
        setTeachEventCount(status.event_count || 0);
      } catch {
        // Ignore status restore errors
      }
    };

    restore();
    return () => {
      cancelled = true;
    };
  }, []);

  const handleFlowPreviewSaved = useCallback((flowName: string, version: number) => {
    logger.debug(`[TEACH] Flow saved: ${flowName} v${version}`);
    setFlowPreviewOpen(false);
    setFlowPreviewData(null);
  }, []);

  const handleFlowPreviewDiscard = useCallback(() => {
    setFlowPreviewOpen(false);
    setFlowPreviewData(null);
  }, []);

  useEffect(() => {
    if (conversationId && teachPendingFlow) {
      setTeachRecording({
        active: true,
        flowName: teachPendingFlow,
        conversationId
      });
      setTeachPendingFlow(null);
    }
  }, [conversationId, teachPendingFlow]);

  // Poll recording status every 2s for live event count
  useEffect(() => {
    if (!teachRecording.active) {
      setTeachEventCount(0);
      return;
    }
    const poll = async () => {
      try {
        const status = await recordingApi.status();
        if (status.active) {
          setTeachEventCount(status.event_count || 0);
        } else {
          setTeachEventCount(0);
          setTeachRecording((prev) =>
            prev.active ? { ...prev, active: false, flowName: null } : prev
          );
        }
      } catch {
        // Silently ignore polling errors
      }
    };
    poll();
    const interval = window.setInterval(poll, 2000);
    return () => window.clearInterval(interval);
  }, [teachRecording.active]);

  const handleEditTitle = useCallback((conversationId: string) => {
    setSelectedConversationId(conversationId);
    setEditModalOpen(true);
  }, []);

  const handleEditSave = useCallback(async (newTitle: string) => {
    if (selectedConversationId) {
      try {
        await editTitle(selectedConversationId, newTitle);
        showToast('success', 'Title updated');
      } catch {
        // Error toast already shown by useEffect
      }
    }
  }, [selectedConversationId, editTitle, showToast]);

  const handleDeleteClick = useCallback((conversationId: string) => {
    setSelectedConversationId(conversationId);
    setDeleteModalOpen(true);
  }, []);

  const handleDeleteConfirm = useCallback(async () => {
    if (selectedConversationId) {
      try {
        await deleteConversation(selectedConversationId);
        showToast('success', 'Conversation deleted');
        setDeleteModalOpen(false);
      } catch {
        // Error toast already shown by useEffect
      }
    }
  }, [selectedConversationId, deleteConversation, showToast]);

  const handleTogglePin = useCallback(async (conversationId: string) => {
    const conversation = conversations.find((c) => c.id === conversationId);
    if (!conversation) return;

    const wasPinned = conversation.is_pinned;

    try {
      await togglePin(conversationId);
      showToast('success', wasPinned ? 'Conversation unpinned' : 'Conversation pinned');
    } catch {
      // Error toast already shown by useEffect
    }
  }, [togglePin, conversations, showToast]);

  const handleToggleSelectMode = useCallback(() => {
    setSelectMode(!isSelectMode);
  }, [isSelectMode, setSelectMode]);

  const handleToggleConversationSelection = useCallback(
    (id: string, orderedConversationIds: string[], options?: { shiftKey?: boolean }) => {
      toggleConversationSelection(id, orderedConversationIds, options);
    },
    [toggleConversationSelection]
  );

  const handleToggleSelectGroup = useCallback(
    (ids: string[]) => {
      toggleGroupSelection(ids);
    },
    [toggleGroupSelection]
  );

  const handleReorderPinned = useCallback(async (orderedIds: string[]) => {
    try {
      await reorderPinnedConversations(orderedIds);
      showToast('success', 'Pinned order updated');
    } catch {
      // Error toast already shown by useEffect
    }
  }, [reorderPinnedConversations, showToast]);

  const handleExportClick = useCallback(async (conversationId: string) => {
    try {
      setSelectedConversationId(conversationId);
      // For now, export as JSON by default. Could add a menu for format selection.
      await apiExportConversation(conversationId, 'json');
      showToast('success', 'Conversation exported as JSON');
    } catch {
      showToast('error', 'Failed to export conversation');
    }
  }, [showToast]);

  const handleBulkExportSelected = useCallback(async () => {
    if (selectedConversationIds.length === 0) {
      return;
    }

    if (isSelectionOverLimit) {
      showToast('error', `Select at most ${MAX_BULK_SELECTION} conversations at a time`);
      return;
    }

    try {
      await apiBulkExportConversations(selectedConversationIds, 'json');
      showToast(
        'success',
        `Exported ${selectedConversationIds.length} ${selectedConversationIds.length === 1 ? 'conversation' : 'conversations'}`
      );
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to export selected conversations';
      showToast('error', message);
    }
  }, [selectedConversationIds, isSelectionOverLimit, showToast]);

  const handleBulkDeleteClick = useCallback(() => {
    if (selectedConversationIds.length === 0) {
      return;
    }

    if (isSelectionOverLimit) {
      showToast('error', `Select at most ${MAX_BULK_SELECTION} conversations at a time`);
      return;
    }

    if (selectedPinnedCount > 0) {
      showToast(
        'warning',
        `Unpin ${selectedPinnedCount} selected ${selectedPinnedCount === 1 ? 'conversation' : 'conversations'} before bulk delete`
      );
      return;
    }

    setBulkDeleteModalOpen(true);
  }, [selectedConversationIds.length, isSelectionOverLimit, selectedPinnedCount, showToast]);

  const handleBulkDeleteConfirm = useCallback(async () => {
    const idsToDelete = [...selectedConversationIds];
    if (idsToDelete.length === 0) {
      setBulkDeleteModalOpen(false);
      return;
    }

    try {
      const result = await apiBulkDeleteConversations(idsToDelete);

      if (currentId && result.deleted_ids.includes(currentId)) {
        setCurrentId(null);
      }

      clearSelection();
      setBulkDeleteModalOpen(false);
      await loadConversations(true);

      showToast(
        'success',
        `Deleted ${result.deleted_count} ${result.deleted_count === 1 ? 'conversation' : 'conversations'}`
      );
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to delete selected conversations';
      showToast('error', message);
    }
  }, [selectedConversationIds, currentId, setCurrentId, clearSelection, loadConversations, showToast]);

  const handleFocusSearch = useCallback(() => {
    if (currentPage !== 'chat') {
      return;
    }

    // Open sidebar if closed
    if (!sidebarOpen) {
      setSidebarOpen(true);
    }

    chatLibraryHeaderRef.current?.openSearch();
  }, [currentPage, sidebarOpen, setSidebarOpen]);

  const handleClearSearch = useCallback(() => {
    if (currentPage !== 'chat') {
      return;
    }

    const wasSearchOpen = chatLibraryHeaderRef.current?.closeSearch?.() ?? false;

    if (hasQuery || wasSearchOpen) {
      clearSearch();

      window.setTimeout(() => {
        conversationListRef.current?.focusActiveEntry();
      }, 50);
    }
  }, [currentPage, hasQuery, clearSearch]);

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  useEffect(() => {
    const container = messagesContainerRef.current;
    if (container) {
      container.addEventListener('scroll', handleScroll);
      return () => container.removeEventListener('scroll', handleScroll);
    }
  }, [handleScroll]);

  // Setup keyboard shortcuts
  useEffect(() => {
    const cleanup = setupKeyboardShortcuts({
      onClear: handleNewChat,
      onNewChat: handleNewChat,
      onFocusInput: () => {
        inputRef.current?.focus();
      },
      onToggleSidebar: handleSidebarToggle,
      onFocusSearch: handleFocusSearch,
      onClearSearch: handleClearSearch,
    });
    return cleanup;
  }, [handleNewChat, handleSidebarToggle, handleFocusSearch, handleClearSearch]);

  // Set title bar style on macOS
  useEffect(() => {
    const setTitleBarStyle = async () => {
      try {
        const appWindow = getCurrentWindow();
        await appWindow.setTitleBarStyle('overlay');
      } catch (error) {
        // Ignore errors (e.g., on non-macOS platforms)
        logger.debug('Could not set title bar style:', error);
      }
    };
    setTitleBarStyle();
  }, []);

  return (
    <>
      {/* Window Drag Bar - Fixed at top for moving the window */}
      <div
        className="window-drag-bar"
        data-tauri-drag-region
        onMouseDown={() => getCurrentWindow().startDragging()}
      />

      {/* Sidebar */}
      <Sidebar
        isOpen={sidebarOpen}
        onToggle={handleSidebarToggle}
        onContentElement={setSidebarContentElement}
      >
        {currentPage === 'chat' && isSelectMode && (
          <div className="conversation-select-toolbar" role="status" aria-live="polite">
            <div className="conversation-select-status">
              <span className="conversation-select-count">
                {selectedConversationIds.length} selected
              </span>
              {isSelectionOverLimit && (
                <span className="conversation-select-warning">
                  Max {MAX_BULK_SELECTION} per action
                </span>
              )}
              {!isSelectionOverLimit && selectedPinnedCount > 0 && (
                <span className="conversation-select-warning">
                  Unpin {selectedPinnedCount} to bulk delete
                </span>
              )}
            </div>
            <div className="conversation-select-actions">
              <button
                type="button"
                className="conversation-select-action"
                onClick={handleBulkExportSelected}
                disabled={selectedConversationIds.length === 0 || isSelectionOverLimit}
              >
                Export Selected
              </button>
              <button
                type="button"
                className="conversation-select-action conversation-select-action-danger"
                onClick={handleBulkDeleteClick}
                disabled={
                  selectedConversationIds.length === 0 ||
                  isSelectionOverLimit ||
                  selectedPinnedCount > 0
                }
              >
                Delete Selected
              </button>
              <button
                type="button"
                className="conversation-select-action"
                onClick={clearSelection}
                disabled={selectedConversationIds.length === 0}
              >
                Clear All
              </button>
              <button
                type="button"
                className="conversation-select-action"
                onClick={() => {
                  setBulkDeleteModalOpen(false);
                  setSelectMode(false);
                }}
              >
                Done
              </button>
            </div>
          </div>
        )}

        {/* Conversation List - show search results if searching, otherwise show all */}
        {currentPage === 'code' ? (
          <CodeSidebar
            currentPage={currentPage}
            onPageChange={setCurrentPage}
            projects={CODE_PROJECTS}
            selectedSessionId={selectedCodeSessionId}
            onSelectSession={setSelectedCodeSessionId}
          />
        ) : (
          <ConversationList
            navSlot={
              <div className="sidebar-nav">
                <button
                  className={`sidebar-nav-item ${currentPage === 'chat' ? 'active' : ''}`}
                  onClick={() => setCurrentPage('chat')}
                >
                  <span>Chat</span>
                </button>
                <button
                  className={`sidebar-nav-item ${currentPage === 'code' ? 'active' : ''}`}
                  onClick={() => setCurrentPage('code')}
                >
                  <span>Code</span>
                </button>
                <button
                  className={`sidebar-nav-item ${currentPage === 'tasks' ? 'active' : ''}`}
                  onClick={() => setCurrentPage('tasks')}
                >
                  <span>Scheduled Tasks</span>
                </button>
                <button
                  className={`sidebar-nav-item ${currentPage === 'configuration' ? 'active' : ''}`}
                  onClick={() => setCurrentPage('configuration')}
                >
                  <span>Configuration</span>
                </button>
              </div>
            }
            headerSlot={
              <ChatLibraryHeader
                ref={chatLibraryHeaderRef}
                query={searchQuery}
                onSearch={setSearchQuery}
                isSearching={isSearchingConversations}
                pinnedOnly={pinnedOnly}
                onPinnedToggle={() => setPinnedOnly(!pinnedOnly)}
                isSelectMode={isSelectMode}
                onSelectModeToggle={handleToggleSelectMode}
                onScheduledTasks={() => setCurrentPage('tasks')}
                onContacts={() => setContactsPanelOpen(true)}
                onSkills={() => setSkillsPanelOpen(true)}
                onTeachMargotStart={handleTeachMargotStart}
                adsEnabled={adsEnabled}
                onAdsToggle={handleAdsToggle}
              />
            }
            ref={conversationListRef}
            conversations={sidebarConversations}
            currentId={currentId}
            isSelectMode={isSelectMode}
            selectedConversationIds={selectedConversationIds}
            onSelect={handleSelectConversation}
            onToggleSelectConversation={handleToggleConversationSelection}
            onToggleSelectGroup={handleToggleSelectGroup}
            onDelete={handleDeleteClick}
            onPin={handleTogglePin}
            onEdit={handleEditTitle}
            onExport={handleExportClick}
            recordingConversationId={teachRecording.active ? teachRecording.conversationId : null}
            loading={hasQuery ? isSearchingConversations : conversationsLoading}
            error={conversationsError}
            onRetry={() => loadConversations(true)}
            isSearching={hasQuery}
            hasMore={hasQuery || pinnedOnly ? false : hasMore}
            isLoadingMore={isLoadingMore}
            onLoadMore={loadMoreConversations}
            accordionState={accordionState}
            onToggleAccordion={toggleAccordionSection}
            onReorderPinned={handleReorderPinned}
            scrollParent={sidebarContentElement}
          />
        )}
      </Sidebar>

      {/* Fixed Title Bar Controls - next to traffic lights */}
      <div className={`titlebar-controls ${sidebarOpen ? 'sidebar-open' : ''}`}>
        <button
          className="sidebar-toggle-button-header"
          onClick={handleSidebarToggle}
          title={`${sidebarOpen ? 'Close' : 'Open'} sidebar (Cmd+B)`}
          aria-label={`${sidebarOpen ? 'Close' : 'Open'} sidebar`}
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 20 20"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
          >
            <path
              d="M3 5h14M3 10h14M3 15h14"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </button>
        <span className="titlebar-title">Mountain Meadow Systems</span>
      </div>

      {/* Main App Container */}
      <div className={`flex flex-col h-screen app-container ${sidebarOpen ? 'app-with-sidebar' : 'app-without-sidebar'}`} style={{ fontFamily: 'inherit' }}>

        {currentPage === 'tasks' && <ScheduledTasksPage />}

        {currentPage === 'code' && <CodePage selectedSessionId={selectedCodeSessionId} />}

        {currentPage === 'configuration' && <ConfigurationPage />}

        {currentPage === 'chat' && <>
        {/* Header - just for new chat button */}
        <div className="chat-header">
          <div className="chat-header-left"></div>
          <div className="chat-header-actions">
            {/* New Chat Button */}
            <button
              className="header-new-chat"
              onClick={handleNewChat}
              title="New Chat (Cmd+N)"
              aria-label="New Chat"
            >
              New Chat
            </button>
            {/* Digital Clock */}
            <HeaderClock />

          </div>
        </div>

      {/* Messages Container */}
      <div 
        ref={messagesContainerRef}
        className="flex-1 overflow-y-auto px-6 py-4 messages-container"
        style={{ scrollBehavior: 'smooth' }}
      >
        {messages.length === 0 ? (
          <EmptyState onPromptClick={handlePromptClick} />
        ) : (
          <>
            {messages.map((message: Message, index: number) => {
              // Check if we should show research dashboard after this message
              // Show after the second-to-last message if it's a user message and research is active
              const isSecondToLast = index === messages.length - 2;
              const isLastUserMessage = message.role === 'user' &&
                (index === messages.length - 1 || (isSecondToLast && messages[messages.length - 1]?.role === 'assistant'));
              const showLightResearchAfter = lightResearchProgress.isActive && isLastUserMessage;

              // For Deep Research V2, show after the message that triggered the research (persists across follow-ups)
              // Fall back to last user message if no trigger index set (for backwards compatibility with saved progress)
              const hasTriggerIndex = deepResearchV2Progress.triggerMessageIndex != null; // handles both null and undefined
              const showDeepResearchV2After = deepResearchV2Progress.isActive && (
                hasTriggerIndex
                  ? index === deepResearchV2Progress.triggerMessageIndex
                  : isLastUserMessage
              );

                return (
                  <React.Fragment key={index}>
                    <ChatMessage message={message} index={index} />
                    {visibleTraceEntries
                      .filter((entry) => entry.anchorMessageIndex === index)
                      .map((entry) => (
                        <div key={entry.traceId} className="trace-inline-container">
                          <TraceView
                            trace={entry.trace}
                            compact={entry.trace.status === 'complete'}
                          />
                        </div>
                      ))}
                    {showLightResearchAfter && (
                      <LightResearchProgress progress={lightResearchProgress} />
                    )}
                    {showDeepResearchV2After && (
                      <DeepResearchV2Progress
                        progress={deepResearchV2Progress}
                        onContinueResearch={continueDeepResearchV2}
                      />
                    )}
                </React.Fragment>
              );
            })}
            {/* Typing Indicator - shows when waiting for initial response (but not during research) */}
            {isStreaming && !messages[messages.length - 1]?.content && !toolStatus && !statusInfo &&
             !deepResearchV2Progress.isActive && !lightResearchProgress.isActive && (
              <div className="flex justify-start">
                <div className="message message-assistant">
                  <TypingIndicator />
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </>
        )}
      </div>

      {/* Keep SSE status visible until assistant content starts streaming */}
      {isStreaming && statusInfo && (
        <div className="sse-status-container">
          <LoadingIndicator
            status={statusInfo.status}
            detail={statusInfo.detail}
          />
        </div>
      )}

      {teachRecording.active && (
        <div className="teach-recording-banner">
          <span className="teach-recording-dot" />
          <span className="teach-recording-text">
            Recording: {teachRecording.flowName}
            {teachEventCount > 0 && ` (${teachEventCount} events)`}
          </span>
          <button className="teach-recording-stop" onClick={handleTeachMargotStop} disabled={teachStopInFlight}>
            {teachStopInFlight ? 'Stopping...' : 'Stop'}
          </button>
        </div>
      )}

      {/* Input Container */}
      <div className="input-container">
        <ChatInput
          value={inputValue}
          onChange={setInputValue}
          onSubmit={handleSubmit}
          disabled={isSearching || uploading}
          placeholder={
            controlMode === 'mac'
              ? 'Tell me what to do on your Mac...'
              : controlMode === 'browser'
                ? 'Tell me what to do in Chrome...'
                : isSearching
                  ? 'Searching...'
                  : uploading
                    ? 'Uploading files...'
                    : 'The work is mysterious and important...'
          }
          inputRef={inputRef}
          voiceButton={
            <VoiceInputButton
              onTranscript={handleVoiceTranscript}
              disabled={isStreaming || isSearching}
            />
          }
          reasoningEnabled={reasoningEnabled}
          onReasoningToggle={() => setReasoningEnabled(!reasoningEnabled)}
          nanoBananaEnabled={nanoBananaEnabled}
          onNanoBananaToggle={() => setNanoBananaEnabled(!nanoBananaEnabled)}
          veoEnabled={veoEnabled}
          onVeoToggle={() => setVeoEnabled(!veoEnabled)}
          sora2Enabled={sora2Enabled}
          onSora2Toggle={() => setSora2Enabled(!sora2Enabled)}
          deepResearchEnabled={deepResearchEnabled}
          onDeepResearchToggle={() => setDeepResearchEnabled(!deepResearchEnabled)}
          deepResearchV2Active={deepResearchV2Enabled}
          onDeepResearchV2Toggle={() => setDeepResearchV2Enabled(!deepResearchV2Enabled)}
          onFilesSelected={uploadFiles}
          attachments={attachments}
          onRemoveAttachment={removeAttachment}
          contacts={contacts}
          adsEnabled={adsEnabled}
          controlMode={controlMode}
          onControlModeChange={setControlMode}
          browserConnected={browserStatus.connected}
        />
      </div>
      </>}
      </div>

      {/* Modals */}
      {selectedConversationId && (
        <>
          <EditTitleModal
            isOpen={editModalOpen}
            currentTitle={conversations.find((c) => c.id === selectedConversationId)?.title || ''}
            onSave={handleEditSave}
            onClose={() => setEditModalOpen(false)}
          />
          <DeleteConfirmModal
            isOpen={deleteModalOpen}
            conversationTitle={conversations.find((c) => c.id === selectedConversationId)?.title || ''}
            onConfirm={handleDeleteConfirm}
            onCancel={() => setDeleteModalOpen(false)}
          />
        </>
      )}

      <BulkDeleteConfirmModal
        isOpen={bulkDeleteModalOpen}
        selectedCount={selectedConversationIds.length}
        onConfirm={handleBulkDeleteConfirm}
        onCancel={() => setBulkDeleteModalOpen(false)}
      />

      {/* Flow Preview Modal */}
      <FlowPreviewModal
        isOpen={flowPreviewOpen}
        stopResult={flowPreviewData}
        onSaved={handleFlowPreviewSaved}
        onDiscard={handleFlowPreviewDiscard}
      />

      {/* Contacts Panel */}
      <ContactsPanel
        isOpen={contactsPanelOpen}
        onClose={() => setContactsPanelOpen(false)}
        contacts={contacts}
        onAddContact={addContact}
        onRemoveContact={removeContact}
        onUpdateContact={updateContact}
      />

      {/* Skills Panel */}
      {skillsPanelOpen && (
        <div className="contacts-panel-overlay" onClick={() => setSkillsPanelOpen(false)}>
          <div
            className="contacts-panel"
            style={{ width: '600px', maxHeight: '85vh' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="contacts-panel-header">
              <h3>Agent Skills</h3>
              <button className="contacts-panel-close" onClick={() => setSkillsPanelOpen(false)}>
                <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                  <path d="M12 4L4 12M4 4L12 12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                </svg>
              </button>
            </div>
            <div style={{ flex: 1, overflow: 'auto' }}>
              <SkillsPanel onSkillsChange={() => {}} />
            </div>
          </div>
        </div>
      )}

      {/* Toast Notifications */}
      <ToastContainer />
    </>
  );
}

export default App;
