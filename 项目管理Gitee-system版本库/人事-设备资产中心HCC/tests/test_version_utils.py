# -*- coding: utf-8 -*-
from collector.version_utils import is_newer, parse_version


def test_semantic_version_comparison():
    assert parse_version("V3.0.1") == (3, 0, 1)
    assert is_newer("3.0.1", "2.9.9")
    assert is_newer("v3.1", "3.0.9")
    assert not is_newer("3.0.1", "3.0.1")
    assert not is_newer("2.9.9", "3.0.1")
