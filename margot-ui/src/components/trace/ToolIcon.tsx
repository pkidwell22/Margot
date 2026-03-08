/**
 * ToolIcon — SVG icon mapper for tool categories.
 *
 * Uses minimal 16x16 SVG icons matching Margot's monochrome aesthetic.
 * Icons inherit the current text color for consistency.
 *
 * Ticket: MARGOT-TRACE-001
 */

import React from 'react';
import type { ToolCategory } from '../../types/trace';


interface ToolIconProps {
  category: ToolCategory;
  size?: number;
}

export const ToolIcon: React.FC<ToolIconProps> = ({ category, size = 16 }) => {
  const path = ICON_PATHS[category] || ICON_PATHS.tool;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={path} />
    </svg>
  );
};


/**
 * SVG path data for each tool category.
 * All paths drawn in a 16x16 viewBox with stroke-based rendering.
 */
const ICON_PATHS: Record<ToolCategory, string> = {
  // Magnifying glass
  search: "M7 12A5 5 0 1 0 7 2a5 5 0 0 0 0 10zM14 14l-3-3",

  // Document
  file: "M4 2h5l4 4v8a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1zM9 2v4h4",

  // GitHub octocat simplified (branch icon)
  github: "M5 2v5M11 2v3M5 7c0 2 2 3 3 3s3-1 3-3M8 10v4M6 13c1 0 1.5.5 2 .5s1-.5 2-.5",

  // Bar chart
  analytics: "M3 14V8M7 14V4M11 14V6M15 14V2",

  // Envelope
  email: "M2 4h12v8H2zM2 4l6 5 6-5",

  // Folder
  drive: "M2 5V13h12V5M2 5l2-3h4l2 3",

  // Globe
  browser: "M8 1a7 7 0 1 0 0 14A7 7 0 0 0 8 1zM1 8h14M8 1c2 2 3 4 3 7s-1 5-3 7M8 1c-2 2-3 4-3 7s1 5 3 7",

  // Calendar
  calendar: "M2 4h12v10H2zM2 4V2M5 1v2M11 1v2M2 7h12",

  // Grid
  sheets: "M2 2h12v12H2zM2 6h12M2 10h12M6 2v12M10 2v12",

  // Microphone
  voice: "M8 1v8M5 7a3 3 0 0 0 6 0M8 12v2M6 14h4",

  // Image (mountain + sun)
  image: "M2 2h12v12H2zM5 5.5a.5.5 0 1 0 0-1 .5.5 0 0 0 0 1zM14 10l-3-3-9 7",

  // Play triangle
  video: "M5 3l8 5-8 5z",

  // Code brackets
  coding: "M5 3L1 8l4 5M11 3l4 5-4 5",

  // Book
  research: "M8 2v12M8 2C6 2 3 2 2 3v10c1-1 4-1 6 0M8 2c2 0 5 0 6 1v10c-1-1-4-1-6 0",

  // Wrench (default)
  tool: "M10.5 2.5L8 5l.5 2.5L11 5l2.5-2.5M4 9l-2 5 5-2 7-7-3-3z",
};


export default ToolIcon;
