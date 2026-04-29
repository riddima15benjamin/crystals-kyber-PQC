from fastapi import FastAPI, Request

app = FastAPI()

@app.post("/test")
async def test_endpoint(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}
        
    return {
        "message": "Successfully processed by SECURE backend!",
        "received": data
    }
