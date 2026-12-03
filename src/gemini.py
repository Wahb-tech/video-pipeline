import json
import os
import random
import re
import time
import requests
from .config import STYLE_PRESETS, THEME_PRESETS, COPY_VARIANTS


def choose_overlay_text(copy_variant):
    phrases = COPY_VARIANTS.get(copy_variant) or COPY_VARIANTS["minimal"]
    return random.choice(phrases)

def fallback_plan(style, duration, clip_count, text_mode, theme="mixed_dark", copy_variant="one_day"):
    categories = THEME_PRESETS.get(theme) or STYLE_PRESETS.get(style, STYLE_PRESETS["mixed"])
    chosen = []
    while len(chosen) < clip_count:
        candidate = random.choice(categories)
        if chosen and chosen[-1] == candidate and len(set(categories)) > 1:
            continue
        chosen.append(candidate)
    while chosen.count("dark_feminine") > 2:
        index = len(chosen) - 1 - chosen[::-1].index("dark_feminine")
        replacements = [value for value in categories if value != "dark_feminine"]
        chosen[index] = random.choice(replacements)
    phrase = "" if text_mode == "none" else choose_overlay_text(copy_variant)
    return {
        "concept": theme.replace("_", " ").title(),
        "overlay_text": phrase,
        "categories": chosen,
        "music_mood": style,
        "duration": duration
    }


def extract_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Gemini did not return JSON")
    return json.loads(text[start:end + 1])


def generate_plan(style, duration, clip_count, text_mode, theme="mixed_dark", copy_variant="one_day"):
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return fallback_plan(style, duration, clip_count, text_mode, theme, copy_variant)

    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    allowed = sorted(set(THEME_PRESETS.get(theme, STYLE_PRESETS.get(style, STYLE_PRESETS["mixed"]))))
    prompt = f"""
You are the creative director for a short vertical dark-luxury lifestyle edit for an adult audience.
Style: {style}
Theme: {theme}
Duration: {duration} seconds
Number of visual cuts: {clip_count}
Text mode: {text_mode}

The edit must show unmistakable wealth in every shot: black supercars at night, private jets, superyachts, cash, luxury watches, mansions, penthouses, five-star hotels, Dubai at night, or luxury cars during a saturated sunset/blue hour. Twilight shots are deliberate contrast moments: they must still feature obvious wealth and cinematic light, never a generic landscape or sunset. Adult women may wear elegant dresses, short outfits or swimwear only when wealth and dark luxury dominate the same shot. The setting and lighting must remain expensive, cinematic and restrained. Do not select bright generic beach clips, isolated swimwear portraits, parties, DJs, costumes or ordinary lifestyle footage.

Return ONLY valid JSON:
{{
  "concept": "short concept name",
  "categories": ["exactly {clip_count} category names"],
  "music_mood": "short mood"
}}

Allowed categories for this theme only:
{', '.join(allowed)}

Rules:
- exactly {clip_count} category entries
- avoid the same category twice in a row
- visual variety while staying within the selected theme
- use dark_feminine at most twice
- no narration
- no educational script
""".strip()
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"}
    }
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
    last_error = None
    for attempt in range(3):
        try:
            response = requests.post(endpoint, headers=headers, json=payload, timeout=60)
            if response.status_code in (429, 500, 502, 503, 504):
                last_error = RuntimeError(f"Gemini temporary error {response.status_code}: {response.text[:300]}")
                time.sleep(2 ** attempt)
                continue
            response.raise_for_status()
            data = response.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            plan = extract_json(text)
            cats = plan.get("categories", [])
            if len(cats) != clip_count or any(c not in allowed for c in cats):
                raise ValueError("Gemini returned invalid categories")
            while cats.count("dark_feminine") > 2:
                index = len(cats) - 1 - cats[::-1].index("dark_feminine")
                replacements = [value for value in allowed if value != "dark_feminine"]
                cats[index] = random.choice(replacements)
            plan["categories"] = cats
            plan["duration"] = duration
            plan["overlay_text"] = "" if text_mode == "none" else choose_overlay_text(copy_variant)
            return plan
        except Exception as e:
            last_error = e
            if attempt < 2:
                time.sleep(2 ** attempt)
    print(f"Gemini unavailable, using fallback plan: {last_error}")
    return fallback_plan(style, duration, clip_count, text_mode, theme, copy_variant)
