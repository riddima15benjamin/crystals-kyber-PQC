# Quantum-Safe API Gateway

Post-Quantum Secure Proxy for API Communication

## Overview

Quantum-Safe API Gateway is a FastAPI-based proxy that demonstrates how Post-Quantum Cryptography (PQC) can be introduced into an API gateway pattern without changing the backend service contract.

The system accepts JSON requests from a developer-facing frontend, performs a local Key Encapsulation Mechanism (KEM) exchange using ML-KEM (CRYSTALS-Kyber) when available, derives an AES-256-GCM session key, encrypts and decrypts the payload inside the gateway boundary, and forwards the recovered request body to a backend API.

This project focuses on the transition problem created by quantum attacks against RSA and elliptic-curve cryptography. A sufficiently capable cryptographically relevant quantum computer would threaten widely deployed public-key algorithms based on integer factorization and discrete logarithms. ML-KEM is a lattice-based KEM selected by NIST for post-quantum key establishment and is the core PQC primitive modeled in this gateway.

The implementation is intentionally structured as a gateway because many production systems adopt cryptographic controls incrementally at service boundaries before deeper protocol or client changes are feasible.

## Architecture

```text
Client / Frontend  ->  Quantum-Safe Gateway  ->  Backend Service
```

### Client

The frontend is a vanilla JavaScript developer console. It provides:

- JSON request editing
- request execution against the gateway
- pipeline progress visualization
- response metadata
- structured log polling from the gateway

### Gateway

The gateway is the cryptographic and proxy boundary. It exposes:

- `POST /proxy` for secure request forwarding
- `GET /logs` for recent structured gateway logs

For each proxied request, the gateway:

- generates or simulates a KEM keypair
- encapsulates and decapsulates a shared secret
- derives a 256-bit AES session key using HKDF-SHA256
- encrypts the request body with AES-256-GCM
- decrypts the payload at the gateway boundary
- forwards the plaintext JSON to the backend service
- returns backend response data plus request metadata

### Backend

The backend is a simple FastAPI service exposing `POST /test`. It receives the JSON body forwarded by the gateway and returns a confirmation response. The backend does not implement cryptographic operations directly; this keeps the gateway responsibility explicit.

## Cryptographic Design

### Key Exchange

The gateway uses ML-KEM-512, also known through its CRYSTALS-Kyber lineage, through `oqs-python` when the Open Quantum Safe backend is available.

The KEM flow is:

1. Generate a KEM public key and private key.
2. Encapsulate a shared secret using the public key.
3. Produce a KEM ciphertext and encapsulated shared secret.
4. Decapsulate the ciphertext using the private key.
5. Verify that the encapsulated and decapsulated shared secrets match.

The implementation attempts the following KEM identifiers:

- `ML-KEM-512`
- `Kyber512`

This supports both newer ML-KEM naming and earlier Kyber naming used by some liboqs builds.

If `oqs-python` or the liboqs backend is unavailable, the project falls back to a simulated KEM path. The fallback exists for local development reliability and does not provide real post-quantum security.

### Encryption

After KEM shared secret establishment, the gateway derives a symmetric encryption key:

- KDF: HKDF
- Hash function: SHA-256
- Output length: 32 bytes
- Resulting key: AES-256 key
- HKDF context string: `pqc-gateway-session-key`

The request payload is encrypted using AES-256-GCM:

- 256-bit symmetric key
- 96-bit random nonce
- authenticated encryption with integrity protection
- JSON payload serialized to UTF-8 before encryption
- nonce and ciphertext encoded using Base64

AES-GCM provides confidentiality and authentication for the encrypted payload inside the gateway processing flow.

### Security Properties

ML-KEM is designed as an IND-CCA2-secure Key Encapsulation Mechanism. In this project, it is used to model post-quantum key establishment for a per-request session key.

The gateway generates fresh key material per request, which gives the design conceptual forward-secrecy properties at the request level: compromise of one derived session key does not directly reveal session keys from other requests. This is a prototype-level property of the demonstrated flow, not a replacement for a formally analyzed transport protocol.

## Request Flow

1. Client sends a JSON request to `POST /proxy`.
2. Gateway creates a request identifier.
3. Gateway performs ML-KEM keypair generation when real PQC is available.
4. Gateway encapsulates a shared secret using the KEM public key.
5. Gateway decapsulates the KEM ciphertext using the KEM private key.
6. Gateway verifies that both shared secrets match.
7. Gateway derives a 256-bit AES key using HKDF-SHA256.
8. Gateway encrypts the JSON payload using AES-256-GCM.
9. Gateway decrypts the payload at the gateway boundary.
10. Gateway forwards the decrypted JSON to the backend service.
11. Backend processes the request and returns a JSON response.
12. Gateway records structured metadata and returns the backend response to the client.

## Project Structure

```text
.
|-- backend/
|   `-- main.py              # Backend API service exposing POST /test
|-- frontend/
|   |-- index.html           # Developer console UI
|   |-- script.js            # Request execution, logs polling, UI state
|   `-- style.css            # Dark developer-tool styling
|-- gateway/
|   |-- config.py            # Gateway and backend configuration
|   |-- main.py              # FastAPI gateway application and CORS
|   `-- routes.py            # /proxy and /logs endpoints
|-- utils/
|   |-- crypto_utils.py      # KEM, HKDF, AES-GCM utilities
|   `-- logger.py            # Structured logging and in-memory log store
|-- requirements.txt
`-- README.md
```

## Installation and Setup

### 1. Clone the repository

```bash
git clone <repository-url>
cd qcc
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

The project attempts to use `oqs-python` for real ML-KEM execution. If the Open Quantum Safe backend cannot be loaded in the local environment, the gateway falls back to simulated PQC mode so the full request path remains runnable.

### 3. Run the backend service

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8001 --reload
```

### 4. Run the gateway

```bash
uvicorn gateway.main:app --host 0.0.0.0 --port 8000 --reload
```

### 5. Run the frontend

```bash
cd frontend
python -m http.server 3000
```

Open:

```text
http://localhost:3000
```

## Usage

Use the frontend JSON editor or send a request directly to the gateway.

Example payload:

```json
{
  "user": "alice",
  "action": "transfer_funds",
  "amount": 1000
}
```

Direct API request:

```bash
curl -X POST http://localhost:8000/proxy \
  -H "Content-Type: application/json" \
  -d '{"user":"alice","action":"transfer_funds","amount":1000}'
```

Example response shape:

```json
{
  "metadata": {
    "request_id": "c8447...",
    "pqc_mode": "REAL (Kyber ML-KEM)",
    "kem_algorithm": "ML-KEM-512",
    "encrypted_payload_size": 151,
    "status": 200
  },
  "backend_response": {
    "message": "Successfully processed by SECURE backend!",
    "received": {
      "user": "alice",
      "action": "transfer_funds",
      "amount": 1000
    }
  }
}
```

Recent gateway logs can be queried with:

```bash
curl http://localhost:8000/logs
```
## Author / Credits

Built as a technical prototype for exploring Post-Quantum Cryptography in API gateway architectures.
Contact the author here: riddima15benjamin@gmail.com

Core cryptographic concepts:

- ML-KEM (CRYSTALS-Kyber)
- Key Encapsulation Mechanism
- AES-256-GCM
- HKDF-SHA256
- Open Quantum Safe
