"""The Supervisor client the bootstrap relies on, checked against the real
library Home Assistant ships (aiohasupervisor).

The unit tests fake the client. This pins the parts of the real one those
fakes assume: where get_supervisor_client lives, the three calls the
bootstrap makes, the name of the "not installed" error, and that a request
timeout is a TimeoutError. No Supervisor is contacted.
"""
import inspect

import pytest

aiohasupervisor = pytest.importorskip("aiohasupervisor")


def test_home_assistant_provides_the_client():
    from homeassistant.components import hassio
    assert callable(hassio.get_supervisor_client)


def test_the_calls_the_bootstrap_makes_exist():
    client = aiohasupervisor.SupervisorClient("http://localhost", "unused")
    for call in (client.addons.addon_info, client.addons.start_addon,
                 client.store.install_addon):
        assert inspect.iscoroutinefunction(call), call
        assert next(iter(inspect.signature(call).parameters)) == "addon"


def test_the_errors_the_bootstrap_tells_apart():
    from aiohasupervisor.exceptions import (SupervisorNotFoundError,
                                            SupervisorTimeoutError)
    assert SupervisorNotFoundError.__name__ == "SupervisorNotFoundError"
    assert issubclass(SupervisorTimeoutError, TimeoutError)
