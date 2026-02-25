import React, { useState, useEffect } from 'react';
import { SearchImage } from '../types';

interface SearchImageGalleryProps {
  images: SearchImage[];
}

export const SearchImageGallery: React.FC<SearchImageGalleryProps> = ({ images }) => {
  const [enlargedImage, setEnlargedImage] = useState<string | null>(null);

  // Escape key handler
  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setEnlargedImage(null);
    };
    if (enlargedImage) {
      document.addEventListener('keydown', handleEsc);
      return () => document.removeEventListener('keydown', handleEsc);
    }
  }, [enlargedImage]);

  if (!images || images.length < 2) {
    return null;
  }

  const displayImages = images.slice(0, 6);

  return (
    <>
      <div className="search-image-gallery">
        {displayImages.map((img, idx) => (
          <div key={idx} className="search-image-item">
            <img
              src={img.imageUrl}
              alt={img.title || `Search result ${idx + 1}`}
              loading="lazy"
              onDoubleClick={() => setEnlargedImage(img.imageUrl)}
              onError={(e) => {
                (e.target as HTMLImageElement).style.display = 'none';
              }}
            />
          </div>
        ))}
      </div>

      {/* Lightbox Modal */}
      {enlargedImage && (
        <div
          className="image-lightbox-overlay"
          onClick={() => setEnlargedImage(null)}
        >
          <img
            src={enlargedImage}
            alt="Enlarged view"
            className="image-lightbox-content"
            onClick={(e) => e.stopPropagation()}
          />
        </div>
      )}
    </>
  );
};
