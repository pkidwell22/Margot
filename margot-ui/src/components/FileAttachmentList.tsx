import { FileAttachment } from '../types';
import { FileAttachmentCard } from './FileAttachmentCard';

interface FileAttachmentListProps {
  files: FileAttachment[];
  onRemove?: (id: string) => void;
  showRemove?: boolean;
}

export const FileAttachmentList = ({
  files,
  onRemove,
  showRemove = true,
}: FileAttachmentListProps) => {
  if (files.length === 0) {
    return null;
  }

  return (
    <div className="file-attachment-list">
      {files.map((file) => (
        <FileAttachmentCard
          key={file.id}
          file={file}
          onRemove={onRemove}
          showRemove={showRemove}
        />
      ))}
    </div>
  );
};
