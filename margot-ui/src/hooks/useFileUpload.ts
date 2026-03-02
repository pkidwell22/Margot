import { useState, useCallback } from 'react';
import { FileAttachment, FileUploadResponse } from '../types';
import {
  uploadFile,
  deleteFile,
  validateFiles,
  FileValidationError,
} from '../services/fileUploadApi';
import { logger } from '../utils/logger';

export interface UseFileUploadOptions {
  conversationId?: string;
  onUploadComplete?: (file: FileAttachment) => void;
  onUploadError?: (error: Error, filename: string) => void;
  onValidationError?: (errors: FileValidationError[]) => void;
}

export interface UseFileUploadReturn {
  attachments: FileAttachment[];
  uploading: boolean;
  uploadFiles: (files: FileList | File[]) => Promise<void>;
  removeAttachment: (id: string) => Promise<void>;
  clearAttachments: () => void;
  getAttachmentsForMessage: () => FileAttachment[];
}

/**
 * Hook for managing file uploads in chat
 */
export function useFileUpload(options: UseFileUploadOptions = {}): UseFileUploadReturn {
  const {
    conversationId,
    onUploadComplete,
    onUploadError,
    onValidationError,
  } = options;

  const [attachments, setAttachments] = useState<FileAttachment[]>([]);
  const [uploading, setUploading] = useState(false);

  /**
   * Convert API response to FileAttachment
   */
  const responseToAttachment = (response: FileUploadResponse): FileAttachment => ({
    id: response.id,
    filename: response.filename,
    mimeType: response.mime_type,
    fileSizeBytes: response.file_size_bytes,
    previewText: response.preview_text,
    textContent: response.text_content,
    status: 'ready',
  });

  /**
   * Upload files with validation
   */
  const uploadFilesHandler = useCallback(async (files: FileList | File[]) => {
    const fileArray = Array.from(files);
    if (fileArray.length === 0) return;

    // Validate files
    const { valid, invalid } = validateFiles(fileArray);

    // Report validation errors
    if (invalid.length > 0) {
      onValidationError?.(invalid);
    }

    if (valid.length === 0) return;

    setUploading(true);

    // Add placeholder attachments for uploading files
    const placeholders: FileAttachment[] = valid.map((file, index) => ({
      id: `uploading-${Date.now()}-${index}`,
      filename: file.name,
      mimeType: file.type || 'application/octet-stream',
      fileSizeBytes: file.size,
      status: 'uploading' as const,
    }));

    setAttachments(prev => [...prev, ...placeholders]);

    // Upload each file
    for (let i = 0; i < valid.length; i++) {
      const file = valid[i];
      const placeholder = placeholders[i];

      try {
        const response = await uploadFile(file, conversationId);
        const attachment = responseToAttachment(response);

        // Replace placeholder with actual attachment
        setAttachments(prev =>
          prev.map(a => (a.id === placeholder.id ? attachment : a))
        );

        onUploadComplete?.(attachment);
      } catch (error) {
        // Update placeholder to error state
        setAttachments(prev =>
          prev.map(a =>
            a.id === placeholder.id
              ? { ...a, status: 'error' as const, errorMessage: (error as Error).message }
              : a
          )
        );

        onUploadError?.(error as Error, file.name);
      }
    }

    setUploading(false);
  }, [conversationId, onUploadComplete, onUploadError, onValidationError]);

  /**
   * Remove an attachment
   */
  const removeAttachment = useCallback(async (id: string) => {
    const attachment = attachments.find(a => a.id === id);
    if (!attachment) return;

    // Remove from local state immediately
    setAttachments(prev => prev.filter(a => a.id !== id));

    // If it was successfully uploaded, delete from server
    if (attachment.status === 'ready' && !id.startsWith('uploading-')) {
      try {
        await deleteFile(id);
      } catch (error) {
        logger.error('Failed to delete file from server:', error);
        // File already removed from UI, don't add it back
      }
    }
  }, [attachments]);

  /**
   * Clear all attachments
   */
  const clearAttachments = useCallback(() => {
    // Delete all uploaded files from server
    const uploadedFiles = attachments.filter(
      a => a.status === 'ready' && !a.id.startsWith('uploading-')
    );

    uploadedFiles.forEach(async (attachment) => {
      try {
        await deleteFile(attachment.id);
      } catch (error) {
        logger.error('Failed to delete file:', error);
      }
    });

    setAttachments([]);
  }, [attachments]);

  /**
   * Get ready attachments for including in a message
   */
  const getAttachmentsForMessage = useCallback((): FileAttachment[] => {
    return attachments.filter(a => a.status === 'ready');
  }, [attachments]);

  return {
    attachments,
    uploading,
    uploadFiles: uploadFilesHandler,
    removeAttachment,
    clearAttachments,
    getAttachmentsForMessage,
  };
}
