"""Tests for the AWS secret server client lifecycle."""

import types

import pytest

from ox_secrets.core import aws


class FakeClient:
    """Stand-in for a boto3 client that records calls and close()."""

    def __init__(self):
        self.closed = False
        self.calls = []

    def get_secret_value(self, SecretId):
        self.calls.append(('get_secret_value', SecretId))
        return {'SecretString': '{"a": "b"}'}

    def get_parameter(self, Name):
        self.calls.append(('get_parameter', Name))
        return {'Parameter': {'Value': 'raw_value'}}

    def put_secret_value(self, **kwargs):
        self.calls.append(('put_secret_value', kwargs))
        return {}

    def put_parameter(self, **kwargs):
        self.calls.append(('put_parameter', kwargs))
        return {}

    def close(self):
        self.closed = True
        self.calls.append(('close',))


@pytest.fixture
def fake_boto3(monkeypatch):
    """Replace aws.boto3 with a fake that records every client created."""
    clients = []

    class FakeSession:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def client(self, service_name):
            client = FakeClient()
            client.service_name = service_name
            clients.append(client)
            return client

    fake = types.ModuleType('boto3')
    fake.Session = FakeSession
    monkeypatch.setattr(aws, 'boto3', fake, raising=False)
    return clients


def test_load_secret_from_aws_closes_client(fake_boto3):
    result = aws.AWSSecretServer.load_secret_from_aws('foo.json')
    assert result == {'a': 'b'}
    assert len(fake_boto3) == 1
    assert fake_boto3[0].closed


def test_load_secret_from_aws_ssm_closes_client(fake_boto3):
    result = aws.AWSSecretServer.load_secret_from_aws(
        'foo', service_name='ssm')
    assert result == {'foo': 'raw_value'}
    assert fake_boto3[0].closed


def test_load_secret_from_aws_closes_client_on_bad_service(fake_boto3):
    with pytest.raises(ValueError):
        aws.AWSSecretServer.load_secret_from_aws(
            'foo', service_name='bogus')
    assert fake_boto3[0].closed


def test_store_secrets_to_aws_closes_clients(fake_boto3):
    aws.AWSSecretServer.store_secrets_to_aws(
        {'c': 'd'}, 'foo.json')
    assert len(fake_boto3) == 2  # one for the read, one for the write
    assert all(client.closed for client in fake_boto3)


class LegacyClient:
    """Stand-in for an older boto3 client that has no close()."""

    def __init__(self):
        self.calls = []

    def get_secret_value(self, SecretId):
        self.calls.append(('get_secret_value', SecretId))
        return {'SecretString': '{"a": "b"}'}

    def put_secret_value(self, **kwargs):
        self.calls.append(('put_secret_value', kwargs))
        return {}


@pytest.fixture
def legacy_boto3(monkeypatch):
    """Replace aws.boto3 with a fake whose clients lack close()."""
    clients = []

    class FakeSession:
        def __init__(self, **kwargs):
            pass

        def client(self, service_name):
            client = LegacyClient()
            client.service_name = service_name
            clients.append(client)
            return client

    fake = types.ModuleType('boto3')
    fake.Session = FakeSession
    monkeypatch.setattr(aws, 'boto3', fake, raising=False)
    return clients


def test_load_secret_from_aws_without_client_close(legacy_boto3):
    result = aws.AWSSecretServer.load_secret_from_aws('foo.json')
    assert result == {'a': 'b'}
    assert len(legacy_boto3) == 1


def test_load_secret_from_aws_without_client_close_keeps_bad_service_error(
        legacy_boto3):
    with pytest.raises(ValueError):
        aws.AWSSecretServer.load_secret_from_aws(
            'foo', service_name='bogus')


def test_store_secrets_to_aws_without_client_close(legacy_boto3):
    aws.AWSSecretServer.store_secrets_to_aws(
        {'c': 'd'}, 'foo.json')
    assert len(legacy_boto3) == 2  # one for the read, one for the write
