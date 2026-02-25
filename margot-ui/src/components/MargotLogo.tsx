import mountainLogo from '../assets/mountain-logo.png';

interface MargotLogoProps {
  className?: string;
}

export function MargotLogo({ className = '' }: MargotLogoProps) {
  return (
    <img
      src={mountainLogo}
      alt="Margot"
      className={`margot-logo ${className}`}
    />
  );
}
