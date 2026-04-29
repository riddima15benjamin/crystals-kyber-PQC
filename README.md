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

## Features

- Post-Quantum Key Exchange using ML-KEM (CRYSTALS-Kyber) through Open Quantum Safe
- AES-256-GCM authenticated encryption for request payload protection inside the gateway flow
- HKDF-SHA256 session key derivation from KEM shared secrets
- Transparent API proxying from gateway to backend
- Fallback-safe development mode when `oqs-python` is unavailable
- Structured JSON logging with bounded in-memory retention
- `GET /logs` endpoint for recent gateway activity
- Developer UI dashboard with request editor, pipeline state, metadata, logs, and response view
- CORS-enabled gateway for local frontend development

## Tech Stack

- Python
- FastAPI
- Uvicorn
- httpx
- cryptography
- oqs-python
- Open Quantum Safe / liboqs
- Vanilla JavaScript
- HTML and CSS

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

## Demo Notes

The gateway reports whether it is using real or simulated PQC:

- `REAL (Kyber ML-KEM)` means `oqs-python` and the liboqs backend are available.
- `SIMULATED` means the gateway is using the fallback KEM path.

The selected KEM algorithm is returned in response metadata as `kem_algorithm`.

Expected real-mode values include:

- `ML-KEM-512`
- `Kyber512`

Fallback mode returns:

- `SIMULATED-KEM`

To verify ML-KEM is active, run the gateway and inspect:

- gateway startup logs
- `/proxy` response metadata
- `/logs` structured log entries
- frontend metadata panel

## Limitations

This project is a gateway-level prototype, not a production cryptographic transport.

Important limitations:

- It is not end-to-end encryption between browser and backend.
- The gateway terminates the encrypted payload and forwards plaintext JSON to the backend.
- It does not replace TLS.
- It does not implement certificate authentication, identity binding, replay protection, or authorization.
- The simulated KEM fallback does not provide post-quantum security.
- The in-memory log store is process-local and not suitable for distributed deployment.
- The request encryption flow is local to the gateway process and is intended for architecture demonstration, observability, and experimentation.

In a production system, this design would need to be integrated with a formally specified transport protocol, authenticated service identity, operational key management, persistent observability, and TLS or post-quantum TLS.

## Future Improvements

- Implement full client-to-gateway PQC key establishment instead of local gateway simulation.
- Integrate post-quantum or hybrid TLS once supported by the target runtime and deployment platform.
- Add hybrid key establishment combining classical ECDHE with ML-KEM.
- Add authenticated client identity and request signing.
- Add replay protection and request freshness checks.
- Add persistent structured logging through OpenTelemetry or a log aggregation system.
- Add performance benchmarking for ML-KEM, HKDF, AES-256-GCM, and gateway latency.
- Add integration tests for real and fallback PQC paths.
- Add deployment profiles for containerized local and cloud environments.

## Why This Project Matters

Post-Quantum Cryptography adoption is an engineering migration problem as much as it is a cryptographic one. Existing API systems depend heavily on classical public-key cryptography, especially RSA and elliptic-curve schemes, which are vulnerable to future cryptographically relevant quantum computers.

Real systems will need transition architectures that allow teams to introduce PQC incrementally, observe behavior, measure performance, and understand operational tradeoffs before replacing transport and identity layers. A gateway is a practical place to study those concerns because it sits at a natural boundary between clients and backend services.

This project demonstrates:

- how ML-KEM can be introduced into an API request path
- how a KEM-derived shared secret can feed AES-256-GCM encryption
- how cryptographic metadata can be exposed without changing backend behavior
- how developer tooling can make PQC behavior visible during integration

The value is not only in the cryptographic primitives, but in showing how they fit into service-oriented application architecture.

## Author / Credits

Built as a technical prototype for exploring Post-Quantum Cryptography in API gateway architectures.

Core cryptographic concepts:

- ML-KEM (CRYSTALS-Kyber)
- Key Encapsulation Mechanism
- AES-256-GCM
- HKDF-SHA256
- Open Quantum Safe
