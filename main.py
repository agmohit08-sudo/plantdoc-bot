"""
main.py
FastAPI webhook server for PlantDoc WhatsApp bot.

Conversation flow:
  1. User sends 1–3 plant photos  →  bot collects them
  2. User types 'analyze'         →  bot asks for city (if unknown)
  3. User types city name         →  bot fetches weather + runs Claude analysis
  4. Bot replies with diagnosis   →  images cleared, city remembered

Commands:
  analyze  → trigger diagnosis
  reset    → clear everything and start over
  help     → show instructions
"""

import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse

load_dotenv()

from plant_analyzer import analyze_plant
from session_manager import SessionManager
from whatsapp_client import download_media, get_media_url, send_message

# ── App & shared state ────────────────────────────────────────────────────────

sessions = SessionManager()

VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "plantbot_verify_token")

HELP_TEXT = (
    "🌿 *PlantDoc Bot*\n\n"
    "Send me 1–3 photos of your plant (leaves, stem, overall view) "
    "and I'll diagnose its health based on your local weather.\n\n"
    "*Commands:*\n"
    "• Send photos → I'll collect them (up to 3)\n"
    "• *analyze* → Run diagnosis\n"
    "• *reset* → Start over\n"
    "• *help* → Show this message\n\n"
    "_Tip: More angles = better diagnosis!_"
)

# ── FastAPI app ───────────────────────────────────────────────────────────────

app = FastAPI(title="PlantDoc WhatsApp Bot")


# ── Webhook verification (GET) ────────────────────────────────────────────────

@app.get("/webhook")
async def verify_webhook(request: Request):
    """Meta calls this once to verify ownership of the webhook URL."""
    params = dict(request.query_params)
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge", "")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        print("[Webhook] Verified successfully.")
        return PlainTextResponse(challenge)

    raise HTTPException(status_code=403, detail="Verification failed")


# ── Webhook events (POST) ─────────────────────────────────────────────────────

@app.post("/webhook")
async def handle_webhook(request: Request):
    """Receive WhatsApp message events from Meta."""
    body = await request.json()

    try:
        value = body["entry"][0]["changes"][0]["value"]

        # Ignore delivery receipts / status updates
        if "messages" not in value:
            return {"status": "ok"}

        message = value["messages"][0]
        phone: str = message["from"]
        msg_type: str = message["type"]

        if msg_type == "image":
            await _handle_image(phone, message)
        elif msg_type == "text":
            text = message["text"]["body"].strip()
            await _handle_text(phone, text)
        # Ignore other types (audio, video, etc.) silently

    except (KeyError, IndexError) as e:
        print(f"[Webhook] Unexpected payload shape: {e}")

    return {"status": "ok"}


# ── Message handlers ──────────────────────────────────────────────────────────

async def _handle_image(phone: str, message: dict) -> None:
    session = sessions.get(phone)

    if len(session.images) >= 3:
        await send_message(
            phone,
            "You've already sent 3 photos 📸\n\n"
            "Type *analyze* to get your plant diagnosis, or *reset* to start over.",
        )
        return

    media_id: str = message["image"]["id"]
    session.images.append(media_id)
    count = len(session.images)

    if count == 1:
        await send_message(
            phone,
            f"📸 Photo 1 received!\n\n"
            f"Send up to 2 more photos (different angles help), "
            f"then type *analyze* when ready.",
        )
    elif count == 2:
        await send_message(
            phone,
            f"📸 Photo 2 received! You can send 1 more or type *analyze* now.",
        )
    else:  # 3
        await send_message(
            phone,
            "📸 Got all 3 photos! Type *analyze* to run the diagnosis.",
        )


async def _handle_text(phone: str, text: str) -> None:
    session = sessions.get(phone)
    lower = text.lower()

    # ── Global commands ───────────────────────────────────────────────────────
    if lower == "reset":
        sessions.full_reset(phone)
        await send_message(
            phone,
            "✅ Reset done! Send me plant photos whenever you're ready.",
        )
        return

    if lower == "help":
        await send_message(phone, HELP_TEXT)
        return

    # ── City collection ───────────────────────────────────────────────────────
    if session.state == "awaiting_city":
        # Accept whatever the user typed as their city
        city = text.strip().title()
        session.city = city
        session.state = "idle"
        await send_message(
            phone,
            f"📍 Got it — *{city}*. Fetching weather and analyzing your plant... "
            f"this takes ~20 seconds 🌱",
        )
        await _run_analysis(phone)
        return

    # ── Analyze command ───────────────────────────────────────────────────────
    if lower == "analyze":
        if not session.images:
            await send_message(
                phone,
                "Please send 1–3 photos of your plant first, then type *analyze*.",
            )
            return

        if not session.city:
            session.state = "awaiting_city"
            await send_message(
                phone,
                "📍 What's your city? (e.g. *Delhi*, *Mumbai*, *Bangalore*, *Pune*)\n\n"
                "_I use this to factor in your local weather._",
            )
            return

        await send_message(
            phone,
            f"🔍 Analyzing {len(session.images)} photo(s) with *{session.city}* "
            f"weather... this takes ~20 seconds.",
        )
        await _run_analysis(phone)
        return

    # ── Default / greeting ────────────────────────────────────────────────────
    await send_message(phone, HELP_TEXT)


# ── Analysis orchestration ────────────────────────────────────────────────────

async def _run_analysis(phone: str) -> None:
    session = sessions.get(phone)

    try:
        # Download all queued images
        image_data_list: list[tuple[bytes, str]] = []
        for media_id in session.images:
            url = await get_media_url(media_id)
            raw_bytes, mime_type = await download_media(url)
            image_data_list.append((raw_bytes, mime_type))

        # Run Claude vision analysis
        result = await analyze_plant(image_data_list, session.city)

        # Send result
        await send_message(phone, result)

        # Clear images but keep city (so next analysis skips the city question)
        sessions.reset_images(phone)

        await send_message(
            phone,
            "Send new plant photos whenever you need another checkup! 🌿",
        )

    except Exception as e:
        print(f"[Analysis] Error for {phone}: {e}")
        await send_message(
            phone,
            "Something went wrong during analysis. Please try again in a moment.",
        )


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/")
async def health_check():
    return {"status": "PlantDoc bot is running 🌱"}


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
