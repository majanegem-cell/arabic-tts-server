import io
import os
import random
import edge_tts
from gtts import gTTS
from fastapi import FastAPI, Query
from fastapi.responses import StreamingResponse

app = FastAPI(title="Arabic TTS Server")

VOICE_MAP = {
    # الافتراضي والسعودي
    "ar": "ar-SA-HamedNeural",
    "male": "ar-SA-HamedNeural",
    "female": "ar-SA-ZariyahNeural",
    "sa_male": "ar-SA-HamedNeural",
    "sa_female": "ar-SA-ZariyahNeural",

    # الأردني
    "jo_male": "ar-JO-TaimNeural",
    "jo_female": "ar-JO-SanaNeural",

    # الفلسطيني
    "ps_male": "ar-JO-TaimNeural",
    "ps_female": "ar-PS-FarahNeural",

    # السوري
    "sy_male": "ar-SY-LaithNeural",
    "sy_female": "ar-SY-AmanyNeural",

    # اللبناني
    "lb_male": "ar-LB-RamiNeural",
    "lb_female": "ar-LB-LaylaNeural",

    # العراقي
    "iq_male": "ar-IQ-BasselNeural",
    "iq_female": "ar-IQ-RanaNeural",

    # المصري
    "eg_male": "ar-EG-ShakirNeural",
    "eg_female": "ar-EG-SalmaNeural",

    # الإماراتي
    "ae_male": "ar-AE-HamdanNeural",
    "ae_female": "ar-AE-FatimaNeural",

    # القطري
    "qa_male": "ar-QA-MoazNeural",
    "qa_female": "ar-QA-AmalNeural",

    # الكويتي
    "kw_male": "ar-KW-FahedNeural",
    "kw_female": "ar-KW-NouraNeural",

    # البحريني
    "bh_male": "ar-BH-AliNeural",
    "bh_female": "ar-BH-LailaNeural",

    # العماني
    "om_male": "ar-OM-AbdullahNeural",
    "om_female": "ar-OM-AyshaNeural",

    # اليمني
    "ye_male": "ar-YE-SalehNeural",
    "ye_female": "ar-YE-MaryamNeural",

    # المغربي
    "ma_male": "ar-MA-JamalNeural",
    "ma_female": "ar-MA-MounaNeural",

    # التونسي
    "tn_male": "ar-TN-HediNeural",
    "tn_female": "ar-TN-ReemNeural",

    # الجزائري
    "dz_male": "ar-DZ-IsmaelNeural",
    "dz_female": "ar-DZ-AminaNeural",
}

DIALECT_HINT = {
    "jo": "باللهجة الأردنية",
    "ps": "باللهجة الفلسطينية",
    "sy": "باللهجة السورية",
    "lb": "باللهجة اللبنانية",
    "iq": "باللهجة العراقية",
    "eg": "باللهجة المصرية",
    "ae": "باللهجة الإماراتية",
    "qa": "باللهجة القطرية",
    "kw": "باللهجة الكويتية",
    "bh": "باللهجة البحرينية",
    "om": "باللهجة العمانية",
    "ye": "باللهجة اليمنية",
    "ma": "باللهجة المغربية",
    "tn": "باللهجة التونسية",
    "dz": "باللهجة الجزائرية",
    "sa": "باللهجة السعودية",
}


def _random_rate() -> str:
    val = random.randint(-3, 2)
    return f"{val:+d}%"


def _random_pitch() -> str:
    val = random.randint(-2, 3)
    return f"{val:+d}Hz"


def _try_gemini_tts(text: str, voice_key: str) -> io.BytesIO | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        prefix = voice_key.split("_")[0].lower() if "_" in voice_key else ""
        dialect_label = DIALECT_HINT.get(prefix, "باللغة العربية")
        gemini_voice = "Puck" if "female" in voice_key.lower() else "Charon"

        prompt = (
            f"اقرأ النص التالي {dialect_label} بنبرة معلّق سباقات متحمس وطبيعي، "
            "مع وقفات خفيفة وواضحة بين الجمل، وبأسلوب بشري حيّ غير آلي:\n"
            f"{text}"
        )

        response = client.models.generate_content(
            model="gemini-2.5-flash-preview-tts",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name=gemini_voice
                        )
                    )
                ),
            ),
        )

        for cand in getattr(response, "candidates", []) or []:
            content = getattr(cand, "content", None)
            for part in getattr(content, "parts", []) or []:
                inline = getattr(part, "inline_data", None)
                if inline and getattr(inline, "data", None):
                    buf = io.BytesIO(inline.data)
                    buf.seek(0)
                    return buf
    except Exception:
        return None

    return None


@app.get("/voices")
async def list_voices():
    return {
        "count": len(VOICE_MAP),
        "voices": VOICE_MAP,
    }


@app.get("/speak")
async def speak(
    text: str = Query(..., min_length=1),
    voice: str = Query("ar"),
    engine: str = Query("edge")
):
    selected_voice = VOICE_MAP.get(
        voice,
        voice if "Neural" in voice else "ar-SA-HamedNeural"
    )

    if engine == "gemini":
        gemini_audio = _try_gemini_tts(text=text, voice_key=voice)
        if gemini_audio is not None:
            return StreamingResponse(gemini_audio, media_type="audio/mpeg")

    try:
        communicate = edge_tts.Communicate(
            text=text,
            voice=selected_voice,
            rate=_random_rate(),
            pitch=_random_pitch()
        )
        audio_buffer = io.BytesIO()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_buffer.write(chunk["data"])

        if audio_buffer.tell() > 0:
            audio_buffer.seek(0)
            return StreamingResponse(audio_buffer, media_type="audio/mpeg")
    except Exception:
        pass

    if engine != "gemini":
        gemini_audio = _try_gemini_tts(text=text, voice_key=voice)
        if gemini_audio is not None:
            return StreamingResponse(gemini_audio, media_type="audio/mpeg")

    tts = gTTS(text=text, lang="ar")
    fallback_buffer = io.BytesIO()
    tts.write_to_fp(fallback_buffer)
    fallback_buffer.seek(0)
    return StreamingResponse(fallback_buffer, media_type="audio/mpeg")
