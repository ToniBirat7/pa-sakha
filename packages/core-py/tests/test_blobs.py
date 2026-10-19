from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import boto3
import pytest
from moto import mock_aws
from mypy_boto3_s3 import S3Client

from pa_sakha_core.blobs import DELETE_BATCH, S3BlobStore, create_blob_store
from pa_sakha_core.documents import BlobStore, LocalBlobStore
from pa_sakha_core.settings import Settings

BUCKET = "pa-sakha-test-blobs"


@pytest.fixture
def s3(monkeypatch: pytest.MonkeyPatch) -> Iterator[S3Client]:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        client: S3Client = boto3.client("s3")  # pyright: ignore[reportUnknownMemberType]
        client.create_bucket(
            Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "ap-south-1"}
        )
        yield client


@pytest.fixture(params=["local", "s3"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> BlobStore:
    if request.param == "local":
        return LocalBlobStore(tmp_path)
    return S3BlobStore(request.getfixturevalue("s3"), BUCKET)


def test_both_stores_keep_and_list_the_same_way(store: BlobStore) -> None:
    user = uuid4()
    store.put(f"{user}/a", b"one")
    store.put(f"{user}/b", b"two")
    store.put("erased/x", b"gone")
    store.put("undone/y", b"gone")
    assert store.get(f"{user}/a") == b"one"
    assert store.keys("erased/") == ["erased/x"]
    assert store.keys(f"{user}/") == [f"{user}/a", f"{user}/b"]
    assert store.file_users() == [user]
    assert [item.key for item in store.objects(f"{user}/")] == [f"{user}/a", f"{user}/b"]
    assert all(item.modified_at.utcoffset() == timedelta(0) for item in store.objects(f"{user}/"))

    store.delete(f"{user}/a")
    store.delete(f"{user}/a")  # deleting what is not there is not an error
    with pytest.raises(FileNotFoundError):
        store.get(f"{user}/a")

    store.delete_user(user)
    assert store.keys(f"{user}/") == []
    assert store.keys("erased/") == ["erased/x"]
    assert store.keys("undone/") == ["undone/y"]


def test_delete_user_takes_more_than_one_batch(s3: S3Client) -> None:
    store = S3BlobStore(s3, BUCKET)
    user = uuid4()
    for number in range(DELETE_BATCH + 5):
        store.put(f"{user}/{number:05}", b"x")
    store.delete_user(user)
    assert store.keys(f"{user}/") == []


def staging(**values: object) -> Settings:
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="staging",
        auth_mode="workos",
        workos_api_key="k",
        workos_client_id="c",
        cookie_secret="x" * 44,
        **values,  # pyright: ignore[reportArgumentType]
    )


def test_staging_will_not_start_on_a_disk(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="BLOB_BUCKET"):
        create_blob_store(staging(blob_dir=tmp_path))
    local = Settings(_env_file=None, environment="local", blob_dir=tmp_path)  # pyright: ignore[reportCallIssue]
    assert isinstance(create_blob_store(local), LocalBlobStore)


def test_a_bucket_setting_picks_the_bucket(s3: S3Client) -> None:
    made = create_blob_store(staging(blob_bucket=BUCKET))
    assert isinstance(made, S3BlobStore)
    made.put("erased/y", b"1")
    assert made.keys("erased/") == ["erased/y"]
