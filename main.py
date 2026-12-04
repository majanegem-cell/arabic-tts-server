import io
import edge_tts
from gtts import gTTS
from fastapi import FastAPI, Query
from fastapi.responses import StreamingResponse

app = FastAPI()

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
