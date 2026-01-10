import { FileAttachment } from '../types';
import { formatFileSize } from '../services/fileUploadApi';

interface FileAttachmentCardProps {
  file: FileAttachment;
  onRemove?: (id: string) => void;
  showRemove?: boolean;
}

// Truncate filename to max length
const truncateFilename = (filename: string, maxLength: number = 20): string => {
  if (filename.length <= maxLength) return filename;
  const ext = filename.lastIndexOf('.') > 0 ? filename.slice(filename.lastIndexOf('.')) : '';
  const nameWithoutExt = filename.slice(0, filename.length - ext.length);
  const truncatedName = nameWithoutExt.slice(0, maxLength - ext.length - 3) + '...';
  return truncatedName + ext;
};

export const FileAttachmentCard = ({
  file,
  onRemove,
  showRemove = true,
}: FileAttachmentCardProps) => {
  const isUploading = file.status === 'uploading';

  return (
    <span className={`file-attachment-inline ${isUploading ? 'uploading' : ''}`}>
      <span className="file-attachment-text" title={file.filename}>
        {truncateFilename(file.filename)} ({formatFileSize(file.fileSizeBytes)})
      </span>
      {isUploading && <span className="file-uploading-text">...</span>}
      {file.status === 'error' && (
        <span className="file-error-inline" title={file.errorMessage}>!</span>
      )}
      {showRemove && onRemove && !isUploading && (
        <button
          onClick={() => onRemove(file.id)}
          className="file-remove-inline"
          aria-label="Remove file"
          type="button"
        >
          x
        </button>
      )}
    </span>
  );
};
