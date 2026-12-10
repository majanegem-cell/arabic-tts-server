import base64
import io
import os
import random
import re
import struct
import edge_tts
import httpx
from fastapi import FastAPI, Query
from fastapi.responses import PlainTextResponse, StreamingResponse
from gtts import gTTS

app = FastAPI(title="Arabic TTS Server")

ELEVENLABS_VOICES = {
    "bella_levantine": {
        "voice_id": "hpp4J3VqNfWAUOO0d1Us",
        "ar": "بيلا شامية",
        "en": "Bella Levantine",
    },
    "bella": {
        "voice_id": "hpp4J3VqNfWAUOO0d1Us",
        "ar": "بيلا شامية",
        "en": "Bella Levantine",
    },
    "بيلا شامية": {
        "voice_id": "hpp4J3VqNfWAUOO0d1Us",
        "ar": "بيلا شامية",
        "en": "Bella Levantine",
    },
}

VOICE_MAP = {
    "ar": "ar-SA-HamedNeural",
    "male": "ar-SA-HamedNeural",
    "female": "ar-SA-ZariyahNeural",
    "bella_levantine": "ar-SY-AmanyNeural",
    "sa_male": "ar-SA-HamedNeural",
    "sa_female": "ar-SA-ZariyahNeural",
    "jo_male": "ar-JO-TaimNeural",
    "jo_female": "ar-JO-SanaNeural",
    "ps_male": "ar-JO-TaimNeural",
    "ps_female": "ar-PS-FarahNeural",
    "sy_male": "ar-SY-LaithNeural",
    "sy_female": "ar-SY-AmanyNeural",
    "lb_male": "ar-LB-RamiNeural",
    "lb_female": "ar-LB-LaylaNeural",
    "iq_male": "ar-IQ-BasselNeural",
    "iq_female": "ar-IQ-RanaNeural",
    "eg_male": "ar-EG-ShakirNeural",
    "eg_female": "ar-EG-SalmaNeural",
    "ae_male": "ar-AE-HamdanNeural",
    "ae_female": "ar-AE-FatimaNeural",
    "qa_male": "ar-QA-MoazNeural",
    "qa_female": "ar-QA-AmalNeural",
    "kw_male": "ar-KW-FahedNeural",
    "kw_female": "ar-KW-NouraNeural",
    "bh_male": "ar-BH-AliNeural",
    "bh_female": "ar-BH-LailaNeural",
    "om_male": "ar-OM-AbdullahNeural",
    "om_female": "ar-OM-AyshaNeural",
    "ye_male": "ar-YE-SalehNeural",
    "ye_female": "ar-YE-MaryamNeural",
    "ma_male": "ar-MA-JamalNeural",
    "ma_female": "ar-MA-MounaNeural",
    "tn_male": "ar-TN-HediNeural",
    "tn_female": "ar-TN-ReemNeural",
    "dz_male": "ar-DZ-IsmaelNeural",
    "dz_female": "ar-DZ-AminaNeural",
}

DIALECT_HINTS = {
    "lb": "باللهجة اللبنانية الطبيعية والواضحة والهادئة",
    "jo": "باللهجة الأردنية الطبيعية والواضحة والهادئة",
    "ps": "باللهجة الفلسطينية الشامية الطبيعية والواضحة والهادئة",
    "sy": "باللهجة السورية الطبيعية والواضحة والهادئة",
    "eg": "باللهجة المصرية الطبيعية والواضحة والهادئة",
    "sa": "باللهجة السعودية الواضحة والهادئة",
    "ae": "باللهجة الإماراتية الواضحة والهادئة",
    "iq": "باللهجة العراقية الواضحة والهادئة",
}


def _format_number_match(match: re.Match) -> str:
    digits = match.group(0)
    try:
        val = int(digits)
        if val >= 1000:
            return f" {val:,} "
        return f" {val} "
    except ValueError:
        return f" {digits} "


def _prepare_text_for_speech(raw_text: str) -> str:
    """
    ينظف النص ويرتّب الأرقام والوقفات حتى لا يدمج المحرك الكلمات أو يبتلع المقاطع.
    """
    cleaned = (raw_text or "").strip()
    if not cleaned:
        return ""

    # إزالة الرموز غير المنطوقة التي قد تربك النطق
    cleaned = re.sub(r"[\*\#\`\~\^\|\<\>\[\]\{\}\_\\]+", " ", cleaned)

    # فصل الأرقام عن الكلمات وتنسيق الآلاف
    cleaned = re.sub(r"\d+", _format_number_match, cleaned)

    # توحيد الفراغات وعلامات الترقيم
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"\s*([،؛,.!?؟])\s*", r"\1 ", cleaned)
    cleaned = re.sub(r"([،؛,.!?؟])\1+", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    # تقسيم الجمل الطويلة قليلاً بفاصلة لالتقاط نفس واضح
    words = cleaned.split(" ")
    if len(words) >= 7 and "،" not in cleaned and "." not in cleaned and "!" not in cleaned and "؟" not in cleaned:
        mid = len(words) // 2
        words[mid - 1] = words[mid - 1] + "،"
        cleaned = " ".join(words)

    if cleaned[-1] not in ".!؟،؛":
        cleaned += "."

    return cleaned


def _pcm_to_wav(pcm_data: bytes, sample_rate: int = 24000, num_channels: int = 1, bits_per_sample: int = 16) -> io.BytesIO:
    byte_rate = sample_rate * num_channels * (bits_per_sample // 8)
    block_align = num_channels * (bits_per_sample // 8)
    data_size = len(pcm_data)

    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        num_channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        data_size,
    )
    out = io.BytesIO()
    out.write(header)
    out.write(pcm_data)
    out.seek(0)
    return out


def _get_dialect_hint(voice_key: str) -> str:
    prefix = (voice_key or "").split("_")[0].lower()
    return DIALECT_HINTS.get(prefix, "بالعربية الواضحة والهادئة والمريحة")


def _resolve_elevenlabs_voice_id(voice: str) -> str | None:
    cleaned = (voice or "").strip()
    if not cleaned:
        return None
    lower = cleaned.lower()
    if lower in ELEVENLABS_VOICES:
        return ELEVENLABS_VOICES[lower]["voice_id"]
    if cleaned in ELEVENLABS_VOICES:
        return ELEVENLABS_VOICES[cleaned]["voice_id"]
    if cleaned == "hpp4J3VqNfWAUOO0d1Us":
        return cleaned
    return None


async def _try_elevenlabs_tts(text: str, voice_id: str) -> tuple[io.BytesIO, str] | None:
    api_key = os.getenv("ELEVENLABS_API_KEY")
    if not api_key:
        print("[TTS] ELEVENLABS_API_KEY is missing in environment.", flush=True)
        return None

    try:
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        headers = {
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        }
        payload = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.58,
                "similarity_boost": 0.75,
                "style": 0.0,
                "use_speaker_boost": True,
            },
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, headers=headers, json=payload)

        if resp.status_code != 200:
            print(f"[TTS] ElevenLabs status {resp.status_code}: {resp.text[:300]}", flush=True)
            return None

        audio_bytes = resp.content
        if not audio_bytes:
            print("[TTS] ElevenLabs returned empty audio.", flush=True)
            return None

        print(f"[TTS] ElevenLabs TTS succeeded | voice_id={voice_id} | bytes={len(audio_bytes)}", flush=True)
        buf = io.BytesIO(audio_bytes)
        buf.seek(0)
        return buf, "audio/mpeg"
    except Exception as exc:
        print(f"[TTS] ElevenLabs TTS error -> falling back: {exc}", flush=True)
        return None


async def _try_gemini_tts(text: str, voice_key: str) -> tuple[io.BytesIO, str] | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("[TTS] GEMINI_API_KEY is missing in environment.", flush=True)
        return None

    try:
        gemini_voice = "Puck" if "female" in voice_key.lower() else "Charon"
        dialect_hint = _get_dialect_hint(voice_key)

        prompt = (
            f"أنت معلق مباراة محترف وواضح {dialect_hint}. "
            "انطق العبارة التالية بإيقاع هادئ ومتزن وواضح في كل حرف وكلمة ورقم، "
            "وانطق الأرقام بوضوح وتمهل مع وقفة خفيفة بعد الفواصل والنقاط ودون استعجال:\n"
            f"{text}"
        )

        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.5-flash-preview-tts:generateContent?key={api_key}"
        )

        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt}
                    ]
                }
            ],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {
                            "voiceName": gemini_voice
                        }
                    }
                },
            },
        }

        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(url, json=payload)

        if resp.status_code != 200:
            print(f"[TTS] Gemini REST status {resp.status_code}: {resp.text[:300]}", flush=True)
            return None

        data_json = resp.json()
        for cand in data_json.get("candidates") or []:
            content = cand.get("content") or {}
            for part in content.get("parts") or []:
                inline = part.get("inlineData") or part.get("inline_data") or {}
                b64_data = inline.get("data")
                mime = (inline.get("mimeType") or inline.get("mime_type") or "").lower()
                if b64_data:
                    raw_bytes = base64.b64decode(b64_data) if isinstance(b64_data, str) else bytes(b64_data)
                    print(
                        f"[TTS] Gemini TTS succeeded | voice={gemini_voice} | mime={mime or 'pcm'} | bytes={len(raw_bytes)}",
                        flush=True,
                    )
                    if "wav" in mime:
                        buf = io.BytesIO(raw_bytes)
                        buf.seek(0)
                        return buf, "audio/wav"
                    if "mp3" in mime or "mpeg" in mime:
                        buf = io.BytesIO(raw_bytes)
                        buf.seek(0)
                        return buf, "audio/mpeg"

                    return _pcm_to_wav(raw_bytes), "audio/wav"

        print("[TTS] Gemini REST returned no audio inlineData.", flush=True)
    except Exception as exc:
        print(f"[TTS] Gemini TTS error -> falling back: {exc}", flush=True)

    return None


@app.get("/health", response_class=PlainTextResponse)
async def health():
    return "ok"


@app.get("/voices")
async def list_voices():
    return {
        "elevenlabs_voices": ELEVENLABS_VOICES,
        "count": len(VOICE_MAP),
        "voices": VOICE_MAP,
    }


@app.get("/speak")
async def speak(
    text: str = Query(..., min_length=1),
    voice: str = Query("ar"),
    engine: str = Query("auto")
):
    prepared_text = _prepare_text_for_speech(text) or text.strip()

    resolved_el_id = _resolve_elevenlabs_voice_id(voice)
    if engine == "elevenlabs" or (engine in ("auto", "gemini") and resolved_el_id is not None):
        target_id = resolved_el_id or "hpp4J3VqNfWAUOO0d1Us"
        el_result = await _try_elevenlabs_tts(text=prepared_text, voice_id=target_id)
        if el_result is not None:
            audio_buf, media_type = el_result
            return StreamingResponse(audio_buf, media_type=media_type)

    if engine in ("gemini", "auto"):
        gemini_result = await _try_gemini_tts(text=prepared_text, voice_key=voice)
        if gemini_result is not None:
            audio_buf, media_type = gemini_result
            return StreamingResponse(audio_buf, media_type=media_type)

    selected_voice = VOICE_MAP.get(
        voice,
        voice if "Neural" in voice else "ar-SA-HamedNeural"
    )

    try:
        rate = f"{random.randint(-12, -7):+d}%"
        pitch = f"{random.randint(-2, 0):+d}Hz"
        communicate = edge_tts.Communicate(
            text=prepared_text,
            voice=selected_voice,
            rate=rate,
            pitch=pitch
        )
        audio_buffer = io.BytesIO()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_buffer.write(chunk["data"])

        if audio_buffer.tell() > 0:
            print(f"[TTS] Using edge-tts fallback | voice={selected_voice} | rate={rate} | pitch={pitch}", flush=True)
            audio_buffer.seek(0)
            return StreamingResponse(audio_buffer, media_type="audio/mpeg")
    except Exception as exc:
        print(f"[TTS] edge-tts error -> falling back to gTTS: {exc}", flush=True)

    tts = gTTS(text=prepared_text, lang="ar")
    fallback_buffer = io.BytesIO()
    tts.write_to_fp(fallback_buffer)
    fallback_buffer.seek(0)
    print("[TTS] Using gTTS last fallback", flush=True)
    return StreamingResponse(fallback_buffer, media_type="audio/mpeg")
