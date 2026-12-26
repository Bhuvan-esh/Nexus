from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from app.pipeline.structural_intelligence.retrieval.toc_tree import StructuredToCTree, ToCNode

@dataclass
class RetrievedEntity:
    canonical_kannada: str
    category_path: str
    matched_alias: str
    confidence: float
    metadata: Dict[str, Any]

class STAIRRetriever:
    """
    STAIR-inspired Structured Knowledge Retrieval Engine.
    Uses the hierarchical Table of Contents (ToC) to retrieve grounded entities,
    canonical Kannada representations, and ontological category context.
    """

    def __init__(self, toc_tree: Optional[StructuredToCTree] = None):
        self.toc = toc_tree or StructuredToCTree()
        # Inverted index: alias/token -> list of (node, score)
        self.inverted_index: Dict[str, List[ToCNode]] = {}
        self._build_index()

    def _build_index(self):
        """Traverses the ToC tree to index all aliases and canonical forms."""
        self.inverted_index.clear()
        self._index_node(self.toc.root)

    def _index_node(self, node: ToCNode):
        if node.canonical_kannada:
            # Index canonical
            self._add_to_index(node.canonical_kannada.lower(), node)
        for alias in node.aliases:
            self._add_to_index(alias.lower(), node)

        for child in node.children.values():
            self._index_node(child)

    def _add_to_index(self, key: str, node: ToCNode):
        if key not in self.inverted_index:
            self.inverted_index[key] = []
        if node not in self.inverted_index[key]:
            self.inverted_index[key].append(node)

    def register_verified_node(self, category_path: str, canonical_kannada: str, aliases: List[str], metadata: Dict[str, Any] = None):
        """
        Hot-updates the ToC tree and re-indexes the new node immediately without server restart.
        """
        node = self.toc.insert(category_path, canonical_kannada, aliases, metadata)
        if node.canonical_kannada:
            self._add_to_index(node.canonical_kannada.lower(), node)
        for alias in node.aliases:
            self._add_to_index(alias.lower(), node)
        return node

    def retrieve(self, query: str) -> List[RetrievedEntity]:
        """
        Retrieves matching structured entities from the ToC tree.
        Exact alias match gets 0.98 confidence; prefix match gets 0.85 confidence.
        """
        if not query:
            return []

        q = query.lower().strip()
        results: List[RetrievedEntity] = []

        # 1. Exact match
        if q in self.inverted_index:
            for node in self.inverted_index[q]:
                results.append(
                    RetrievedEntity(
                        canonical_kannada=node.canonical_kannada,
                        category_path=node.path,
                        matched_alias=q,
                        confidence=0.98,
                        metadata=node.metadata,
                    )
                )

        # 2. Prefix match if no exact match found (require >=4 chars to avoid spurious short-word collisions)
        if not results and len(q) >= 4:
            for key, nodes in self.inverted_index.items():
                if key.startswith(q) or (len(key) >= 4 and q.startswith(key)):
                    for node in nodes:
                        results.append(
                            RetrievedEntity(
                                canonical_kannada=node.canonical_kannada,
                                category_path=node.path,
                                matched_alias=key,
                                confidence=0.85,
                                metadata=node.metadata,
                            )
                        )

        return results
