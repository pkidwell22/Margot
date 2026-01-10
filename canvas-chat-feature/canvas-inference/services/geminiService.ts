import { GoogleGenAI, Chat, GenerateContentResponse } from "@google/genai";
import { Message, WebSource } from "../types";

// Initialize the client
const ai = new GoogleGenAI({ apiKey: process.env.API_KEY });

const SYSTEM_INSTRUCTION = "You are a helpful AI assistant within a branching conversation interface called 'Margot'. Keep responses concise unless asked for detail.";

export const streamResponse = async (
  messages: Message[], 
  modelName: string = 'gemini-3-pro-preview',
  onChunk: (text: string, sources?: WebSource[]) => void
): Promise<string> => {
  try {
    // Filter out system messages for the chat history init.
    // We grab the history except the last user message which is sent in sendMessage
    const history = messages
      .slice(0, -1)
      .filter(m => m.role !== 'system')
      .map(m => ({
        role: m.role === 'model' ? 'model' : 'user',
        parts: [{ text: m.content }]
      }));

    const lastMessage = messages[messages.length - 1];
    
    // Enable Google Search tool if using Gemini 3 Pro
    const tools = modelName === 'gemini-3-pro-preview' ? [{ googleSearch: {} }] : undefined;
    
    const chat: Chat = ai.chats.create({
      model: modelName,
      history: history,
      config: {
        systemInstruction: SYSTEM_INSTRUCTION,
        tools: tools,
      },
    });

    const result = await chat.sendMessageStream({
      message: lastMessage.content
    });

    let fullText = '';
    const allSources: WebSource[] = [];

    for await (const chunk of result) {
      const c = chunk as GenerateContentResponse;
      const text = c.text;
      
      if (text) {
        fullText += text;
      }

      // Extract grounding chunks if they exist
      // The API structure for grounding chunks is inside candidates[0].groundingMetadata
      const groundingChunks = c.candidates?.[0]?.groundingMetadata?.groundingChunks;
      
      if (groundingChunks) {
        groundingChunks.forEach((chunk: any) => {
          if (chunk.web) {
            allSources.push({
              uri: chunk.web.uri,
              title: chunk.web.title
            });
          }
        });
      }

      onChunk(text || '', allSources.length > 0 ? [...allSources] : undefined);
    }
    
    return fullText;

  } catch (error) {
    console.error("Gemini API Error:", error);
    throw error;
  }
};