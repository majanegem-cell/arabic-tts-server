import io
import os
import random
import edge_tts
from gtts import gTTS
from fastapi import FastAPI, Query
from fastapi.responses import StreamingResponse

app = FastAPI(title="Arabic TTS Server")

VOICE_MAP = {
    "ar": "ar-SA-HamedNeural",
    "male": "ar-SA-HamedNeural",
    "female": "ar-SA-ZariyahNeural",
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


def _try_gemini_tts(text: str, voice_key: str) -> io.BytesIO | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        gemini_voice = "Puck" if "female" in voice_key.lower() else "Charon"

        prompt = (
            "تحدث كـ معلّق سباقات عربي حيّ وطبيعي جداً، بنبرة حماسية واقعية "
            "مع وقفات قصيرة وواضحة، دون أي طابع آلي:\n"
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
    engine: str = Query("gemini")
):
    if engine in ("gemini", "auto"):
        gemini_audio = _try_gemini_tts(text=text, voice_key=voice)
        if gemini_audio is not None:
            return StreamingResponse(gemini_audio, media_type="audio/mpeg")

    selected_voice = VOICE_MAP.get(
        voice,
        voice if "Neural" in voice else "ar-SA-HamedNeural"
    )

    try:
        rate = f"{random.randint(-2, 2):+d}%"
        pitch = f"{random.randint(-2, 2):+d}Hz"
        communicate = edge_tts.Communicate(
            text=text,
            voice=selected_voice,
            rate=rate,
            pitch=pitch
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

    tts = gTTS(text=text, lang="ar")
    fallback_buffer = io.BytesIO()
    tts.write_to_fp(fallback_buffer)
    fallback_buffer.seek(0)
    return StreamingResponse(fallback_buffer, media_type="audio/mpeg")
