"""AgentShelf intent layer: shopping request -> structured intent -> Catalog query."""

from .normalize import satisfies, to_catalog_query
from .parse import parse, validate

__all__ = ["parse", "validate", "to_catalog_query", "satisfies"]
