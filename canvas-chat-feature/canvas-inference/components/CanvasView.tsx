import React, { useCallback, useMemo, useState, useEffect } from 'react';
import ReactFlow, {
  Controls,
  Background,
  useNodesState,
  useEdgesState,
  NodeChange,
  EdgeChange,
  applyNodeChanges,
  applyEdgeChanges,
  ConnectionMode,
} from 'reactflow';

import CustomNode from './CustomNode';
import { getNodes, getEdges, updateNodePosition } from '../services/store';
import { CanvasNode, CanvasEdge } from '../types';

const nodeTypes = {
  conversationNode: CustomNode,
};

const CanvasView: React.FC = () => {
  // Initialize state from store
  const [nodes, setNodes] = useNodesState(getNodes());
  const [edges, setEdges] = useEdgesState(getEdges());

  // Listen for global refresh events from nodes (e.g. when a branch is created)
  useEffect(() => {
    const handleRefresh = () => {
      setNodes(getNodes());
      setEdges(getEdges());
    };

    window.addEventListener('MARGOT_REFRESH_CANVAS', handleRefresh);
    return () => window.removeEventListener('MARGOT_REFRESH_CANVAS', handleRefresh);
  }, [setNodes, setEdges]);

  const onNodesChange = useCallback(
    (changes: NodeChange[]) => {
      setNodes((nds) => {
        const updatedNodes = applyNodeChanges(changes, nds);
        
        // Sync drag position to store
        changes.forEach(change => {
           if (change.type === 'position' && change.position && change.id) {
             updateNodePosition(change.id, change.position);
           }
        });
        
        return updatedNodes;
      });
    },
    [setNodes]
  );

  const onEdgesChange = useCallback(
    (changes: EdgeChange[]) => setEdges((eds) => applyEdgeChanges(changes, eds)),
    [setEdges]
  );

  return (
    <div className="w-full h-full relative bg-margot-bg">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        nodeTypes={nodeTypes}
        connectionMode={ConnectionMode.Loose}
        fitView
        minZoom={0.1}
        maxZoom={2}
        proOptions={{ hideAttribution: true }}
        nodesFocusable={true}
        nodesDraggable={true}
      >
        <Background color="#27272a" gap={20} size={1} />
        <Controls className="bg-margot-surface border-margot-border fill-margot-text" />
      </ReactFlow>
      
      <div className="absolute top-4 left-4 pointer-events-none">
        <div className="bg-margot-surface/80 backdrop-blur border border-margot-border p-4 rounded-lg shadow-xl max-w-sm pointer-events-auto">
            <h2 className="text-margot-accent font-bold mb-2">Canvas Mode</h2>
            <p className="text-sm text-margot-textDim">
              Interact directly with nodes. Highlight text to <strong className="text-white">branch</strong> specific topics.
            </p>
        </div>
      </div>
    </div>
  );
};

export default CanvasView;