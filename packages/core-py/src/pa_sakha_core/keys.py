import base64

from pa_sakha_core.crypto import KEY_BYTES, KeyWrapper, LocalKeyWrapper
from pa_sakha_core.settings import Settings


class RootKeyNotConfiguredError(RuntimeError):
    pass


def create_key_wrapper(settings: Settings) -> KeyWrapper:
    """Root key wrapper for data keys: local key in dev and test, KMS elsewhere (#18)."""
    if settings.environment in ("staging", "production"):
        raise RootKeyNotConfiguredError(
            f"{settings.environment} needs a KMS key wrapper (issue #18); a local root key is "
            "only for local and test environments"
        )
    if settings.local_root_key is None:
        raise RootKeyNotConfiguredError(
            "PA_SAKHA_LOCAL_ROOT_KEY is not set. Generate one with: "
            'python -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"'
        )
    root_key = base64.b64decode(settings.local_root_key.get_secret_value(), validate=True)
    if len(root_key) != KEY_BYTES:
        raise RootKeyNotConfiguredError("PA_SAKHA_LOCAL_ROOT_KEY must decode to 32 bytes")
    return LocalKeyWrapper(root_key)
