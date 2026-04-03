"""Shared test configuration. Mocks heavy third-party imports before collection."""
from unittest.mock import MagicMock
import sys

# Stub out anthropic so test collection doesn't trigger network/version checks
sys.modules.setdefault("anthropic", MagicMock())
