import gradio as gr
import requests
import openai
from openai import OpenAI
import edge_tts
from moviepy import (
    TextClip, AudioFileClip, VideoFileClip, 
    CompositeVideoClip, ColorClip, concatenate_videoclips,
    ImageClip
)

import random
import os
import base64
import asyncio
import re
import json
import time
from dotenv import load_dotenv
from typing import List, Dict, Optional, Tuple
from urllib.parse import quote_plus
from pathlib import Path
import tempfile

# Project directories
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
TEMP_DIR = os.path.join(PROJECT_DIR, "temp_assets")
os.makedirs(TEMP_DIR, exist_ok=True)

VOICE_FILE = os.path.join(PROJECT_DIR, "voice.mp3")
VIDEO_FILE = os.path.join(PROJECT_DIR, "output.mp4")

load_dotenv()

# API Keys
openai.api_key = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY")
UNSPLASH_API_KEY = os.getenv("UNSPLASH_API_KEY")
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY")
CANVA_API_KEY = os.getenv("CANVA_API_KEY")  # Optional

# Configure ImageMagick
import moviepy.config as mp_config
try:
    mp_config.change_settings({"IMAGEMAGICK_BINARY": "/usr/bin/convert"})
except:
    pass  # Will try to find ImageMagick automatically

class VisualSearch:
    """Enhanced visual search with multiple APIs and download capabilities"""
    
    def __init__(self):
        self.apis = []
        self.session = requests.Session()
        self.custom_assets = []  # Store custom uploaded assets
        
        if PEXELS_API_KEY:
            self.apis.append(("pexels", self.search_pexels))
            print("✓ Pexels API available")
        
        if UNSPLASH_API_KEY:
            self.apis.append(("unsplash", self.search_unsplash))
            print("✓ Unsplash API available")
        
        if PIXABAY_API_KEY:
            self.apis.append(("pixabay", self.search_pixabay))
            print("✓ Pixabay API available")
        
        if not self.apis:
            print("⚠ No image APIs configured - using color backgrounds only")
    
    def download_asset(self, url: str, asset_type: str = "image") -> Optional[str]:
        """Download an asset (image or video) to temp directory"""
        try:
            print(f"  Downloading {asset_type} from: {url[:80]}...")
            
            # Determine file extension
            ext = ".mp4" if asset_type == "video" else ".jpg"
            temp_file = os.path.join(TEMP_DIR, f"asset_{int(time.time()*1000)}{ext}")
            
            # Download with timeout
            response = self.session.get(url, timeout=30, stream=True)
            response.raise_for_status()
            
            # Save to file
            with open(temp_file, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            
            # Verify file exists and has content
            if os.path.exists(temp_file) and os.path.getsize(temp_file) > 0:
                print(f"  ✓ Downloaded: {os.path.basename(temp_file)} ({os.path.getsize(temp_file):,} bytes)")
                return temp_file
            else:
                print(f"  ✗ Download failed - empty file")
                return None
                
        except Exception as e:
            print(f"  ✗ Download error: {e}")
            return None
    
    def search_pexels(self, query: str, media_type: str = "video", orientation: str = "landscape") -> Optional[str]:
        """Search Pexels for videos or images"""
        try:
            endpoint = "videos" if media_type == "video" else "photos"
            pexels_orientation = "portrait" if orientation == "portrait" else "landscape"
            url = f"https://api.pexels.com/v1/{endpoint}/search?query={quote_plus(query)}&per_page=10&orientation={pexels_orientation}"
            headers = {"Authorization": PEXELS_API_KEY}
            
            response = requests.get(url, headers=headers, timeout=10)
            if response.status_code == 200:
                data = response.json()
                
                if media_type == "video":
                    videos = data.get('videos', [])
                    if videos:
                        # Filter for HD videos
                        for video in videos:
                            video_files = video.get('video_files', [])
                            if video_files:
                                # Prefer HD but accept lower quality if needed
                                hd_files = [f for f in video_files if f.get('width', 0) >= 1280]
                                if not hd_files:
                                    hd_files = [f for f in video_files if f.get('width', 0) >= 640]
                                if hd_files:
                                    selected = max(hd_files, key=lambda x: x.get('width', 0))
                                    return selected.get('link')
                else:  # images
                    photos = data.get('photos', [])
                    if photos:
                        # Get large image
                        photo = photos[0]
                        return photo.get('src', {}).get('large2x') or photo.get('src', {}).get('large')
            
            return None
            
        except Exception as e:
            print(f"Pexels search error: {e}")
            return None
    
    def search_unsplash(self, query: str, orientation: str = "landscape") -> Optional[str]:
        """Search Unsplash for images"""
        try:
            unsplash_orientation = "portrait" if orientation == "portrait" else "landscape"
            url = f"https://api.unsplash.com/search/photos?query={quote_plus(query)}&per_page=10&orientation={unsplash_orientation}"
            headers = {"Authorization": f"Client-ID {UNSPLASH_API_KEY}"}
            
            response = requests.get(url, headers=headers, timeout=10)
            if response.status_code == 200:
                data = response.json()
                results = data.get('results', [])
                
                if results:
                    # Get highest quality image
                    result = results[0]
                    return result.get('urls', {}).get('full') or result.get('urls', {}).get('regular')
            
            return None
            
        except Exception as e:
            print(f"Unsplash search error: {e}")
            return None
    
    def search_pixabay(self, query: str, media_type: str = "photo", orientation: str = "landscape") -> Optional[str]:
        """Search Pixabay for images or videos"""
        try:
            endpoint = "videos" if media_type == "video" else ""
            pixabay_orientation = "vertical" if orientation == "portrait" else "horizontal"
            url = f"https://pixabay.com/api/{endpoint}/?key={PIXABAY_API_KEY}&q={quote_plus(query)}&per_page=10&orientation={pixabay_orientation}"
            
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                data = response.json()
                
                if media_type == "video":
                    videos = data.get('hits', [])
                    if videos:
                        # Get HD video
                        video = videos[0]
                        videos_data = video.get('videos', {})
                        return (videos_data.get('large', {}).get('url') or 
                               videos_data.get('medium', {}).get('url'))
                else:  # images
                    images = data.get('hits', [])
                    if images:
                        # Get large image
                        image = images[0]
                        return image.get('largeImageURL') or image.get('webformatURL')
            
            return None
            
        except Exception as e:
            print(f"Pixabay search error: {e}")
            return None
    
    def get_best_visual(self, query: str, prefer_video: bool = True, use_custom: bool = True, 
                       use_dalle: bool = False, force_dalle: bool = False, 
                       orientation: str = "portrait") -> Tuple[Optional[str], str]:
        """Get best visual from all available sources
        
        Priority order:
        1. Custom assets (if uploaded)
        2. DALL-E generation (if force_dalle=True)
        3. Stock API videos/images (if force_dalle=False)
        4. DALL-E fallback (if use_dalle=True and stock failed)
        """
        
        # Try custom assets first if enabled and available
        if use_custom and self.custom_assets:
            asset_path, asset_type = self.get_unused_custom_asset()
            if asset_path:
                print(f"  ✓ Using custom {asset_type}: {os.path.basename(asset_path)}")
                return asset_path, asset_type
        
        # Force DALL-E mode - skip stock APIs entirely
        if force_dalle:
            print(f"  ⚡ Forcing AI image generation (skipping stock APIs)...")
            dalle_image = generate_dalle_image(query, orientation)
            if dalle_image:
                return dalle_image, "image"
            else:
                print(f"  ✗ DALL-E generation failed - falling back to stock")
                # Continue to stock APIs as fallback
        
        # Try stock APIs (only if not forcing DALL-E, or if DALL-E failed)
        if not force_dalle or (force_dalle and use_dalle):
            # Fallback to API search
            if not self.apis:
                # No APIs configured - try DALL-E if enabled
                if use_dalle:
                    dalle_image = generate_dalle_image(query, orientation)
                    if dalle_image:
                        return dalle_image, "image"
                return None, "none"
        
        # Stock API search (skip if forcing DALL-E)
        if not force_dalle:
            print(f"\n🔍 Searching for: '{query}'")
            
            # Try video first if preferred
            if prefer_video:
                for api_name, search_func in self.apis:
                    try:
                        if api_name == "pexels":
                            url = search_func(query, "video", orientation)
                            if url:
                                downloaded = self.download_asset(url, "video")
                                if downloaded:
                                    return downloaded, "video"
                        elif api_name == "pixabay":
                            url = search_func(query, "video", orientation)
                            if url:
                                downloaded = self.download_asset(url, "video")
                                if downloaded:
                                    return downloaded, "video"
                    except Exception as e:
                        print(f"  Error with {api_name} video: {e}")
                        continue
            
            # Fall back to images
            for api_name, search_func in self.apis:
                try:
                    if api_name == "pexels":
                        url = search_func(query, "photo", orientation)
                    elif api_name == "unsplash":
                        url = search_func(query, orientation)
                    elif api_name == "pixabay":
                        url = search_func(query, "photo", orientation)
                    else:
                        continue
                    
                    if url:
                        downloaded = self.download_asset(url, "image")
                        if downloaded:
                            return downloaded, "image"
                except Exception as e:
                    print(f"  Error with {api_name} image: {e}")
                    continue
            
            # If we reach here, stock APIs found nothing
            print("  ✗ No visuals found from stock APIs")
        
        # Final fallback: Try DALL-E 3 if enabled (and not already tried via force_dalle)
        if use_dalle and not force_dalle:
            print("  💡 Trying AI generation as fallback...")
            dalle_image = generate_dalle_image(query, orientation)
            if dalle_image:
                return dalle_image, "image"
        
        print("  ✗ No visuals found from any source")
        return None, "none"
    
    def add_custom_assets(self, file_paths: List[str]):
        """Add custom assets from user uploads in alphabetical order"""
        self.custom_assets = []
        
        # Sort paths alphabetically by filename for predictable order
        # This respects naming like: 01_first.jpg, 02_second.jpg, etc.
        sorted_paths = sorted(file_paths, key=lambda p: os.path.basename(p).lower())
        
        for index, path in enumerate(sorted_paths):
            if os.path.exists(path):
                # Determine type
                ext = os.path.splitext(path)[1].lower()
                asset_type = "video" if ext in ['.mp4', '.mov', '.avi', '.webm', '.mkv'] else "image"
                self.custom_assets.append({
                    'path': path,
                    'type': asset_type,
                    'used': False,  # Track if asset has been used
                    'index': index  # Track original order
                })
                print(f"  ✓ Added custom {asset_type} #{index+1}: {os.path.basename(path)}")
        
        print(f"\n✅ Total custom assets loaded: {len(self.custom_assets)} (in alphabetical order)")
    
    def get_unused_custom_asset(self):
        """Get the next unused custom asset in order"""
        unused = [a for a in self.custom_assets if not a['used']]
        if unused:
            # Get the first unused asset (maintains order)
            asset = unused[0]
            asset['used'] = True
            return asset['path'], asset['type']
        
        # If all used, reset and start over from beginning
        for asset in self.custom_assets:
            asset['used'] = False
        
        if self.custom_assets:
            # Start from first asset again (maintains order on loop)
            asset = self.custom_assets[0]
            asset['used'] = True
            return asset['path'], asset['type']
        
        return None, "none"
    
    def reset_custom_assets(self):
        """Reset usage tracking for custom assets"""
        for asset in self.custom_assets:
            asset['used'] = False

# Initialize visual search
visual_search = VisualSearch()

def fetch_recent_headlines(topic: str, max_items: int = 6) -> str:
    """Best-effort RSS headline fetch for grounding news/recap scripts; returns '' on failure."""
    import urllib.parse
    import urllib.request
    import xml.etree.ElementTree as ET

    q = urllib.parse.quote_plus(topic.strip())
    url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        lines = []
        for item in root.findall(".//item")[:max_items]:
            title = (item.findtext("title") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            if title:
                lines.append(f"- {title}" + (f" ({pub_date})" if pub_date else ""))
        return "\n".join(lines)
    except Exception as e:
        print(f"  ⚠ Headline lookup skipped ({e})")
        return ""


def generate_script(
    topic: str,
    style: str = "educational",
    duration_seconds: int = 45,
    countdown: bool = False,
    model: Optional[str] = None,
    facts_context: Optional[str] = None,
) -> str:
    """Generate narration + a structured JSON beat plan grounded in facts_context when provided."""
    target_sec = max(12, min(int(duration_seconds or 45), 180))
    target_words = max(25, int(round(target_sec * 2.4)))
    max_scenes = max(3, min(10, target_sec // 5))
    model_name = model or os.getenv("OPENAI_SCRIPT_MODEL", "gpt-4o-mini")

    countdown_rule = (
        "Include an explicit descending countdown (e.g., 5 down to 1) across the beats."
        if countdown
        else "Use a clear hook -> value beats -> payoff -> CTA progression."
    )

    grounding_rule = (
        "GROUNDING RULES: Only assert specific events, dates, launches, treaties, summits, or 'first-ever' claims "
        "that appear in VERIFIED_FACTS. If VERIFIED_FACTS is empty or missing a claim, do NOT invent it—frame "
        "around verified context, trends, or open questions instead. "
    )
    facts_block = (facts_context or "").strip()
    system_prompt = (
        grounding_rule + 
        "You are a short-form video script director. Return ONLY valid JSON matching the schema: "
        '{"title": str, "hook": str, "cta": str, "narration": str, '
        '"beats": [{"index": int, "label": str, "est_seconds": float, "narration": str, "visual_prompt": str}]}. '
        f"Keep total narration around {target_words} words (~{target_sec}s at natural speaking pace). "
        f"Use between 3 and {max_scenes} beats. {countdown_rule} "
        "Each visual_prompt must describe a concrete, photorealistic vertical scene without on-screen text."
    )
    user_prompt = (
        f"Topic: {topic}\n"
        f"Style: {style}\n"
        f"Target duration: {target_sec}s\n"
        f"VERIFIED_FACTS:\n{facts_block if facts_block else '(none provided)'}"
    )

    raw_text = ""
    try:
        if hasattr(client, "responses"):
            resp = client.responses.create(
                model=model_name,
                input=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            raw_text = getattr(resp, "output_text", "") or ""
    except Exception as e:
        print(f"  ⚠ responses.create fallback ({e}), using chat.completions...")

    if not raw_text:
        completion = client.chat.completions.create(
            model=model_name,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        raw_text = completion.choices[0].message.content or "{}"

    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip(), flags=re.DOTALL)
    try:
        plan = json.loads(cleaned)
    except json.JSONDecodeError:
        plan = {
            "title": topic,
            "hook": topic,
            "cta": "Save this for later.",
            "narration": cleaned,
            "beats": [
                {
                    "index": 1,
                    "label": "Main",
                    "est_seconds": float(target_sec),
                    "narration": cleaned,
                    "visual_prompt": f"cinematic vertical scene depicting {topic}",
                }
            ],
        }

    beats = plan.get("beats") or []
    normalized_beats = []
    for i, b in enumerate(beats[:max_scenes], start=1):
        if not isinstance(b, dict):
            continue
        normalized_beats.append({
            "index": i,
            "label": str(b.get("label") or f"Beat {i}"),
            "est_seconds": float(b.get("est_seconds") or (target_sec / max(1, len(beats)))),
            "narration": str(b.get("narration") or "").strip(),
            "visual_prompt": str(b.get("visual_prompt") or topic).strip(),
        })
    plan["beats"] = normalized_beats

    narration = str(plan.get("narration") or "").strip()
    if not narration and normalized_beats:
        narration = " ".join(b["narration"] for b in normalized_beats if b["narration"]).strip()

    lines = [
        f"TITLE: {plan.get('title', topic)}",
        f"HOOK: {plan.get('hook', '')}",
        "",
        "NARRATION:",
        narration,
        "",
        "SCENES:",
    ]
    for b in normalized_beats:
        lines.append(f"- [{b['label']}] {b['visual_prompt']}")

    plan_json = json.dumps(plan, ensure_ascii=False)
    return "\n".join(lines) + f"\n<!--PLAN_JSON:{plan_json}:END_PLAN_JSON-->"

def extract_plan_json(script: str) -> Optional[dict]:
    match = re.search(r"<!--PLAN_JSON:(.*?):END_PLAN_JSON-->", script or "", re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None

def extract_narration(script: str) -> str:
    """Return spoken narration only; never include SCENES, visual prompts, or PLAN_JSON."""
    if not script:
        return ""

    plan = extract_plan_json(script) if "extract_plan_json" in globals() else None
    if isinstance(plan, dict):
        narration = str(plan.get("narration") or "").strip()
        if narration:
            return narration
        beats = plan.get("beats") or []
        joined = " ".join(
            str(b.get("narration") or "").strip()
            for b in beats
            if isinstance(b, dict) and str(b.get("narration") or "").strip()
        ).strip()
        if joined:
            return joined

    text = re.sub(r"<!--PLAN_JSON:.*?:END_PLAN_JSON-->", "", script, flags=re.DOTALL)
    # Cut off anything from SCENES: onward
    text = re.split(r"(?im)^\s*SCENES\s*:?\s*$", text, maxsplit=1)[0]

    m = re.search(r"(?im)^\s*NARRATION\s*:?\s*\n(.*)", text, flags=re.DOTALL)
    if m:
        text = m.group(1)
    else:
        lines = [
            ln for ln in text.splitlines()
            if not re.match(r"^\s*(TITLE|HOOK|CTA)\s*:", ln, flags=re.IGNORECASE)
            and not ln.lstrip().startswith("- [")
        ]
        text = "\n".join(lines)

    return text.strip()

def _parse_list_items(section: str) -> List[str]:
    """Pull list items out of a section, whatever numbering style GPT used.

    Handles: "1. text", "1) text", "**1.** text", "Scene 1: text", "- text", "• text"
    """
    items = []
    for line in section.split('\n'):
        line = line.strip().replace('**', '').replace('__', '')
        m = re.match(r'^(?:scene\s*)?(?:\d+\s*[.):\-]|[-•*])\s*(.+)$', line, re.IGNORECASE)
        if m:
            text = m.group(1).strip().strip('[]"\'').strip()
            if text:
                items.append(text)
    return items

def extract_visual_keywords(script: str) -> List[str]:
    """Extract one visual prompt/phrase per scene, preferring PLAN_JSON beats."""
    plan = extract_plan_json(script) if "extract_plan_json" in globals() else None
    if isinstance(plan, dict):
        beats = plan.get("beats") or []
        prompts = [
            str(b.get("visual_prompt") or "").strip()
            for b in beats
            if isinstance(b, dict) and str(b.get("visual_prompt") or "").strip()
        ]
        if prompts:
            print(f"  ✓ Using {len(prompts)} beat visual_prompts from PLAN_JSON")
            return prompts

    clean = script.replace('**', '')

    # Look for KEYWORDS section (up to the next section header)
    match = re.search(r'KEYWORDS[^\n]*:(.*?)(?=\n\s*(?:CAPTIONS|CRITICAL|NARRATION|VISUAL SCENES)|$)',
                      clean, re.DOTALL | re.IGNORECASE)
    keywords = []
    if match:
        keywords = [k.split(',')[0].strip() for k in _parse_list_items(match.group(1))]

    # Fallback: build keywords from the VISUAL SCENES descriptions
    if not keywords:
        match = re.search(r'VISUAL SCENES[^\n]*:(.*?)(?=\n\s*(?:KEYWORDS|CAPTIONS)|$)',
                          clean, re.DOTALL | re.IGNORECASE)
        if match:
            keywords = [' '.join(d.split()[:7]) for d in _parse_list_items(match.group(1))]

    if keywords:
        print(f"  ✓ Found {len(keywords)} scene keywords in script")
        return keywords

    print("  ⚠ Couldn't find scene keywords in script - using generic ones")
    return ["nature", "landscape", "scene", "view"]
def extract_captions(script: str) -> List[str]:
    """Extract captions from script"""
    captions = []
    
    # Look for CAPTIONS section
    pattern = r'CAPTIONS:(.*?)(?=$)'
    match = re.search(pattern, script, re.DOTALL | re.IGNORECASE)
    
    if match:
        captions_section = match.group(1)
        for line in captions_section.split('\n'):
            line = line.strip()
            if line.startswith('-') or line.startswith('•'):
                caption = line.lstrip('-•').strip()
                if caption:
                    captions.append(caption)
    
    return captions  # no placeholder captions

def generate_dalle_image(description: str, orientation: str = "portrait") -> Optional[str]:
    """Generate an image using GPT Image 2.6/2.5/2 (no legacy DALL-E fallback)."""
    size = "1024x1792" if orientation == "portrait" else "1792x1024"
    enhanced_prompt = (
        f"Professional, high-quality photograph of {description}. "
        "Cinematic lighting, sharp focus, detailed, photorealistic style."
    )
    models = [
        m.strip()
        for m in [
            os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2.6-flare"),
            "gpt-image-2.6-sunburst",
            "gpt-image-2.5-flare",
            "gpt-image-2",
        ]
        if m and m.strip()
    ]
    models = list(dict.fromkeys(models))

    for model in models:
        try:
            print(f"  🎨 Generating AI image with {model}...")
            response = client.images.generate(
                model=model,
                prompt=enhanced_prompt,
                size=size,
                n=1,
            )
            item = response.data[0]
            temp_file = os.path.join(TEMP_DIR, f"ai_{model}_{int(time.time()*1000)}.png")

            if getattr(item, "url", None):
                img_response = requests.get(item.url, timeout=30)
                img_response.raise_for_status()
                data = img_response.content
            elif getattr(item, "b64_json", None):
                data = base64.b64decode(item.b64_json)
            else:
                raise ValueError("Image response contained neither url nor b64_json")

            with open(temp_file, "wb") as f:
                f.write(data)

            if os.path.exists(temp_file) and os.path.getsize(temp_file) > 0:
                print(f"  ✓ AI image generated: {os.path.basename(temp_file)} ({os.path.getsize(temp_file):,} bytes)")
                return temp_file
        except Exception as e:
            print(f"  ⚠ {model} failed: {e}")

    print("  ✗ All GPT Image models failed")
    return None

def subtitle_timing_path(voice_file: str) -> str:
    """Where the word timings for a voice file are stored"""
    return os.path.splitext(voice_file)[0] + "_words.json"

def build_subtitle_clips(voice_file: str, width: int, height: int,
                         max_words: int = 4, font_size: int = 75) -> list:
    """Create subtitle text clips that match the spoken narration word-for-word"""
    timing_file = subtitle_timing_path(voice_file)
    if not os.path.exists(timing_file):
        print("  ⚠ No word timing found - click 'Generate Voice' again to enable subtitles")
        return []

    with open(timing_file, encoding="utf-8") as f:
        words = json.load(f)
    if not words:
        print("  ⚠ Word timing file is empty - no subtitles added")
        return []

    # Group words into short phrases. Start a new phrase after max_words,
    # or when the speaker pauses (gap of more than 0.5s).
    groups, current = [], []
    for word in words:
        if current and (len(current) >= max_words or word["start"] - current[-1]["end"] > 0.5):
            groups.append(current)
            current = []
        current.append(word)
    if current:
        groups.append(current)

    clips = []
    for i, group in enumerate(groups):
        text = " ".join(w["text"] for w in group)
        start = group[0]["start"]
        # Stay on screen until the next phrase starts (or briefly after the last word)
        if i + 1 < len(groups):
            end = min(groups[i + 1][0]["start"], group[-1]["end"] + 0.8)
        else:
            end = group[-1]["end"] + 0.5
        if end <= start:
            continue
        try:
            clip = TextClip(
                text=text,
                font_size=font_size,
                color='white',
                stroke_color='black',
                stroke_width=5,
                method='caption',
                size=(width - 160, None),
                text_align='center',
                margin=(10, 20),  # keeps the outline from being cut off
            ).with_start(start).with_duration(end - start)
            # Lower third of the frame, above where platform UI usually sits
            clip = clip.with_position(('center', int(height * 0.70)))
            clips.append(clip)
        except Exception as e:
            print(f"  ⚠ Subtitle '{text}' failed: {e}")

    print(f"  ✓ Built {len(clips)} subtitle phrases")
    return clips

# Voice styles for the "Voice Style" dropdown.
# "Default" keeps the normal behavior (Microsoft first, OpenAI nova as backup).
# Any other style goes straight to OpenAI's gpt-4o-mini-tts, which can follow
# instructions about accent, age and delivery.
DEFAULT_VOICE_STYLE = "Default (nova)"
VOICE_STYLES = {
    DEFAULT_VOICE_STYLE: None,
    "Older Spanish man": {
        "voice": "onyx",
        "instructions": (
            "Voice: an older man in his late sixties from Spain, deep and slightly gravelly, "
            "with the warmth of someone who has seen a lot of life. "
            "Accent: a clear, natural Castilian Spanish accent. "
            "If the text is in English, speak English with that Spanish accent; "
            "if the text is in Spanish, speak natural Castilian Spanish. "
            "Tone: a calm, measured storyteller, serious with a hint of intrigue. "
            "Pacing: unhurried, with brief pauses between sentences."
        ),
    },
}

def _save_voice_openai(narration: str, output_file: str, rate_str: str = "+0%",
                       style: str = DEFAULT_VOICE_STYLE) -> list:
    """Backup voice: OpenAI text-to-speech, then OpenAI transcription for word timing.

    Used when Microsoft's free edge-tts service refuses the connection.
    Cost is roughly 1-2 cents per video.
    """
    if not openai.api_key:
        raise ValueError("Microsoft voice failed and no OPENAI_API_KEY is set for the backup voice")

    # Convert edge-tts style rate ("+10%") to OpenAI speed (1.1)
    try:
        speed = 1 + int(rate_str.replace('%', '')) / 100
    except ValueError:
        speed = 1.0
    speed = max(0.25, min(4.0, speed))

    # Strip the "..." padding added for edge-tts pauses; OpenAI paces naturally
    clean_text = re.sub(r'\.{3}\s*', '. ', narration)
    clean_text = re.sub(r'\s{2,}', ' ', clean_text).replace('..', '.').strip()
    clean_text = re.sub(r'([!?])\.', r'\1', clean_text)

    style_cfg = VOICE_STYLES.get(style)
    speech = None
    if style_cfg:
        # Character voice: gpt-4o-mini-tts follows the style instructions.
        # (This model ignores the speed setting, so the rate slider is passed as a pacing note.)
        instructions = style_cfg["instructions"]
        if speed > 1.05:
            instructions += " Speak a little faster than normal."
        elif speed < 0.95:
            instructions += " Speak a little slower than normal."
        try:
            speech = openai.audio.speech.create(
                model="gpt-4o-mini-tts",
                voice=style_cfg["voice"],
                input=clean_text,
                instructions=instructions,
            )
            print(f"  ✓ Voice from OpenAI (style: {style})")
        except Exception as e:
            print(f"  ⚠ Character voice failed ({e}) - using plain '{style_cfg['voice']}' voice instead")
            print("    (if this says 'instructions' is unexpected, run: pip install -U openai)")
            speech = openai.audio.speech.create(
                model="tts-1", voice=style_cfg["voice"], input=clean_text, speed=speed,
            )
    else:
        speech = openai.audio.speech.create(
            model="tts-1",
            voice="nova",
            input=clean_text,
            speed=speed,
        )
        print("  ✓ Voice from OpenAI (voice: nova)")
    with open(output_file, "wb") as f:
        f.write(speech.content)

    # Get the exact time each word is spoken by transcribing the audio
    words = []
    try:
        with open(output_file, "rb") as f:
            transcript = openai.audio.transcriptions.create(
                model="whisper-1",
                file=f,
                response_format="verbose_json",
                timestamp_granularities=["word"],
            )
        for w in (transcript.words or []):
            words.append({"text": w.word.strip(), "start": float(w.start), "end": float(w.end)})
    except Exception as e:
        print(f"  ⚠ Couldn't get word timing for subtitles: {e}")
    return words

async def _save_voice(script: str, output_file: str, voice_settings: dict = None) -> str:
    """Generate voice audio from script with pacing control
    
    Args:
        script: The video script
        output_file: Path to save audio file
        voice_settings: Dict with 'rate', 'pitch', 'add_pauses'
    """
    try:
        # Default voice settings
        if voice_settings is None:
            voice_settings = {
                'rate': '+0%',         # Speech rate
                'pitch': '+0Hz',       # Pitch
                'add_pauses': False,   # Add natural pauses
            }
        
        # Extract narration
        narration = extract_narration(script)
        
        if not narration or len(narration) < 10:
            raise ValueError("No valid narration found in script")
        
        print(f"Generating speech for {len(narration)} characters...")
        
        # Process text for pauses if enabled
        if voice_settings.get('add_pauses', False):
            narration = add_natural_pauses(narration)
            print(f"  Adding natural pauses at punctuation")
        
        # Get rate and pitch
        rate_str = voice_settings.get('rate', '+0%')
        pitch_str = voice_settings.get('pitch', '+0Hz')
        
        if rate_str != '+0%' or pitch_str != '+0Hz':
            print(f"  Voice adjustments: rate={rate_str}, pitch={pitch_str}")
        
        style = voice_settings.get('voice_style', DEFAULT_VOICE_STYLE)
        if VOICE_STYLES.get(style):
            # Character voice chosen: go straight to OpenAI
            print(f"  Voice style: {style}")
            words = _save_voice_openai(narration, output_file, rate_str, style)
        else:
            try:
                # Try Microsoft's free voice first
                # Generate TTS with edge-tts, asking for word-by-word timing
                # (newer edge-tts versions only send sentence timing unless asked)
                try:
                    communicate = edge_tts.Communicate(
                        narration,
                        "en-US-AriaNeural",
                        rate=rate_str,
                        pitch=pitch_str,
                        boundary="WordBoundary"
                    )
                except TypeError:
                    # Older edge-tts: word timing is sent by default
                    communicate = edge_tts.Communicate(
                        narration,
                        "en-US-AriaNeural",
                        rate=rate_str,
                        pitch=pitch_str
                    )

                # Stream the audio to disk and record when each word is spoken
                words = []
                with open(output_file, "wb") as audio_out:
                    async for chunk in communicate.stream():
                        if chunk["type"] == "audio":
                            audio_out.write(chunk["data"])
                        elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                            # offset/duration are in 100-nanosecond units
                            words.append({
                                "text": chunk["text"],
                                "start": chunk["offset"] / 10_000_000,
                                "end": (chunk["offset"] + chunk["duration"]) / 10_000_000,
                            })
                if not os.path.exists(output_file) or os.path.getsize(output_file) == 0:
                    raise ValueError("edge-tts returned no audio")
                print("  ✓ Voice from Microsoft Edge TTS")
            except Exception as edge_error:
                print(f"  ⚠ Microsoft voice failed ({edge_error})")
                print("  ↪ Switching to OpenAI voice instead...")
                words = _save_voice_openai(narration, output_file, rate_str)

        # Save timing next to the audio so the video step can build subtitles
        with open(subtitle_timing_path(output_file), "w", encoding="utf-8") as f:
            json.dump(words, f)
        print(f"  Recorded timing for {len(words)} words (for subtitles)")

        if os.path.exists(output_file):
            print(f"✓ Voice saved: {output_file}")
            return output_file
        else:
            raise ValueError("Voice file was not created")
            
    except Exception as e:
        print(f"Voice generation error: {e}")
        raise

def add_natural_pauses(text: str) -> str:
    """Add natural pauses using ellipses and extra spaces
    
    Also converts SSML <break> tags to equivalent pauses
    edge-tts naturally pauses longer at ellipses and multiple spaces
    """
    import re
    
    # First, convert any manual SSML break tags to ellipses/spaces
    # <break time="1s"/> or <break time="500ms"/> → appropriate pause
    def convert_break_tag(match):
        time_str = match.group(1)
        if 'ms' in time_str:
            # Milliseconds
            ms = int(re.search(r'\d+', time_str).group())
            if ms >= 800:
                return '...     '  # Very long pause
            elif ms >= 500:
                return '...   '    # Long pause
            elif ms >= 300:
                return '...'       # Medium pause
            else:
                return '.'         # Short pause
        else:
            # Seconds
            s = float(re.search(r'[\d.]+', time_str).group())
            if s >= 1.5:
                return '...     '  # Very long pause
            elif s >= 1.0:
                return '...   '    # Long pause
            elif s >= 0.5:
                return '...'       # Medium pause
            else:
                return '.'         # Short pause
    
    # Replace SSML break tags with pauses
    text = re.sub(r'<break\s+time=["\']([^"\']+)["\']\s*/>', convert_break_tag, text)
    
    # Remove any other SSML tags that might be present
    text = re.sub(r'<[^>]+>', '', text)
    
    # Periods: Add ellipsis for pause
    text = re.sub(r'\.(\s+)', r'...  \1', text)
    
    # Commas: Add extra space
    text = re.sub(r',(\s+)', r',   \1', text)
    
    # Question/Exclamation: Add ellipsis  
    text = re.sub(r'([!?])(\s+)', r'\1...  \2', text)
    
    # Line breaks: Long pause
    text = text.replace('\n\n', '...     ')
    text = text.replace('\n', '...   ')
    
    return text
def create_text_clip(text: str, duration: float, width: int, height: int, 
                     position: str = 'center', fontsize: int = 70) -> TextClip:
    """Create a styled text clip with better visibility"""
    try:
        # Create text clip with background box for visibility
        txt_clip = TextClip(
            text,
            font_size=fontsize,
            color='white',
            stroke_color='black',
            stroke_width=3,
            method='caption',
            size=(width - 200, None),
            text_align='center',
            bg_color='rgba(0, 0, 0, 0.7)',  # Semi-transparent black background
            # Note: No 'interp' parameter - MoviePy will use default
        ).with_duration(duration).with_position(position)
        
        return txt_clip
    except Exception as e:
        print(f"Text clip error with bg_color: {e}")
        try:
            # Fallback without bg_color
            return TextClip(
                text,
                font_size=fontsize,
                color='white',
                stroke_color='black',
                stroke_width=3,
                method='caption',
                size=(width - 200, None),
                text_align='center'
            ).with_duration(duration).with_position(position)
        except Exception as e2:
            print(f"Text clip fallback error: {e2}")
            # Ultimate fallback - simple text
            return TextClip(
                text,
                font_size=fontsize,
                color='white',
                method='caption',
                size=(width - 200, None)
            ).with_duration(duration).with_position(position)

def create_visual_clip(asset_path: str, asset_type: str, duration: float, 
                       width: int = 1920, height: int = 1080) -> VideoFileClip:
    """Create a video clip from visual asset with cinematic Ken Burns effect"""
    try:
        # Auto-detect asset type from file extension if needed
        if not asset_type or asset_type == "none":
            ext = os.path.splitext(asset_path)[1].lower()
            asset_type = "video" if ext in ['.mp4', '.mov', '.avi', '.webm', '.mkv'] else "image"
        
        if asset_type == "video":
            # Load video clip
            clip = VideoFileClip(asset_path)
            
            # Loop or trim to desired duration
            if clip.duration < duration:
                # Loop the video
                loops_needed = int(duration / clip.duration) + 1
                clip = concatenate_videoclips([clip] * loops_needed)
            
            # Trim to exact duration
            clip = clip.subclipped(0, min(duration, clip.duration))
            
        else:  # image - APPLY KEN BURNS EFFECT (works for stock AND custom assets!)
            # Create image clip with duration
            clip = ImageClip(asset_path).with_duration(duration)
            
            print(f"  🎬 Applying Ken Burns effect to image...")
            
            # Add Ken Burns effect (slow zoom in) - TikTok style
            # This makes static images feel cinematic and professional
            zoom_ratio = 1.15  # Subtle 15% zoom
            
            # Resize to larger size initially
            initial_size = int(height * zoom_ratio)
            clip = clip.resized(height=initial_size)
            
            # Create slow zoom by animating position
            # Gradually move from zoomed position to centered position
            def zoom_position(t):
                """Calculate position for zoom effect over time"""
                # Progress from 0 to 1
                progress = t / duration
                # Ease-in-out for smooth motion
                ease = progress * progress * (3 - 2 * progress)
                
                # Calculate offset - starts at edge, moves to center
                max_offset = (initial_size - height) // 2
                offset = int(max_offset * (1 - ease))
                
                return ('center', offset)
            
            clip = clip.with_position(zoom_position)
            
            # Crop to target dimensions
            clip = clip.cropped(width=width, height=height, x_center=clip.w//2, y_center=clip.h//2)
        
        # Final resize to fit target dimensions while maintaining aspect ratio
        clip = clip.resized(height=height)
        
        # If wider than target, crop from center
        if clip.w > width:
            x_center = clip.w / 2
            clip = clip.cropped(x_center=x_center, width=width)
        
        # If narrower than target, add black bars
        if clip.w < width:
            margin_left = (width - clip.w) // 2
            margin_right = width - clip.w - margin_left
            clip = clip.with_margin(left=margin_left, right=margin_right, color=(0,0,0))
        
        return clip
        
    except Exception as e:
        print(f"Error creating visual clip (trying without Ken Burns): {e}")
        try:
            # Fallback: try without Ken Burns effect
            if asset_type == "image":
                clip = ImageClip(asset_path).with_duration(duration)
            else:
                clip = VideoFileClip(asset_path)
                if clip.duration < duration:
                    loops_needed = int(duration / clip.duration) + 1
                    clip = concatenate_videoclips([clip] * loops_needed)
                clip = clip.subclipped(0, min(duration, clip.duration))
            
            clip = clip.resized(height=height)
            if clip.w > width:
                clip = clip.cropped(x_center=clip.w/2, width=width)
            if clip.w < width:
                clip = clip.with_margin(left=(width-clip.w)//2, right=(width-clip.w)//2, color=(0,0,0))
            
            return clip
        except Exception as e2:
            print(f"Complete fallback error: {e2}")
            # Ultimate fallback: color clip
            return ColorClip(size=(width, height), color=(40, 40, 40)).with_duration(duration)

def create_enhanced_video(script: str, voice_file: str, use_auto_visuals: bool = True,
                         use_custom_assets: bool = True,
                         use_dalle: bool = False,
                         force_dalle: bool = False,
                         orientation: str = "portrait",
                         show_subtitles: bool = True,
                         width: int = None, height: int = None) -> str:
    """Create video with actual visual assets
    
    Args:
        orientation: 'landscape' (16:9) or 'portrait' (9:16) for social media
        use_dalle: Use DALL-E 3 to generate images when stock APIs fail
        force_dalle: Skip stock APIs entirely and use only DALL-E generation
    """
    
    # Set dimensions based on orientation
    if width is None or height is None:
        if orientation == "portrait":
            width, height = 1080, 1920  # 9:16 vertical (TikTok/Reels/Shorts)
        else:
            width, height = 1920, 1080  # 16:9 horizontal (YouTube)
    
    print("\n" + "="*60)
    print("🎬 CREATING VIDEO")
    print("="*60)
    print(f"Orientation: {orientation.upper()} ({width}x{height})")
    if force_dalle:
        print("⚡ FORCE DALL-E MODE: ON (Skipping stock APIs)")
    elif use_dalle:
        print("🎨 DALL-E 3 AI Generation: ENABLED (Fallback mode)")
    
    try:
        # Get audio duration
        audio = AudioFileClip(voice_file)
        total_duration = audio.duration
        print(f"Audio duration: {total_duration:.2f}s")
        
        # Extract components from script
        keywords = extract_visual_keywords(script)

        print(f"\nExtracted {len(keywords)} visual keywords:")
        for i, kw in enumerate(keywords, 1):
            print(f"  {i}. {kw}")
        
        # Make sure every uploaded custom asset gets its own scene
        num_custom = len(visual_search.custom_assets) if use_custom_assets else 0
        if num_custom > len(keywords):
            print(f"  ↪ {num_custom} custom assets but {len(keywords)} scenes - adding scenes so all assets are used")
            base = keywords or ["scene"]
            keywords = [base[i % len(base)] for i in range(num_custom)]
        
        # Calculate timing
        scene_duration = total_duration / max(len(keywords), 1)
        print(f"Scene duration: {scene_duration:.2f}s each")
        
        # Collect visual clips
        video_clips = []
        
        if (use_auto_visuals or use_custom_assets) and keywords:
            print("\n📥 DOWNLOADING VISUALS")
            print("-" * 60)
            
            # Reset custom asset usage at start of video
            if use_custom_assets and visual_search.custom_assets:
                visual_search.reset_custom_assets()
                print(f"  📦 Using {len(visual_search.custom_assets)} custom assets")
            
            for i, keyword in enumerate(keywords):
                # Search and download visual (will use custom first, then APIs/DALL-E based on settings)
                asset_path, asset_type = visual_search.get_best_visual(
                    keyword, 
                    prefer_video=True, 
                    use_custom=use_custom_assets,
                    use_dalle=use_dalle,
                    force_dalle=force_dalle,
                    orientation=orientation
                )
                
                if asset_path and asset_type != "none":
                    # Create clip from asset
                    clip = create_visual_clip(asset_path, asset_type, scene_duration, width, height)
                    video_clips.append(clip)
                else:
                    # Fallback to color background
                    print(f"  ⚠ Using color background for scene {i+1}")
                    color = random.choice([
                        (100, 150, 200),  # Blue
                        (150, 100, 150),  # Purple
                        (100, 170, 130),  # Green
                        (180, 130, 100),  # Orange
                    ])
                    clip = ColorClip(size=(width, height), color=color).with_duration(scene_duration)
                    video_clips.append(clip)
        
        else:
            # No auto-visuals: create color backgrounds
            print("\n⚠ Auto-visuals disabled - using color backgrounds")
            num_scenes = max(len(keywords), 3)
            scene_dur = total_duration / num_scenes
            
            colors = [
                (100, 150, 200),  # Blue
                (150, 100, 150),  # Purple
                (100, 170, 130),  # Green
                (180, 130, 100),  # Orange
            ]
            
            for i in range(num_scenes):
                color = colors[i % len(colors)]
                clip = ColorClip(size=(width, height), color=color).with_duration(scene_dur)
                video_clips.append(clip)
        
        # Concatenate all clips
        print("\n🎞️  Assembling final video...")
        final_video = concatenate_videoclips(video_clips, method="compose")
        
        # Add subtitles that follow the narration
        if show_subtitles:
            print("\n📝 Adding subtitles from narration")
            subtitle_clips = build_subtitle_clips(voice_file, width, height)
            if subtitle_clips:
                final_video = CompositeVideoClip([final_video] + subtitle_clips,
                                                 size=(width, height))
        else:
            print("\n📝 Subtitles turned off")
        
        # Add audio
        final_video = final_video.with_audio(audio)
        
        # Export
        print(f"\n💾 Exporting to {VIDEO_FILE}...")
        final_video.write_videofile(
            VIDEO_FILE,
            fps=30,
            codec='libx264',
            audio_codec='aac',
            temp_audiofile='temp-audio.m4a',
            remove_temp=True,
            threads=4,
            preset='medium'
        )
        
        # Clean up
        final_video.close()
        audio.close()
        for clip in video_clips:
            try:
                clip.close()
            except:
                pass
        
        print(f"\n✅ Video created successfully: {VIDEO_FILE}")
        print(f"File size: {os.path.getsize(VIDEO_FILE):,} bytes")
        print("="*60)
        
        return VIDEO_FILE
        
    except Exception as e:
        print(f"\n❌ Video creation failed: {e}")
        import traceback
        traceback.print_exc()
        raise

    if audio_clip.duration and final_video.duration and audio_clip.duration > final_video.duration:
        tail_pad = audio_clip.duration - final_video.duration + 0.05
        final_video = concatenate_videoclips([final_video, final_video.to_ImageClip(final_video.duration - 0.01).set_duration(tail_pad)], method="compose")
# Gradio Interface
def generate_script_ui(
    topic: str,
    facts_context: str = "",
    auto_fetch: bool = True,
) -> str:
    """Resolve manual facts or RSS headlines before calling generate_script."""
    facts_text = (facts_context or "").strip()
    if not facts_text and auto_fetch and (topic or "").strip():
        facts_text = fetch_recent_headlines(topic)
    return generate_script(
        topic=topic,
        facts_context=facts_text or None,
    )


with gr.Blocks(title="ContentForge AI Pro") as demo:
    gr.Markdown("""
    # 🎬 ContentForge AI Pro
    ### Advanced Video Creation with Multiple Visual Sources
    Generate professional videos with AI-powered scripts, voices, and visuals!
    """)
    
    with gr.Tab("🚀 Create Video"):
        with gr.Row():
            with gr.Column(scale=2):
                prompt = gr.Textbox(
                    label="📝 Video Topic",
                    placeholder="Describe your video idea in detail...",
                    value="5 amazing facts about the ocean",
                    lines=3,
                    info="Be specific! Better prompts = better videos"
                )
                facts_context_box = gr.Textbox(
                    label="Verified Facts / Context (optional)",
                    lines=3,
                    placeholder="Paste 3-5 verified bullets or leave blank to auto-fetch.",
                )
                auto_fetch_checkbox = gr.Checkbox(
                    label="Auto-fetch recent headlines",
                    value=True,
                )
                
                with gr.Row():
                    script_btn = gr.Button("📝 1. Generate Script", variant="primary", size="lg")
                    voice_btn = gr.Button("🔊 2. Generate Voice", variant="secondary", size="lg")
                    video_btn = gr.Button("🎬 3. Generate Video", variant="primary", size="lg")
                
                use_auto_visuals = gr.Checkbox(
                    label="✨ Use Auto-Generated Visuals (Recommended)",
                    value=True,
                    info="Automatically fetch relevant images/videos from Pexels, Unsplash, and Pixabay"
                )
                
                voice_style = gr.Dropdown(
                    choices=list(VOICE_STYLES.keys()),
                    value=DEFAULT_VOICE_STYLE,
                    label="🗣️ Voice Style",
                    info="Pick a character voice for one video, then switch back to Default. Click 'Generate Voice' after changing."
                )
                
                show_subtitles = gr.Checkbox(
                    label="💬 Show Subtitles",
                    value=True,
                    info="Words from the narration appear on screen as they're spoken"
                )
                
                video_orientation = gr.Radio(
                    choices=["portrait", "landscape"],
                    value="portrait",
                    label="📱 Video Orientation",
                    info="Portrait (9:16) for TikTok/Reels/Shorts • Landscape (16:9) for YouTube"
                )
                
                with gr.Accordion("🎙️ Voice Settings (Advanced)", open=False):
                    gr.Markdown("""
                    ### Control Voice Pacing & Pauses
                    Fine-tune the AI voice generation with SSML controls.
                    """)
                    
                    use_ssml = gr.Checkbox(
                        label="Enable Smart Pauses (SSML)",
                        value=True,
                        info="Automatically adds natural pauses at punctuation"
                    )
                    
                    voice_rate = gr.Slider(
                        minimum=-50,
                        maximum=50,
                        value=0,
                        step=5,
                        label="Speech Rate (%)",
                        info="Negative = slower, Positive = faster"
                    )
                    
                    voice_pitch = gr.Slider(
                        minimum=-50,
                        maximum=50,
                        value=0,
                        step=5,
                        label="Voice Pitch (Hz)",
                        info="Negative = lower, Positive = higher"
                    )
                    
                    gr.Markdown("""
                    **Manual Breaks:** Add `<break time="1s"/>` or `<break time="500ms"/>` in your narration for custom pauses.
                    - These tags are automatically converted to natural pauses
                    - Example: `Did you know? <break time="1s"/> This is amazing!`
                    
                    **Automatic Breaks (when Smart Pauses enabled):**
                    - Period: 500ms pause
                    - Comma: 300ms pause
                    - Question/Exclamation: 600ms pause
                    - Double line break: 800ms pause
                    """)
                
                use_dalle = gr.Checkbox(
                    label="🎨 Use DALL-E 3 AI Generation (Phase 2)",
                    value=False,
                    info="Generate perfect images with AI when stock photos don't match (~$0.04 per image)"
                )
                
                force_dalle = gr.Checkbox(
                    label="⚡ Force DALL-E Only (Skip Stock APIs)",
                    value=False,
                    info="Skip stock entirely - use only AI generation for guaranteed perfect matches (~$0.32 per 8-scene video)"
                )
                
                with gr.Accordion("🛠️ Custom Assets", open=False):
                    gr.Markdown("""
                    ### Upload Your Own Media
                    Upload images or videos to use in your video. Custom assets will be prioritized over stock media.
                    
                    **Order matters!** Assets are used in **alphabetical order** by filename:
                    - Name your files: `01_intro.jpg`, `02_main.jpg`, `03_outro.jpg`
                    - Or: `a_first.png`, `b_second.png`, `c_third.png`
                    
                    **Supported formats:**
                    - Images: JPG, PNG, GIF, WebP
                    - Videos: MP4, MOV, AVI, WebM
                    """)
                    
                    asset_upload = gr.File(
                        label="Upload Images/Videos (in alphabetical order)",
                        file_types=["image", "video"],
                        file_count="multiple"
                    )
                    
                    use_custom_assets = gr.Checkbox(
                        label="Use Custom Assets",
                        value=True,
                        info="Prioritize uploaded assets over stock media searches"
                    )
                    
                    asset_status = gr.Textbox(
                        label="Status",
                        interactive=False,
                        placeholder="No assets uploaded yet"
                    )
                
                script_out = gr.Textbox(
                    label="Generated Script",
                    lines=12,
                    placeholder="Your AI-generated script will appear here...",
                )
            
            with gr.Column(scale=1):
                voice_out = gr.Audio(
                    label="🔊 Generated Voice",
                    type="filepath",
                )
                
                video_out = gr.Video(
                    label="🎬 Generated Video",
                    include_audio=True,
                    autoplay=False,
                )
                
                gr.Markdown("""
                ### 💡 Tips for Best Results:
                - Write descriptive, specific topics
                - Enable auto-visuals for professional look
                - Wait for each step to complete before the next
                - Check the console for progress updates
                """)
    
    with gr.Tab("⚙️ Settings & Status"):
        gr.Markdown("### 🔧 API Configuration Status")
        
        api_status = gr.JSON(
            label="API Status",
            value={
                "OpenAI": "✅ Available" if openai.api_key else "❌ Not configured",
                "Pexels": "✅ Available" if PEXELS_API_KEY else "❌ Not configured",
                "Unsplash": "✅ Available" if UNSPLASH_API_KEY else "❌ Not configured",
                "Pixabay": "✅ Available" if PIXABAY_API_KEY else "❌ Not configured",
            }
        )
        
        gr.Markdown("""
        ### 📚 How It Works:
        
        1. **Script Generation**: AI creates a structured video script with narration, visual descriptions, and captions
        2. **Voice Generation**: Text-to-speech converts the script into natural-sounding audio
        3. **Video Generation**: The system:
           - Extracts keywords from the script
           - Searches multiple stock media APIs
           - Downloads relevant images/videos
           - Assembles them with captions and audio
        
        ### 🎯 Tips for Great Videos:
        - **Be Specific**: Instead of "cats", try "funny cat behaviors explained"
        - **Use Numbers**: "5 tips", "Top 10", etc. work great
        - **Enable Auto-Visuals**: This is key for professional-looking videos
        - **Check APIs**: Make sure your API keys are configured in .env
        
        ### 🔑 Required API Keys (.env file):
        ```
        OPENAI_API_KEY=your_key_here
        PEXELS_API_KEY=your_key_here
        UNSPLASH_API_KEY=your_key_here
        PIXABAY_API_KEY=your_key_here
        ```
        """)
    
    with gr.Tab("ℹ️ About"):
        gr.Markdown("""
        ## 🎬 ContentForge AI Pro
        
        **Version**: 2.0 Enhanced
        
        ### Features:
        - ✅ AI-powered script generation
        - ✅ Natural text-to-speech
        - ✅ Multi-source visual search (Pexels, Unsplash, Pixabay)
        - ✅ Automatic video assembly
        - ✅ Professional captions
        - ✅ HD video export (1920x1080)
        
        ### Recent Improvements:
        - 🔧 Fixed visual asset downloading
        - 🎨 Better keyword extraction
        - 📹 Proper video/image integration
        - ⚡ Improved error handling
        - 🎯 Enhanced scene matching
        
        ### Technologies Used:
        - OpenAI GPT-4 for scripts
        - Edge TTS for voice synthesis
        - MoviePy for video editing
        - Multiple stock media APIs
        
        ---
        Made with ❤️ by ContentForge AI
        """)
    
    # State variables
    current_voice_file = gr.State()
    uploaded_assets = gr.State([])
    
    # Callback functions
    def voice_click_handler(script, use_ssml_param, rate_param, pitch_param, voice_style_param=DEFAULT_VOICE_STYLE):
        """Handle voice generation with SSML support"""
        if not script or len(script.strip()) < 20:
            gr.Warning("⚠️ Please generate a script first!")
            return None, None
        
        print(f"\n{'='*60}")
        print("🔊 GENERATING VOICE")
        print('='*60)
        
        try:
            # Extract narration first
            narration = extract_narration(script)
            
            print(f"Narration length: {len(narration)} characters")
            print(f"Preview: {narration[:100]}...")
            
            # Build voice settings
            voice_settings = {
                'rate': f"{rate_param:+d}%" if rate_param != 0 else '+0%',
                'pitch': f"{pitch_param:+d}Hz" if pitch_param != 0 else '+0Hz',
                'add_pauses': use_ssml_param,  # Use pause feature instead of SSML
                'voice_style': voice_style_param or DEFAULT_VOICE_STYLE,
            }
            
            if use_ssml_param:
                print(f"  Smart pauses enabled: rate={voice_settings['rate']}, pitch={voice_settings['pitch']}")
            
            # Create a new event loop for async operation
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                voice_file = loop.run_until_complete(_save_voice(script, VOICE_FILE, voice_settings))
            finally:
                loop.close()
            
            if voice_file and os.path.exists(voice_file):
                file_size = os.path.getsize(voice_file)
                print(f"\n✅ Voice generated successfully!")
                print(f"📁 File: {voice_file}")
                print(f"📊 Size: {file_size:,} bytes")
                print('='*60)
                
                gr.Info("✅ Voice generated successfully!")
                return voice_file, voice_file
            else:
                print("\n❌ Voice generation failed - no file created")
                print('='*60)
                gr.Warning("❌ Voice generation failed - no audio file created")
                return None, None
                
        except Exception as e:
            print(f"\n❌ Voice generation error: {str(e)}")
            import traceback
            traceback.print_exc()
            print('='*60)
            gr.Warning(f"❌ Voice generation failed: {str(e)}")
            return None, None
    
    def video_click_handler(script, voice_file_state, use_visuals, use_custom, use_dalle_param, force_dalle_param, orientation, subtitles_on=True):
        """Handle video generation"""
        if not script or len(script.strip()) < 20:
            gr.Warning("⚠️ Please generate a script first!")
            return None
        
        # Generate voice if needed
        if not voice_file_state or not os.path.exists(voice_file_state):
            print("\n⚠️ Voice not found - generating now...")
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                voice_file_state = loop.run_until_complete(_save_voice(script, VOICE_FILE))
            finally:
                loop.close()
            
            if not voice_file_state:
                gr.Warning("❌ Could not generate voice - video creation aborted")
                return None
        
        try:
            # Create video with all Phase 2.5 features
            result = create_enhanced_video(
                script, 
                voice_file_state, 
                use_visuals, 
                use_custom_assets=use_custom,
                use_dalle=use_dalle_param,
                force_dalle=force_dalle_param,
                orientation=orientation,
                show_subtitles=subtitles_on
            )
            
            if result and os.path.exists(result):
                gr.Info("✅ Video created successfully!")
                return result
            else:
                gr.Warning("❌ Video generation failed")
                return None
                
        except Exception as e:
            print(f"\n❌ Video generation error: {e}")
            import traceback
            traceback.print_exc()
            gr.Warning(f"❌ Video generation failed: {str(e)}")
            return None
    
    def handle_asset_upload(files):
        """Handle custom asset uploads"""
        if not files:
            visual_search.custom_assets = []
            return [], "No assets uploaded"
        
        try:
            asset_paths = []
            for file in files:
                # Get file path (Gradio provides a temporary path)
                if hasattr(file, 'name'):
                    file_path = file.name
                else:
                    file_path = str(file)
                
                if os.path.exists(file_path):
                    # Copy to temp directory for persistence
                    filename = os.path.basename(file_path)
                    dest_path = os.path.join(TEMP_DIR, f"custom_{filename}")
                    
                    import shutil
                    shutil.copy(file_path, dest_path)
                    asset_paths.append(dest_path)
            
            # Add to visual search
            visual_search.add_custom_assets(asset_paths)
            
            # Return status
            status_msg = f"✅ Loaded {len(asset_paths)} custom asset(s):\n"
            for path in asset_paths:
                status_msg += f"  • {os.path.basename(path)}\n"
            
            return asset_paths, status_msg
            
        except Exception as e:
            error_msg = f"❌ Error loading assets: {str(e)}"
            print(error_msg)
            import traceback
            traceback.print_exc()
            return [], error_msg
    
    # Connect components
    script_btn.click(
        generate_script_ui,
        inputs=[prompt, facts_context_box, auto_fetch_checkbox],
        outputs=script_out,
    ).then(
        lambda: gr.Info("✅ Script generated! Now click 'Generate Voice'"),
        inputs=None,
        outputs=None
    )
    
    voice_btn.click(
        voice_click_handler,
        inputs=[script_out, use_ssml, voice_rate, voice_pitch, voice_style],
        outputs=[voice_out, current_voice_file]
    )
    
    video_btn.click(
        video_click_handler,
        inputs=[script_out, current_voice_file, use_auto_visuals, use_custom_assets, use_dalle, force_dalle, video_orientation, show_subtitles],
        outputs=video_out
    )
    
    asset_upload.change(
        handle_asset_upload,
        inputs=asset_upload,
        outputs=[uploaded_assets, asset_status]
    )

if __name__ == "__main__":
    print("\n" + "="*60)
    print("🎬 CONTENTFORGE AI PRO - Enhanced Video Creation")
    print("="*60)
    print(f"\n📊 API Status:")
    print(f"  OpenAI: {'✅ Available' if openai.api_key else '❌ Not configured'}")
    print(f"  Visual APIs: {len(visual_search.apis)} configured")
    if visual_search.apis:
        for api_name, _ in visual_search.apis:
            print(f"    - {api_name.capitalize()}")
    print(f"\n📁 Project Directory: {PROJECT_DIR}")
    print(f"📁 Temp Assets: {TEMP_DIR}")
    print("="*60)
    print("\n🚀 Starting Gradio interface...")
    print("="*60)
    
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True,
        debug=True
    )
