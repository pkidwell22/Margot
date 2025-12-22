export interface CorporateAd {
  company: string;
  year: number;
  industry: string;
  taglines: string[];
}

export const CORPORATE_ADS: CorporateAd[] = [
  {
    company: "Enron",
    year: 2001,
    industry: "Energy",
    taglines: [
      "Innovating Energy Markets Worldwide.",
      "Smarter Markets. Better Outcomes.",
      "Reimagining What's Possible in Energy."
    ]
  },
  {
    company: "Theranos",
    year: 2018,
    industry: "Healthcare",
    taglines: [
      "A New Standard in Health Diagnostics.",
      "Smaller Samples. Bigger Breakthroughs.",
      "The Future of Healthcare Is Here."
    ]
  },
  {
    company: "Lehman Brothers",
    year: 2008,
    industry: "Finance",
    taglines: [
      "Global Insight. Enduring Value.",
      "Trusted Capital for a Changing World.",
      "Experience Matters."
    ]
  },
  {
    company: "Purdue Pharma",
    year: 2019,
    industry: "Pharmaceutical",
    taglines: [
      "Advancing the Science of Pain Relief.",
      "Focused on Patient Quality of Life.",
      "Innovation Where It Matters Most."
    ]
  },
  {
    company: "FTX",
    year: 2022,
    industry: "Crypto",
    taglines: [
      "Built for the Next Financial System.",
      "Trust. Transparency. Technology.",
      "A Safer Way to Trade Digital Assets."
    ]
  },
  {
    company: "Boeing",
    year: 2019,
    industry: "Aerospace",
    taglines: [
      "Built on a Legacy of Safety and Innovation.",
      "Engineering the Future of Flight.",
      "Precision You Can Rely On."
    ]
  },
  {
    company: "Arthur Andersen",
    year: 2002,
    industry: "Accounting",
    taglines: [
      "Integrity. Experience. Results.",
      "Confidence in Every Decision.",
      "Global Expertise You Can Rely On."
    ]
  },
  {
    company: "Bear Stearns",
    year: 2008,
    industry: "Finance",
    taglines: [
      "Strength You Can Rely On.",
      "Focused on Long-Term Value.",
      "Experienced Leadership in Complex Markets.",
      "Built on Discipline and Risk Management.",
      "Navigating Markets With Confidence."
    ]
  },
  {
    company: "WeWork",
    year: 2019,
    industry: "Real Estate",
    taglines: [
      "Redefining How the World Works.",
      "Space Designed for the Way You Work.",
      "Community. Flexibility. Growth.",
      "A Platform for the Future of Work.",
      "Aligning People, Space, and Technology."
    ]
  }
];

export function getRandomAd(): { company: string; tagline: string; year: number } {
  const ad = CORPORATE_ADS[Math.floor(Math.random() * CORPORATE_ADS.length)];
  const tagline = ad.taglines[Math.floor(Math.random() * ad.taglines.length)];
  return { company: ad.company, tagline, year: ad.year };
}
