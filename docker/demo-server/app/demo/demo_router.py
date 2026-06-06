"""Demo Router - simple endpoints"""
from fastapi import APIRouter
demo_router = APIRouter()

@demo_router.get("/status")
async def demo_status():
    return {"status": "running", "version": "4.2.1"}
