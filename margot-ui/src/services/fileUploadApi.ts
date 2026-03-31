import { FileUploadResponse } from '../types';
import { getUserId } from '../utils/userManager';
import { API_URL } from '../config/api';

const API_BASE_URL = API_URL;

// File validation constants
export const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10MB
export const MAX_FILES_PER_MESSAGE = 5;

export const ALLOWED_FILE_TYPES = [
  'text/plain',
  'text/markdown',
  'text/x-markdown',
  'application/json',
  'text/csv',
  'text/javascript',
  'application/javascript',
  'text/x-python',
  'application/x-python-code',
  'text/x-typescript',
  'application/pdf',
  'image/png',
  'image/jpeg',
  'image/gif',
  'image/webp',
  'application/zip',
  'application/x-zip-compressed',
];

export const ALLOWED_EXTENSIONS = [
  '.txt', '.md', '.json', '.csv',
  '.py', '.js', '.ts', '.tsx', '.jsx',
  '.pdf', '.png', '.jpg', '.jpeg', '.gif', '.webp',
  '.zip'
];

export interface FileValidationError {
  file: File;
  error: string;
}

/**
 * Format file size for display
 */
export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/**
 * Get file icon based on MIME type
 */
export function getFileIcon(_mimeType: string): string {
  // Return empty string - no icons
  return '';
}

/**
 * Check if file extension is allowed
 */
function getFileExtension(filename: string): string {
  const lastDot = filename.lastIndexOf('.');
  if (lastDot === -1) return '';
  return filename.substring(lastDot).toLowerCase();
}

/**
 * Validate files before upload
 */
export function validateFiles(files: File[]): {
  valid: File[];
  invalid: FileValidationError[];
} {
  const valid: File[] = [];
  const invalid: FileValidationError[] = [];

  for (const file of files) {
    // Check file size
    if (file.size > MAX_FILE_SIZE) {
      invalid.push({
        file,
        error: `File too large (max ${formatFileSize(MAX_FILE_SIZE)})`
      });
      continue;
    }

    // Check file extension
    const ext = getFileExtension(file.name);
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      invalid.push({
        file,
        error: `File type not allowed: ${ext || 'unknown'}`
      });
      continue;
    }

    valid.push(file);
  }

  // Check total count
  if (valid.length > MAX_FILES_PER_MESSAGE) {
    const excess = valid.splice(MAX_FILES_PER_MESSAGE);
    excess.forEach(file => {
      invalid.push({
        file,
        error: `Maximum ${MAX_FILES_PER_MESSAGE} files per message`
      });
    });
  }

  return { valid, invalid };
}

/**
 * Upload a single file
 */
export async function uploadFile(
  file: File,
  conversationId?: string
): Promise<FileUploadResponse> {
  const userId = getUserId();
  const formData = new FormData();
  formData.append('file', file);

  const params = new URLSearchParams({
    user_id: userId,
  });

  if (conversationId) {
    params.append('conversation_id', conversationId);
  }

  const response = await fetch(`${API_BASE_URL}/files/upload?${params}`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(error.detail || 'Upload failed');
  }

  return response.json();
}

/**
 * Upload multiple files
 */
export async function uploadFiles(
  files: File[],
  conversationId?: string
): Promise<FileUploadResponse[]> {
  const userId = getUserId();
  const formData = new FormData();

  for (const file of files) {
    formData.append('files', file);
  }

  const params = new URLSearchParams({
    user_id: userId,
  });

  if (conversationId) {
    params.append('conversation_id', conversationId);
  }

  const response = await fetch(`${API_BASE_URL}/files/upload/batch?${params}`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(error.detail || error.message || 'Upload failed');
  }

  return response.json();
}

/**
 * Delete a file
 */
export async function deleteFile(fileId: string): Promise<void> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/files/${fileId}?${params}`, {
    method: 'DELETE',
  });

  if (!response.ok) {
    throw new Error('Delete failed');
  }
}

/**
 * List files for a conversation
 */
export async function listFiles(conversationId?: string): Promise<FileUploadResponse[]> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  if (conversationId) {
    params.append('conversation_id', conversationId);
  }

  const response = await fetch(`${API_BASE_URL}/files?${params}`);

  if (!response.ok) {
    throw new Error('Failed to list files');
  }

  const data = await response.json();
  return data.files;
}
