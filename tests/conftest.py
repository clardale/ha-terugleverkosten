import pytest


@pytest.fixture(autouse=True)
def eigen_integraties(request):
    # de database moet er zijn voordat Home Assistant start
    if "recorder_mock" in request.fixturenames:
        request.getfixturevalue("recorder_mock")
    request.getfixturevalue("enable_custom_integrations")
    yield
