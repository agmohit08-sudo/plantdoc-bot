"""
plant_analyzer.py
Uses Claude's vision capability to analyze plant photos and return
structured, actionable care advice calibrated to Indian conditions and live weather.
"""

import base64
import os
import anthropic
from weather import get_weather

# Use the async Anthropic client so we don't block FastAPI's event loop
_client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

MODEL = "claude-sonnet-4-6"  # Vision-capable, fast, cost-effective


def _build_prompt(num_images: int, city: str, weather_info: str) -> str:
    return f"""You are PlantDoc — an expert botanist, plant pathologist, and gardening advisor specialising in Indian home and garden plants.

You have been sent {num_images} photo(s) of a plant by someone in {city}, India.

═══════════════════════════════════════
CURRENT LOCAL WEATHER ({city.upper()}, INDIA)
═══════════════════════════════════════
{weather_info}

═══════════════════════════════════════
YOUR TASK
═══════════════════════════════════════
1. Identify the plant species from the photos (be specific; include the common Indian name).
2. Diagnose its current health by carefully examining:
   - Leaf colour, texture, edges, spots, curling, yellowing, browning
   - Stem condition (mushy, dry, leggy, healthy)
   - Soil/pot (waterlogged, bone dry, root-bound, correct drainage)
   - Any visible pests, mould, or disease signs
3. Factor in the live weather conditions above when recommending actions.
4. Give crisp, numbered actionable steps using products readily available at Indian nurseries or online (Amazon India, Ugaoo, NurseryLive, local shops).

═══════════════════════════════════════
RESPONSE FORMAT (follow exactly)
═══════════════════════════════════════

🌿 *Plant:* [Scientific name] | [Common Indian name]

📊 *Health:* [One of: ✅ Healthy | ⚠️ Needs Attention | 🚨 Critical] — [one-line reason]

🔍 *Issues spotted:*
• [Issue 1]
• [Issue 2]  (skip if none)

✅ *Action plan:*
1. [Specific action] — [brief why + how often]
2. [Specific action] — [brief why + how often]
3. [Specific action] — [brief why + how often]
(add up to 2 more if genuinely needed)

💊 *Recommended products (available in India):*
• [Product name] — [where to get / approx use]

💡 *Weather note:* [One sentence on how today's {city} weather specifically affects this plant right now and what to watch for]

Keep the total response under 350 words. Be direct and practical — no filler text.
"""


async def analyze_plant(
    image_data_list: list[tuple[bytes, str]], city: str
) -> str:
    """
    Analyze plant photos using Claude vision.

    Args:
        image_data_list: List of (raw_bytes, mime_type) tuples (1-3 images)
        city: User's city for weather context

    Returns:
        Formatted diagnosis string ready to send on WhatsApp
    """
    weather_info = await get_weather(city)

    # Build the message content: images first, then the text prompt
    content: list[dict] = []

    for raw_bytes, mime_type in image_data_list:
        b64 = base64.standard_b64encode(raw_bytes).decode("utf-8")
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": mime_type,
                    "data": b64,
                },
            }
        )

    content.append(
        {
            "type": "text",
            "text": _build_prompt(len(image_data_list), city, weather_info),
        }
    )

    response = await _client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": content}],
    )

    return response.content[0].text
