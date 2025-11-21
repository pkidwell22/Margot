import { GoogleGenAI } from "@google/genai";
import { SloganResponse } from "../types";

const GEMINI_API_KEY = process.env.API_KEY || '';

export const generateBrandSlogan = async (mood: string): Promise<SloganResponse> => {
  if (!GEMINI_API_KEY) {
    // Fallback if no API key is present for demo purposes
    return {
      slogan: "DIGITAL_FUTURE_AWAITING_INPUT",
      tone: "System Default"
    };
  }

  try {
    const ai = new GoogleGenAI({ apiKey: GEMINI_API_KEY });
    
    const prompt = `
      Generate a short, 3-5 word cryptic, cyberpunk, or high-tech slogan for a brand named "Margot".
      The mood is: ${mood}.
      Return ONLY the slogan text. No explanations.
      Examples: "Redefining The Static", "System Core Online", "Beyond The Veil".
    `;

    const response = await ai.models.generateContent({
      model: 'gemini-2.5-flash',
      contents: prompt,
    });

    const text = response.text?.trim() || "SYSTEM_OFFLINE";
    
    return {
      slogan: text.replace(/^["']|["']$/g, '').toUpperCase(), // Remove quotes and uppercase
      tone: mood
    };

  } catch (error) {
    console.error("Gemini API Error:", error);
    return {
      slogan: "CONNECTION_INTERRUPTED",
      tone: "Error"
    };
  }
};