import { v4 as uuidv4 } from 'uuid';
import { AppState, Conversation, Message, CanvasNode, CanvasEdge } from '../types';
import { MarkerType } from 'reactflow';

// Initial State
const INITIAL_ROOT_ID = uuidv4();
const INITIAL_CONV_ID = uuidv4();

const initialConversation: Conversation = {
  id: INITIAL_CONV_ID,
  title: 'Root Conversation',
  messages: [
    { id: uuidv4(), role: 'model', content: 'Hello! I am Gemini. How can I help you today?', timestamp: Date.now() }
  ],
  parentId: null,
  branchPointId: null,
  createdAt: Date.now(),
  model: 'gemini-3-pro-preview'
};

const initialNode: CanvasNode = {
  id: INITIAL_ROOT_ID,
  type: 'conversationNode',
  position: { x: 100, y: 100 },
  style: { width: 450, height: 600 },
  data: {
    title: 'Root Conversation',
    model: 'gemini-3-pro-preview',
    messages: initialConversation.messages,
    conversationId: INITIAL_CONV_ID,
  }
};

// Simulating a database
let store: AppState = {
  conversations: { [INITIAL_CONV_ID]: initialConversation },
  nodes: [initialNode],
  edges: []
};

// --- Helpers ---

export const getNodes = () => [...store.nodes];
export const getEdges = () => [...store.edges];
export const getConversation = (id: string) => store.conversations[id];

export const updateNodePosition = (id: string, position: { x: number, y: number }) => {
  store.nodes = store.nodes.map(n => n.id === id ? { ...n, position } : n);
};

export const updateNodeDimensions = (id: string, width: number, height: number) => {
  store.nodes = store.nodes.map(n => 
    n.id === id 
      ? { ...n, style: { ...n.style, width, height } } 
      : n
  );
};

export const addMessageToConversation = (convId: string, role: 'user' | 'model' | 'system', content: string): Message => {
  const msg: Message = {
    id: uuidv4(),
    role,
    content,
    timestamp: Date.now()
  };
  
  const conv = store.conversations[convId];
  if (conv) {
    conv.messages = [...conv.messages, msg];
    
    // Update node messages
    store.nodes = store.nodes.map(n => {
      if (n.data.conversationId === convId) {
        return {
          ...n,
          data: {
            ...n.data,
            messages: conv.messages // Pass full history
          }
        };
      }
      return n;
    });
  }
  return msg;
};

export const branchConversation = (
  parentConvId: string, 
  messageId: string, 
  parentNodeId: string
): { node: CanvasNode, edge: CanvasEdge, conversation: Conversation } => {
  
  const parentConv = store.conversations[parentConvId];
  if (!parentConv) throw new Error("Parent conversation not found");

  // Find index of branch point
  const branchIndex = parentConv.messages.findIndex(m => m.id === messageId);
  if (branchIndex === -1) throw new Error("Message not found");

  // Copy messages up to and including branch point
  const initialMessages = parentConv.messages.slice(0, branchIndex + 1).map(m => ({...m})); // deep copy

  const newConvId = uuidv4();
  const newNodeId = uuidv4();

  const newConversation: Conversation = {
    id: newConvId,
    title: `Branch from ${parentConv.title}`,
    messages: initialMessages,
    parentId: parentConvId,
    branchPointId: messageId,
    createdAt: Date.now(),
    model: parentConv.model
  };

  store.conversations[newConvId] = newConversation;

  // Calculate position for new node (naive: to the right and down based on random offset to avoid collision)
  const parentNode = store.nodes.find(n => n.id === parentNodeId);
  const parentPos = parentNode ? parentNode.position : { x: 0, y: 0 };
  const parentWidth = (parentNode?.style?.width as number) || 450;
  
  const newNode: CanvasNode = {
    id: newNodeId,
    type: 'conversationNode',
    position: { 
      x: parentPos.x + parentWidth + 50, 
      y: parentPos.y + (Math.random() * 200 - 50) // Random y offset 
    },
    style: { width: 450, height: 600 },
    data: {
      title: newConversation.title,
      model: newConversation.model,
      messages: newConversation.messages, // Pass full history
      conversationId: newConvId
    }
  };

  const newEdge: CanvasEdge = {
    id: `e-${parentNodeId}-${newNodeId}`,
    source: parentNodeId,
    target: newNodeId,
    type: 'smoothstep',
    animated: true,
    style: { stroke: '#34d399', strokeWidth: 2 },
    markerEnd: {
      type: MarkerType.ArrowClosed,
      color: '#34d399',
    },
  };

  store.nodes = [...store.nodes, newNode];
  store.edges = [...store.edges, newEdge];

  return { node: newNode, edge: newEdge, conversation: newConversation };
};

export const branchConversationFromQuote = (
  parentConvId: string,
  messageId: string,
  parentNodeId: string,
  quote: string
): { node: CanvasNode, edge: CanvasEdge, conversation: Conversation } => {
  // 1. Create the standard branch first
  const { node, edge, conversation } = branchConversation(parentConvId, messageId, parentNodeId);

  // 2. Add the prompt about the quote to the NEW conversation
  const prompt = `Regarding "${quote}"...\n\nCould you elaborate on this?`;
  
  const userMsg: Message = {
    id: uuidv4(),
    role: 'user',
    content: prompt,
    timestamp: Date.now()
  };

  conversation.messages.push(userMsg);
  conversation.title = `Exploring "${quote.slice(0, 20)}..."`;

  // 3. Update the node in the store to reflect this new message and title immediately
  store.nodes = store.nodes.map(n => {
    if (n.id === node.id) {
      return {
        ...n,
        data: { 
          ...n.data, 
          title: conversation.title,
          messages: conversation.messages,
          autoTrigger: true // Trigger auto-response
        }
      };
    }
    return n;
  });

  // Return the updated node object so the UI renders correctly
  const updatedNode = store.nodes.find(n => n.id === node.id)!;

  return { node: updatedNode, edge, conversation };
};

export const clearAutoTrigger = (nodeId: string) => {
  store.nodes = store.nodes.map(n => {
    if (n.id === nodeId) {
      // Only update if flag is present to avoid unnecessary re-renders
      if (n.data.autoTrigger) {
        const newData = { ...n.data };
        delete newData.autoTrigger;
        return { ...n, data: newData };
      }
    }
    return n;
  });
};

export const updateConversationTitle = (convId: string, title: string) => {
  if (store.conversations[convId]) {
    store.conversations[convId].title = title;
    store.nodes = store.nodes.map(n => {
       if(n.data.conversationId === convId) {
         return { ...n, data: { ...n.data, title } };
       }
       return n;
    });
  }
};

export const updateConversationModel = (convId: string, model: string) => {
  if (store.conversations[convId]) {
    store.conversations[convId].model = model;
    store.nodes = store.nodes.map(n => {
       if(n.data.conversationId === convId) {
         return { ...n, data: { ...n.data, model } };
       }
       return n;
    });
  }
};