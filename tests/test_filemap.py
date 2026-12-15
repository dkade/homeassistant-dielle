"""Filemap loader/validation tests + capability allowlist tests."""

from __future__ import annotations

import pytest

from pydielle.capabilities import capabilities_from_filemap, redact_filemap
from pydielle.exceptions import FilemapValidationError
from pydielle.filemap import load_json, parse


def test_load_valid(synthetic_filemap_json):
    fm = load_json(synthetic_filemap_json, source="test")
    assert fm.comunicazione == "2ways"
    assert fm.codice_prod == "ZEF70"
    assert len(fm.comandi_log) == 7
    assert len(fm.server_codes) == 6


def test_load_wrapped_jsonmap(synthetic_filemap):
    import json

    wrapped = json.dumps({"JsonMap": json.dumps(synthetic_filemap)})
    fm = load_json(wrapped)
    assert fm.codice_prod == "ZEF70"


def test_rejects_invalid_json():
    with pytest.raises(FilemapValidationError):
        load_json("{not json")


def test_rejects_missing_comandi_log():
    with pytest.raises(FilemapValidationError):
        parse({"comunicazione": "2ways"})


def test_rejects_bad_family():
    with pytest.raises(FilemapValidationError):
        parse({"comunicazione": "mystery", "comandi_log": [{"comando": "X"}]})


def test_unknown_fields_retained(synthetic_filemap):
    data = dict(synthetic_filemap)
    data["brand_new_field"] = {"nested": True}
    fm = parse(data)
    assert fm.extra["brand_new_field"] == {"nested": True}


def test_optional_nested_fields_tolerated(synthetic_filemap):
    data = dict(synthetic_filemap)
    data["gest_termostati"] = [{"cod": "t1"}]  # no lett_term etc.
    fm = parse(dict(data))
    assert fm.gest_termostati[0]["cod"] == "t1"


def test_non_dict_entries_skipped(synthetic_filemap):
    data = dict(synthetic_filemap)
    data["comandi_menu"] = ["not-a-dict", {"ok": 1}]
    fm = parse(data)
    assert fm.comandi_menu == [{"ok": 1}]


class TestCapabilities:
    def test_allowlist(self, synthetic_filemap):
        fm = parse(synthetic_filemap)
        caps = capabilities_from_filemap(fm)
        labels = {c.label for c in caps}
        # allowlisted monitoring params present
        assert "76_Temperatura fumi" in labels
        assert "6_Temperatura ambiente" in labels
        # state/error/main always present
        assert any(c.kind == "state" for c in caps)
        assert any(c.kind == "error" for c in caps)
        # unblock/safety never exposed
        assert not any("Sblocco" in l for l in labels)
        # non-excluded vendor registers are exposed as generic parameters
        assert "999_Mistero" in labels
        assert any(c.kind == "parameter" and c.label == "999_Mistero" for c in caps)
        # non-server entries not exposed
        assert "124_Rotazione" not in labels

    def test_redaction(self, synthetic_filemap):
        fm = parse(synthetic_filemap)
        view = redact_filemap(fm)
        assert view["codice_prod"] == "<redacted>"
        assert "ZEF70" not in str(view)
