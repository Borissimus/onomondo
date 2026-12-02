import argparse
import stat

import pytest

from tools.common import read_api_key, write_private_json


class ToolFailure(RuntimeError):
    pass


def test_api_key_file_takes_precedence_and_is_validated(tmp_path, monkeypatch):
    key_file = tmp_path / "key"
    key_file.write_text("file-secret\n")
    monkeypatch.setenv("ONOMONDO_API_KEY", "environment-secret")
    args = argparse.Namespace(api_key_file=str(key_file))

    assert read_api_key(args, ToolFailure) == "file-secret"

    key_file.write_text("invalid secret")
    with pytest.raises(ToolFailure, match="missing_or_invalid_api_key"):
        read_api_key(args, ToolFailure)


def test_private_json_permissions_and_exclusive_archive(tmp_path):
    output = tmp_path / "report.json"
    write_private_json(output, {"status": "done"}, exclusive=True)

    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert output.read_text() == '{\n  "status": "done"\n}\n'

    with pytest.raises(FileExistsError):
        write_private_json(output, {"status": "replaced"}, exclusive=True)
    assert '"done"' in output.read_text()
