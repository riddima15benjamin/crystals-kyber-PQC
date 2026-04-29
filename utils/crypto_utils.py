import os
import json
import base64
import importlib.metadata
import importlib.util
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from gateway.config import USE_REAL_PQC
from utils.logger import get_logger

logger = get_logger("crypto_utils")

try:
    import oqs
    OQS_IMPORT_ERROR = None
    PQC_AVAILABLE = True
except Exception as exc:
    oqs = None
    OQS_IMPORT_ERROR = repr(exc)
    PQC_AVAILABLE = False

KEM_CANDIDATES = ("ML-KEM-512", "Kyber512")
SIMULATED_KEM_NAME = "SIMULATED-KEM"
_SELECTED_KEM_NAME = None
_PQC_MODE_LOGGED = False

def _installed_distribution(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None

def get_oqs_diagnostics():
    """Returns explicit diagnostics for oqs-python and the liboqs backend."""
    package_versions = {
        "liboqs-python": _installed_distribution("liboqs-python"),
        "oqs-python": _installed_distribution("oqs-python"),
        "oqs": _installed_distribution("oqs"),
    }
    module_spec_available = importlib.util.find_spec("oqs") is not None
    installed = module_spec_available or any(package_versions.values())
    backend_available = False
    enabled_kems = []
    oqs_version = None
    oqs_python_version = None

    if PQC_AVAILABLE:
        backend_available = True
        enabled_kems = _get_enabled_kem_mechanisms()
        oqs_version = _safe_call("oqs_version")
        oqs_python_version = _safe_call("oqs_python_version")

    return {
        "oqs_installed": installed,
        "oqs_module_available": module_spec_available,
        "package_versions": package_versions,
        "liboqs_backend_available": backend_available,
        "import_error": OQS_IMPORT_ERROR,
        "enabled_kem_mechanisms": enabled_kems,
        "selected_kem_algorithm": get_kem_algorithm(),
        "pqc_mode": get_pqc_mode(),
        "oqs_version": oqs_version,
        "oqs_python_version": oqs_python_version,
    }

def _safe_call(function_name):
    if not PQC_AVAILABLE or not hasattr(oqs, function_name):
        return None
    try:
        return getattr(oqs, function_name)()
    except Exception as exc:
        return f"unavailable: {exc}"

def _get_enabled_kem_mechanisms():
    if not PQC_AVAILABLE:
        return []

    for function_name in ("get_enabled_kem_mechanisms", "get_enabled_KEM_mechanisms"):
        if hasattr(oqs, function_name):
            try:
                return list(getattr(oqs, function_name)())
            except Exception as exc:
                logger.warning(f"Unable to enumerate oqs KEM mechanisms: {exc}")
                return []

    return []

def _select_kem_algorithm():
    enabled_kems = _get_enabled_kem_mechanisms()

    if enabled_kems:
        for candidate in KEM_CANDIDATES:
            if candidate in enabled_kems:
                return candidate
        raise RuntimeError(
            "oqs is available, but none of the supported Kyber/ML-KEM "
            f"mechanisms are enabled. Tried: {', '.join(KEM_CANDIDATES)}"
        )

    for candidate in KEM_CANDIDATES:
        try:
            with oqs.KeyEncapsulation(candidate):
                return candidate
        except Exception:
            continue

    raise RuntimeError(
        "oqs is available, but no supported Kyber/ML-KEM mechanism could be initialized. "
        f"Tried: {', '.join(KEM_CANDIDATES)}"
    )

def get_kem_algorithm():
    global _SELECTED_KEM_NAME

    if not (USE_REAL_PQC and PQC_AVAILABLE):
        return SIMULATED_KEM_NAME

    if _SELECTED_KEM_NAME is None:
        _SELECTED_KEM_NAME = _select_kem_algorithm()

    return _SELECTED_KEM_NAME

def get_pqc_mode():
    if USE_REAL_PQC and PQC_AVAILABLE:
        return "REAL (Kyber ML-KEM)"
    return "SIMULATED"

def log_pqc_mode():
    global _PQC_MODE_LOGGED

    if _PQC_MODE_LOGGED:
        return

    logger.info(f"PQC Mode: {get_pqc_mode()}")
    _PQC_MODE_LOGGED = True

if USE_REAL_PQC and not PQC_AVAILABLE:
    logger.warning("oqs-python not available, falling back to simulated PQC")
    if OQS_IMPORT_ERROR:
        logger.warning(f"oqs import diagnostic: {OQS_IMPORT_ERROR}")

log_pqc_mode()

def generate_keypair():
    """Generates a keypair using either Real Kyber or Simulation."""
    if USE_REAL_PQC and PQC_AVAILABLE:
        kem_algorithm = get_kem_algorithm()
        with oqs.KeyEncapsulation(kem_algorithm) as kem:
            public_key = kem.generate_keypair()
            private_key = kem.export_secret_key()
            return public_key, private_key
    else:
        # Simulation: Just return random bytes as dummy keys
        return os.urandom(32), os.urandom(32)

def encapsulate(public_key):
    """Encapsulates a shared secret."""
    if USE_REAL_PQC and PQC_AVAILABLE:
        kem_algorithm = get_kem_algorithm()
        with oqs.KeyEncapsulation(kem_algorithm) as kem:
            ciphertext, shared_secret = kem.encap_secret(public_key)
            return ciphertext, shared_secret
    else:
        # Simulation: generate a random shared secret and a pseudo-ciphertext
        # We need a way for decapsulate to "know" the shared secret in simulation, 
        # so we will just emit the shared_secret as the dummy ciphertext.
        shared_secret = os.urandom(32)
        return shared_secret, shared_secret 

def decapsulate(ciphertext, private_key):
    """Decapsulates to recover shared secret."""
    if USE_REAL_PQC and PQC_AVAILABLE:
        kem_algorithm = get_kem_algorithm()
        with oqs.KeyEncapsulation(kem_algorithm, private_key) as kem:
            shared_secret = kem.decap_secret(ciphertext)
            return shared_secret
    else:
        # Simulation: extract the secret we embedded in ciphertext
        return ciphertext

def verify_shared_secrets(encapsulated_secret, decapsulated_secret):
    """Raises if the KEM shared secret verification fails."""
    if encapsulated_secret != decapsulated_secret:
        raise RuntimeError("PQC KEM shared secret verification failed")
    return True

def derive_session_key(shared_secret):
    """Derives a 256-bit AES key from the shared secret."""
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"pqc-gateway-session-key",
    )
    return hkdf.derive(shared_secret)

def encrypt_payload(data: dict, session_key: bytes) -> dict:
    """Encrypts JSON dictionary into AES-GCM ciphertext."""
    aesgcm = AESGCM(session_key)
    nonce = os.urandom(12)
    payload_bytes = json.dumps(data).encode('utf-8')
    ciphertext = aesgcm.encrypt(nonce, payload_bytes, None)
    
    return {
        "nonce": base64.b64encode(nonce).decode('utf-8'),
        "ciphertext": base64.b64encode(ciphertext).decode('utf-8')
    }

def decrypt_payload(encrypted_data: dict, session_key: bytes) -> dict:
    """Decrypts AES-GCM ciphertext back into JSON dictionary."""
    aesgcm = AESGCM(session_key)
    nonce = base64.b64decode(encrypted_data["nonce"])
    ciphertext = base64.b64decode(encrypted_data["ciphertext"])
    
    payload_bytes = aesgcm.decrypt(nonce, ciphertext, None)
    return json.loads(payload_bytes.decode('utf-8'))
