"""The option --part K/N. Its code is in pytest_parts.py: mypy finds a file of this name twice, because a test here
imports the api's own tests.conftest."""

from pytest_parts import pytest_addoption, pytest_collection_modifyitems

__all__ = ["pytest_addoption", "pytest_collection_modifyitems"]
