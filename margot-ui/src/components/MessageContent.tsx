interface MessageContentProps {
  content: string;
}

export const MessageContent = ({ content }: MessageContentProps) => {
  // Regex to detect URLs (http://, https://)
  const urlRegex = /(https?:\/\/[^\s)]+)/g;

  const parts = content.split(urlRegex);

  return (
    <>
      {parts.map((part, i) => {
        if (urlRegex.test(part)) {
          return (
            <a
              key={i}
              href={part}
              target="_blank"
              rel="noopener noreferrer"
              className="text-blue-600 hover:text-blue-800 hover:underline break-all"
              onClick={(e) => {
                e.preventDefault();
                window.open(part, '_blank', 'noopener,noreferrer');
              }}
            >
              {part}
            </a>
          );
        }
        return <span key={i}>{part}</span>;
      })}
    </>
  );
};

