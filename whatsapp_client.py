"""
whatsapp_client.py
Handles all communication with the Meta WhatsApp Cloud API.
"""

import os
import httpx

WHATSAPP_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN")
PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
API_VERSION = "v20.0"
BASE_URL = f"https://graph.facebook.com/{API_VERSION}"


async def send_message(to: str, text: str) -> None:
    """Send a plain-text WhatsApp message to a phone number."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{BASE_URL}/{PHONE_NUMBER_ID}/messages",
            headers={
                "Authorization": f"Bearer {WHATSAPP_TOKEN}",
                "Content-Type": "application/json",
            },
            json={
                "messaging_product": "whatsapp",
                "to": to,
                "type": "text",
                "text": {"body": text, "preview_url": False},
            },
            timeout=15,
        )
        if response.status_code not in (200, 201):
            print(f"[WhatsApp] Failed to send message: {response.text}")


async def get_media_url(media_id: str) -> str:
    """Resolve a WhatsApp media ID to a downloadable URL."""
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{BASE_URL}/{media_id}",
            headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"},
            timeout=10,
        )
        response.raise_for_status()
        return response.json()["url"]


async def download_media(url: str) -> tuple[bytes, str]:
    """
    Download media bytes from a WhatsApp media URL.
    Returns (raw_bytes, mime_type).
    """
    async with httpx.AsyncClient() as client:
        response = await client.get(
            url,
            headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"},
            timeout=30,
        )
        response.raise_for_status()

        content_type = response.headers.get("content-type", "image/jpeg")
        if "png" in content_type:
            mime_type = "image/png"
        elif "webp" in content_type:
            mime_type = "image/webp"
        elif "gif" in content_type:
            mime_type = "image/gif"
        else:
            mime_type = "image/jpeg"

        return response.content, mime_type
