"""
Knowledge Graph for Deep Research Part 2

Builds and manages a knowledge graph from entities discovered
during research. Supports relationship inference, deduplication,
and export to various formats.
"""

import logging
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)


@dataclass
class KGNode:
    """A node (entity) in the knowledge graph"""
    name: str
    entity_type: str
    description: str
    properties: Dict[str, Any] = field(default_factory=dict)
    mention_count: int = 1
    source_urls: List[str] = field(default_factory=list)


@dataclass
class KGEdge:
    """An edge (relationship) in the knowledge graph"""
    source: str
    target: str
    relationship: str
    source_fact: Optional[str] = None
    weight: float = 1.0


class KnowledgeGraph:
    """
    Simple knowledge graph for research entities.

    Stores entities and their relationships discovered during research.
    Supports:
    - Node addition with deduplication
    - Relationship inference from co-occurring entities
    - Export to dictionary and Mermaid diagram format
    """

    def __init__(self):
        self.nodes: Dict[str, KGNode] = {}
        self.edges: List[KGEdge] = []

    def add_node(
        self,
        name: str,
        entity_type: str,
        description: str,
        properties: Dict[str, Any] = None,
        source_url: Optional[str] = None,
    ) -> str:
        """
        Add or update a node in the graph.

        If a node with the same name (case-insensitive) exists,
        it will be updated with the longer description.

        Args:
            name: Entity name
            entity_type: Type of entity (person, org, product, etc.)
            description: Description of the entity
            properties: Additional properties
            source_url: URL where this entity was found

        Returns:
            Normalized name used as key
        """
        normalized_name = name.lower().strip()

        if normalized_name in self.nodes:
            # Update existing node
            existing = self.nodes[normalized_name]
            existing.mention_count += 1

            # Keep the longer/better description
            if len(description) > len(existing.description):
                existing.description = description

            # Merge properties
            if properties:
                existing.properties.update(properties)

            # Add source URL if not already present
            if source_url and source_url not in existing.source_urls:
                existing.source_urls.append(source_url)

            logger.debug(f"[KG] Updated node: {name} (mentions: {existing.mention_count})")
        else:
            # Add new node
            self.nodes[normalized_name] = KGNode(
                name=name,
                entity_type=entity_type,
                description=description,
                properties=properties or {},
                source_urls=[source_url] if source_url else [],
            )
            logger.debug(f"[KG] Added node: {name} ({entity_type})")

        return normalized_name

    def add_edge(
        self,
        source: str,
        target: str,
        relationship: str,
        source_fact: Optional[str] = None,
        weight: float = 1.0,
    ) -> None:
        """
        Add a relationship between two entities.

        If the same relationship already exists, increment its weight.

        Args:
            source: Source entity name
            target: Target entity name
            relationship: Type of relationship
            source_fact: The fact that established this relationship
            weight: Relationship weight/strength
        """
        source_norm = source.lower().strip()
        target_norm = target.lower().strip()

        # Check for existing edge
        for edge in self.edges:
            if (edge.source.lower() == source_norm and
                edge.target.lower() == target_norm and
                edge.relationship == relationship):
                # Increment weight for duplicate relationships
                edge.weight += weight
                logger.debug(f"[KG] Strengthened edge: {source} --{relationship}--> {target} (weight: {edge.weight})")
                return

        # Add new edge
        self.edges.append(KGEdge(
            source=source,
            target=target,
            relationship=relationship,
            source_fact=source_fact,
            weight=weight,
        ))
        logger.debug(f"[KG] Added edge: {source} --{relationship}--> {target}")

    def get_node(self, name: str) -> Optional[KGNode]:
        """Get a node by name"""
        normalized = name.lower().strip()
        return self.nodes.get(normalized)

    def get_connections(self, entity_name: str) -> List[KGEdge]:
        """Get all connections (edges) for an entity"""
        normalized = entity_name.lower().strip()
        return [
            edge for edge in self.edges
            if edge.source.lower() == normalized or edge.target.lower() == normalized
        ]

    def get_related_entities(self, entity_name: str) -> List[str]:
        """Get names of all entities related to a given entity"""
        connections = self.get_connections(entity_name)
        related = set()
        normalized = entity_name.lower().strip()

        for edge in connections:
            if edge.source.lower() == normalized:
                related.add(edge.target)
            else:
                related.add(edge.source)

        return list(related)

    def infer_relationships_from_facts(
        self,
        facts: List[Any],  # SpecializedFact
    ) -> int:
        """
        Infer relationships from co-occurring entities in facts.

        When multiple entities appear in the same fact, they are
        likely related. Creates 'related_to' relationships.

        Args:
            facts: List of SpecializedFact objects

        Returns:
            Number of relationships inferred
        """
        inferred_count = 0

        for fact in facts:
            entities = getattr(fact, 'entities', [])
            if len(entities) >= 2:
                # Create relationships between co-occurring entities
                for i, entity1 in enumerate(entities):
                    for entity2 in entities[i + 1:]:
                        self.add_edge(
                            source=entity1,
                            target=entity2,
                            relationship="related_to",
                            source_fact=getattr(fact, 'claim', str(fact)),
                        )
                        inferred_count += 1

        logger.info(f"[KG] Inferred {inferred_count} relationships from facts")
        return inferred_count

    @property
    def node_count(self) -> int:
        """Number of nodes in the graph"""
        return len(self.nodes)

    @property
    def edge_count(self) -> int:
        """Number of edges in the graph"""
        return len(self.edges)

    def get_top_entities(self, limit: int = 10) -> List[KGNode]:
        """Get the most-mentioned entities"""
        sorted_nodes = sorted(
            self.nodes.values(),
            key=lambda n: n.mention_count,
            reverse=True
        )
        return sorted_nodes[:limit]

    def get_entities_by_type(self, entity_type: str) -> List[KGNode]:
        """Get all entities of a specific type"""
        return [
            node for node in self.nodes.values()
            if node.entity_type.lower() == entity_type.lower()
        ]

    def to_dict(self) -> Dict[str, Any]:
        """Export graph as dictionary"""
        return {
            "nodes": [
                {
                    "name": node.name,
                    "type": node.entity_type,
                    "description": node.description,
                    "mentions": node.mention_count,
                    "properties": node.properties,
                }
                for node in self.nodes.values()
            ],
            "edges": [
                {
                    "source": edge.source,
                    "target": edge.target,
                    "relationship": edge.relationship,
                    "weight": edge.weight,
                }
                for edge in self.edges
            ],
            "stats": {
                "node_count": self.node_count,
                "edge_count": self.edge_count,
            }
        }

    def to_mermaid(self) -> str:
        """
        Export as Mermaid diagram syntax.

        Generates a flowchart diagram that can be rendered
        by Mermaid-compatible tools.
        """
        lines = ["graph TD"]

        # Add nodes with styling based on type
        type_styles = {
            "person": ":::personStyle",
            "org": ":::orgStyle",
            "organization": ":::orgStyle",
            "product": ":::productStyle",
            "concept": ":::conceptStyle",
            "technology": ":::techStyle",
            "event": ":::eventStyle",
        }

        # Add nodes
        for name, node in self.nodes.items():
            safe_name = self._sanitize_for_mermaid(name)
            style = type_styles.get(node.entity_type.lower(), "")
            # Use parentheses for rounded nodes
            lines.append(f'    {safe_name}("{node.name}"){style}')

        # Add edges
        for edge in self.edges:
            source_safe = self._sanitize_for_mermaid(edge.source)
            target_safe = self._sanitize_for_mermaid(edge.target)
            # Format relationship label
            rel_label = edge.relationship.replace("_", " ")
            lines.append(f'    {source_safe} -->|{rel_label}| {target_safe}')

        # Add style definitions
        lines.extend([
            "",
            "    classDef personStyle fill:#e1f5fe,stroke:#01579b",
            "    classDef orgStyle fill:#e8f5e9,stroke:#1b5e20",
            "    classDef productStyle fill:#fff3e0,stroke:#e65100",
            "    classDef conceptStyle fill:#f3e5f5,stroke:#4a148c",
            "    classDef techStyle fill:#e3f2fd,stroke:#0d47a1",
            "    classDef eventStyle fill:#fce4ec,stroke:#880e4f",
        ])

        return "\n".join(lines)

    def _sanitize_for_mermaid(self, text: str) -> str:
        """Sanitize text for use as Mermaid node ID"""
        # Replace problematic characters
        sanitized = text.lower().strip()
        sanitized = sanitized.replace(" ", "_")
        sanitized = sanitized.replace("-", "_")
        sanitized = sanitized.replace(".", "_")
        sanitized = sanitized.replace("'", "")
        sanitized = sanitized.replace('"', "")
        sanitized = sanitized.replace("(", "")
        sanitized = sanitized.replace(")", "")
        sanitized = sanitized.replace("/", "_")
        sanitized = sanitized.replace("&", "and")
        # Remove any remaining non-alphanumeric except underscore
        sanitized = "".join(c for c in sanitized if c.isalnum() or c == "_")
        return sanitized or "node"

    def to_cytoscape(self) -> Dict[str, Any]:
        """
        Export as Cytoscape.js compatible format.

        Can be used with various graph visualization libraries.
        """
        elements = []

        # Add nodes
        for name, node in self.nodes.items():
            elements.append({
                "data": {
                    "id": name,
                    "label": node.name,
                    "type": node.entity_type,
                    "description": node.description,
                    "mentions": node.mention_count,
                }
            })

        # Add edges
        for i, edge in enumerate(self.edges):
            source_id = edge.source.lower().strip()
            target_id = edge.target.lower().strip()
            elements.append({
                "data": {
                    "id": f"edge_{i}",
                    "source": source_id,
                    "target": target_id,
                    "label": edge.relationship,
                    "weight": edge.weight,
                }
            })

        return {"elements": elements}

    def merge(self, other: "KnowledgeGraph") -> None:
        """
        Merge another knowledge graph into this one.

        Nodes are deduplicated, edges are added with weight accumulation.
        """
        # Merge nodes
        for name, node in other.nodes.items():
            self.add_node(
                name=node.name,
                entity_type=node.entity_type,
                description=node.description,
                properties=node.properties,
            )
            # Add mention count
            if name in self.nodes:
                self.nodes[name].mention_count += node.mention_count - 1

        # Merge edges
        for edge in other.edges:
            self.add_edge(
                source=edge.source,
                target=edge.target,
                relationship=edge.relationship,
                source_fact=edge.source_fact,
                weight=edge.weight,
            )

    def __repr__(self) -> str:
        return f"KnowledgeGraph(nodes={self.node_count}, edges={self.edge_count})"
