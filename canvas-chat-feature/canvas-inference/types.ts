import { Node, Edge } from 'reactflow';

export interface WebSource {
  uri: string;
  title: string;
}

export interface Message {
  id: string;
  role: 'user' | 'model' | 'system';
  content: string;
  timestamp: number;
  webSources?: WebSource[];
}

// Data stored within a React Flow Node
export interface NodeData {
  title: string;
  model: string;
  messages: Message[]; // Full conversation history
  conversationId: string; // ID to look up full history
  tags?: string[];
  autoTrigger?: boolean; // Flag to trigger auto-generation on mount/update
}

export type CanvasNode = Node<NodeData>;
export type CanvasEdge = Edge;

// The full conversation object (simulating database record)
export interface Conversation {
  id: string;
  title: string;
  messages: Message[];
  parentId: string | null;
  branchPointId: string | null; // The message ID in parent where this branched
  createdAt: number;
  model: string;
}

export interface AppState {
  conversations: Record<string, Conversation>;
  nodes: CanvasNode[];
  edges: CanvasEdge[];
}