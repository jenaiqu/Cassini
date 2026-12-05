from dataclasses import FrozenInstanceError

import pytest

from cassini.contracts import ModelResponse, Usage
from cassini.runtime_contracts import Interaction, Outcome


def test_runtime_records_reuse_the_model_response():
    request = Interaction("hello", "chat")
    response = ModelResponse("hi", Usage(1, 1), "local", "m")
    assert Outcome("c", response=response).response is response
    assert request.conversation_id is None
    with pytest.raises(FrozenInstanceError):
        request.text = "changed"
