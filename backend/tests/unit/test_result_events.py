import pytest

from lab.search.result_events import require_supported_version


def test_result_pointer_rejects_unsupported_version() -> None:
    assert require_supported_version("ResultCommitted", 1) is None
    with pytest.raises(ValueError, match="unsupported result event"):
        require_supported_version("ResultCommitted", 2)
    with pytest.raises(ValueError, match="unsupported result event"):
        require_supported_version("OtherEvent", 1)
