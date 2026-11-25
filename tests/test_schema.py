import pytest
from pydantic import ValidationError

from r2c.schema import Sourced

SRC = {"doc_id": "d1"}


def test_missing_requires_null():
    with pytest.raises(ValidationError):
        Sourced[str].model_validate({"v": "x", "src": SRC, "conf": "missing", "method": "llm_extract"})
    Sourced[str].model_validate({"v": None, "src": SRC, "conf": "missing", "method": "llm_extract"})


def test_null_requires_missing():
    with pytest.raises(ValidationError):
        Sourced[str].model_validate({"v": None, "src": SRC, "conf": "doc", "method": "llm_extract"})


def test_derived_names_rule_and_assumed_is_config_only():
    with pytest.raises(ValidationError):
        Sourced[str].model_validate({"v": "x", "src": SRC, "conf": "derived", "method": "computed"})
    with pytest.raises(ValidationError):
        Sourced[str].model_validate({"v": "x", "src": SRC, "conf": "assumed", "method": "llm_extract"})
    Sourced[str].model_validate({"v": "x", "src": SRC, "conf": "assumed", "method": "config"})
