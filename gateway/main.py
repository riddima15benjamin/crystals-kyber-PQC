from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from gateway.routes import router

app = FastAPI(title="Quantum-Safe API Gateway")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
