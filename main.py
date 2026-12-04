import io
import edge_tts
from gtts import gTTS
from fastapi import FastAPI, Query
from fastapi.responses import StreamingResponse

app = FastAPI()

VOICE_MAP = {
    "ar": "ar-SA-HamedNeural",
    "male": "ar-SA-HamedNeural",
    "female": "ar-SA-ZariyahNeural",
    "eg_male": "ar-EG-ShakirNeural",
    "eg_female": "ar-EG-SalmaNeural",
    "ae_male": "ar-AE-HamdanNeural",
}

@app.get("/speak")
async def speak(
    text: str = Query(..., min_length=1),
    voice: str = Query("ar")
):
    selected_voice = VOICE_MAP.get(voice, voice if "Neural" in voice else "ar-SA-HamedNeural")

    try:
        communicate = edge_tts.Communicate(text=text, voice=selected_voice, rate="+5%")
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
