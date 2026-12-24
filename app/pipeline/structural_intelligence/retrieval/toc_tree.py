from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field

@dataclass
class ToCNode:
    """Represents a hierarchical node in the STAIR Table of Contents."""
    id: str
    name: str
    path: str
    canonical_kannada: Optional[str] = None
    aliases: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    children: Dict[str, "ToCNode"] = field(default_factory=dict)

    def is_leaf(self) -> bool:
        return len(self.children) == 0

class StructuredToCTree:
    """
    Hierarchical Table of Contents (ToC) Tree storing structured domain knowledge,
    administrative entities, and lexical taxonomies for Karnataka/Kannada.
    """

    def __init__(self):
        self.root = ToCNode(id="root", name="Root", path="")
        self._build_default_toc()

    def insert(self, category_path: str, canonical_kannada: str, aliases: List[str], metadata: Dict[str, Any] = None) -> ToCNode:
        """
        Inserts or updates a node in the ToC tree at the given hierarchical path.
        E.g., category_path = 'geography/districts/bengaluru'
        """
        parts = [p.strip() for p in category_path.strip("/").split("/") if p.strip()]
        current = self.root
        current_path = ""

        for part in parts:
            current_path = f"{current_path}/{part}" if current_path else part
            if part not in current.children:
                current.children[part] = ToCNode(id=part, name=part, path=current_path)
            current = current.children[part]

        current.canonical_kannada = canonical_kannada
        current.aliases = sorted(list(set(current.aliases + [a.lower() for a in aliases])))
        if metadata:
            current.metadata.update(metadata)
        return current

    def get_node(self, category_path: str) -> Optional[ToCNode]:
        """Retrieves a node at the given category path."""
        parts = [p.strip() for p in category_path.strip("/").split("/") if p.strip()]
        current = self.root
        for part in parts:
            if part not in current.children:
                return None
            current = current.children[part]
        return current

    def _build_default_toc(self):
        """Pre-populates baseline Karnataka entities across geography, governance, and culture."""
        # Geography - Districts
        districts = [
            ("geography/districts/bengaluru_urban", "ಬೆಂಗಳೂರು", ["bengaluru", "bangalore", "bengalooru"]),
            ("geography/districts/mysuru", "ಮೈಸೂರು", ["mysuru", "mysore", "mysooru"]),
            ("geography/districts/dharwad", "ಧಾರವಾಡ", ["dharwad", "dharwada"]),
            ("geography/districts/belagavi", "ಬೆಳಗಾವಿ", ["belagavi", "belgaum", "belagaavi"]),
            ("geography/districts/kalaburagi", "ಕಲಬುರಗಿ", ["kalaburagi", "gulbarga"]),
            ("geography/districts/shivamogga", "ಶಿವಮೊಗ್ಗ", ["shivamogga", "shimoga"]),
            ("geography/districts/mangaluru", "ಮಂಗಳೂರು", ["mangaluru", "mangalore", "mangalooru"]),
            ("geography/districts/udupi", "ಉಡುಪಿ", ["udupi", "udipi"]),
            ("geography/districts/ballari", "ಬಳ್ಳಾರಿ", ["ballari", "bellary"]),
            ("geography/districts/vijayanagara", "ವಿಜಯನಗರ", ["vijayanagara", "hampi"]),
        ]
        for path, kn, aliases in districts:
            self.insert(path, kn, aliases, {"entity_type": "district", "domain": "geography"})

        # Governance & Administration
        admin = [
            ("governance/state", "ಕರ್ನಾಟಕ", ["karnataka", "karunaadu", "karnatak"]),
            ("governance/legislature/vidhana_soudha", "ವಿಧಾನಸೌಧ", ["vidhana soudha", "vidhanasoudha"]),
            ("governance/court/high_court", "ಉಚ್ಚ ನ್ಯಾಯಾಲಯ", ["high court", "uccha nyayalaya"]),
        ]
        for path, kn, aliases in admin:
            self.insert(path, kn, aliases, {"entity_type": "administrative", "domain": "governance"})

        # Culture & Heritage
        culture = [
            ("culture/festivals/dasara", "ದಸರಾ", ["dasara", "dussehra", "nada habba"]),
            ("culture/festivals/ugadi", "ಯುಗಾದಿ", ["ugadi", "yugadi"]),
            ("culture/literature/kuvempu", "ಕುವೆಂಪು", ["kuvempu", "kv putappa"]),
            ("culture/literature/da_ra_bendre", "ದ.ರಾ.ಬೇಂದ್ರೆ", ["da ra bendre", "bendre"]),
        ]
        for path, kn, aliases in culture:
            self.insert(path, kn, aliases, {"entity_type": "culture", "domain": "heritage"})
