from fastapi import APIRouter, Request, HTTPException
import httpx
import uuid
from gateway.config import BACKEND_URL
from utils.crypto_utils import (
    generate_keypair, encapsulate, decapsulate, derive_session_key,
    encrypt_payload, decrypt_payload, get_pqc_mode, get_kem_algorithm,
    verify_shared_secrets
)
from utils.logger import get_logger, get_logs

router = APIRouter()
logger = get_logger("gateway")


@router.get("/logs")
async def read_logs(limit: int = 20):
    safe_limit = max(1, min(limit, 50))
    return get_logs(safe_limit)


@router.post("/proxy")
async def proxy_request(request: Request):
    req_id = str(uuid.uuid4())
    pqc_mode_str = get_pqc_mode()
    kem_algorithm = get_kem_algorithm()
    
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
        
    try:
        # Step 2: PQ Key Exchange (Simulating client & server tunnel locally)
        public_key, private_key = generate_keypair()
        ciphertext, server_shared_secret = encapsulate(public_key)
        client_shared_secret = decapsulate(ciphertext, private_key)
        verify_shared_secrets(server_shared_secret, client_shared_secret)
        
        # Step 3 & 4: Derive AES session key
        session_key = derive_session_key(client_shared_secret)
        
        # Step 5: Encrypt payload
        encrypted_data = encrypt_payload(payload, session_key)
        encrypted_size = len(str(encrypted_data)) # rough approximation of size
        
        # Step 6: Decrypt payload (Simulating tunnel termination at backend/gateway)
        decrypted_payload = decrypt_payload(encrypted_data, session_key)
        
        # Step 7 & 8: Forward via httpx and receive response
        async with httpx.AsyncClient() as client:
            resp = await client.post(f"{BACKEND_URL}/test", json=decrypted_payload)
            target_status = resp.status_code
            target_resp = resp.json()
            
        # Step 10: Log metadata using structured JSON
        logger.info(
            "Proxy request processed successfully",
            extra={
                "request_id": req_id,
                "pqc_mode": pqc_mode_str,
                "kem_algorithm": kem_algorithm,
                "encrypted_payload_size": encrypted_size,
                "response_status": target_status
            }
        )
        
        # Step 9: Return response to client
        return {
            "metadata": {
                "request_id": req_id,
                "pqc_mode": pqc_mode_str,
                "kem_algorithm": kem_algorithm,
                "encrypted_payload_size": encrypted_size,
                "status": target_status,
                "visual_data": {
                    "public_key": str(len(public_key)) + " bytes",
                    "ciphertext": str(len(ciphertext)) + " bytes",
                    "encrypted_data": encrypted_data["ciphertext"][:20] + "..."
                }
            },
            "backend_response": target_resp
        }
    except Exception as e:
        logger.error(
            f"Error during proxy: {str(e)}",
            extra={
                "request_id": req_id,
                "pqc_mode": pqc_mode_str,
                "kem_algorithm": kem_algorithm,
                "response_status": 500
            }
        )
        raise HTTPException(status_code=500, detail="Proxy forwarding failed")
