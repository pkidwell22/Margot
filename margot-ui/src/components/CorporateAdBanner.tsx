import React, { useState, useEffect } from 'react';
import { getRandomAd } from '../data/corporateAds';
import './CorporateAdBanner.css';

export const CorporateAdBanner: React.FC = () => {
  const [ad, setAd] = useState<{ company: string; tagline: string; year: number } | null>(null);

  useEffect(() => {
    setAd(getRandomAd());
  }, []);

  const handleClick = () => {
    setAd(getRandomAd());
  };

  if (!ad) return null;

  return (
    <div
      className="corporate-ad-banner"
      onClick={handleClick}
      title={`${ad.company} • Est. ${ad.year}`}
    >
      <span className="ad-company">{ad.company}</span>
      <span className="ad-divider">•</span>
      <span className="ad-tagline">{ad.tagline}</span>
    </div>
  );
};
