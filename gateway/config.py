import os

USE_REAL_PQC = True
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8001")
GATEWAY_PORT = int(os.getenv("GATEWAY_PORT", "8000"))
