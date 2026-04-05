"""
weather.py
Fetches real-time weather data for an Indian city using OpenWeatherMap's free API.
"""

import os
import httpx

OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")

# Friendly season descriptions for India
def _get_season(month: int) -> str:
    if month in (12, 1, 2):
        return "Winter"
    elif month in (3, 4, 5):
        return "Summer / Pre-monsoon"
    elif month in (6, 7, 8, 9):
        return "Monsoon"
    else:
        return "Post-monsoon / Autumn"


async def get_weather(city: str) -> str:
    """
    Returns a formatted weather string for the given Indian city.
    Falls back gracefully if the API key is missing or the city isn't found.
    """
    if not OPENWEATHER_API_KEY:
        return (
            "Weather API key not configured. "
            "Please set OPENWEATHER_API_KEY in your .env file."
        )

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://api.openweathermap.org/data/2.5/weather",
                params={
                    "q": f"{city},IN",
                    "appid": OPENWEATHER_API_KEY,
                    "units": "metric",
                },
                timeout=10,
            )

        if response.status_code == 404:
            return (
                f"City '{city}' not found. Using general advice for Indian climate."
            )

        response.raise_for_status()
        data = response.json()

        temp = data["main"]["temp"]
        feels_like = data["main"]["feels_like"]
        humidity = data["main"]["humidity"]
        description = data["weather"][0]["description"].capitalize()
        wind_speed = data["wind"]["speed"]  # m/s

        from datetime import datetime
        month = datetime.utcnow().month
        season = _get_season(month)

        return (
            f"City: {city}, India\n"
            f"Temperature: {temp}°C (feels like {feels_like}°C)\n"
            f"Humidity: {humidity}%\n"
            f"Conditions: {description}\n"
            f"Wind: {wind_speed} m/s\n"
            f"Season: {season}"
        )

    except httpx.TimeoutException:
        return "Weather data timed out. Proceeding without live weather."
    except Exception as e:
        print(f"[Weather] Error: {e}")
        return "Weather data temporarily unavailable."
