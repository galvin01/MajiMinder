from fastapi import FastAPI, Request, Form
from fastapi.responses import PlainTextResponse
from typing import Dict, List, Optional
import hashlib
from dotenv import load_dotenv
import africastalking
import os
sms = africastalking.SMS
app = FastAPI(title="MajiMinder USSD System")
# Fake in-memory DB
fake_db: Dict[str, Dict] = {}
# -----------------------------
# Utility Functions
# -----------------------------
def hash_pin(pin: str) -> str:
    return hashlib.sha256(pin.encode()).hexdigest()
async def get_profile(phone: str) -> Dict:
    return fake_db.get(phone, {
        "registered": False,
        "lang": "sw",
        "failed_attempts": 0
    })
async def register_user(phone: str, county: str, crops: List[str], pin: str, lang: str):
    fake_db[phone] = {
        "registered": True,
        "county": county,
        "crops": crops,
        "pin_hash": hash_pin(pin),
        "lang": lang,
        "failed_attempts": 0
    }
async def verify_pin(phone: str, pin: str) -> bool:
    profile = await get_profile(phone)
    return profile.get("pin_hash") == hash_pin(pin)
async def increment_failed(phone: str):
    profile = await get_profile(phone)
    profile["failed_attempts"] = profile.get("failed_attempts", 0) + 1
    fake_db[phone] = profile
async def get_daily_advice(profile: Dict) -> str:
    if profile.get("lang") == "sw":
        return "Leo mvua 35%. Panda mahindi wiki ijayo. Usimwagilie sana."
    return "Rain chance 35%. Plant maize next week. Avoid over-watering."
async def report_rain(phone: str, rained: bool, amount: Optional[int]):
    print(f"Rain report from {phone} -> {rained} {amount}")
# -----------------------------
# USSD Endpoint
# -----------------------------
@app.post("/ussd/callback")
async def ussd_callback(
    request: Request,
    sessionId: str = Form(...),
    serviceCode: str = Form(...),
    phoneNumber: str = Form(...),
    text: str = Form(default="")
):
    inputs = text.split("*") if text else []
    profile = await get_profile(phoneNumber)
    lang = profile.get("lang", "sw")
    def t(en, sw):
        return sw if lang == "sw" else en
    response = ""
    # -------------------------
    # FIRST SCREEN
    # -------------------------
    if text == "":
        if not profile["registered"]:
            intro_text = t(
                "Kenya's 7.5 million smallholder farmers grow about three-quarters of the country's food but are being hammered by climate change. Rains are unpredictable—late starts, early stops, heavy bursts or none at all—wiping out 30–50% of maize yields for many. MajiMinder delivers simple, timely, truly local advice directly on basic phones—no data or fees required.\n\n1. Who we are\n2. Jiandikishe / Register\n3. Ondoka / Exit",
                "Wakulima wadogo milioni 7.5 nchini Kenya hutoa karibu robo tatu ya chakula cha nchi lakini wanateseka sana na mabadiliko ya tabianchi. Mvua hazitabiriki—kuchelewa kuanza, kuisha mapema, kuja kwa nguvu au kutokuja kabisa—hivyo kupoteza 30–50% ya mavuno ya mahindi kwa wengi. MajiMinder inatoa ushauri rahisi, wa haraka, wa eneo lako moja kwa moja kwenye simu za kawaida—hakuna data au ada inayohitajika.\n\n1. Sisi ni nani\n2. Jiandikishe\n3. Ondoka"
            )
            response = "CON " + intro_text
        else:
            response = "CON " + t(
                "Enter your 4 digit PIN",
                "Weka PIN yako ya tarakimu 4"
            )
    # -------------------------
    # UNREGISTERED FIRST-LEVEL CHOICES
    # -------------------------
    elif not profile["registered"] and len(inputs) == 1:
        choice = inputs[0]
        if choice == "1":  # Who we are
            about_text = t(
                "MajiMinder is a simple USSD service for smallholder farmers. We combine satellite weather data, nearby farmer rain reports, and easy rules to give advice tailored to your exact location—all via your basic phone. No app, no internet, low/no cost. Helping farmers adapt to changing climate and improve yields.",
                "MajiMinder ni huduma rahisi ya USSD kwa wakulima wadogo. Tunachanganya data za hali ya hewa za satelaiti, ripoti za mvua kutoka wakulima wa karibu, na kanuni rahisi kutoa ushauri unaofaa eneo lako haswa—yote kupitia simu yako ya kawaida. Hakuna app, hakuna intaneti, gharama ya chini/hakuna. Inawasaidia wakulima kubadilika na tabianchi inayobadilika na kuboresha mavuno."
            )
            response = "END " + about_text + "\n\nDial again to register."
        elif choice == "2":  # Register
            response = "CON " + t(
                "Choose language\n1. Swahili\n2. English",
                "Chagua lugha\n1. Kiswahili\n2. Kiingereza"
            )
        elif choice == "3":  # Exit
            response = "END " + t(
                "Goodbye. Dial again anytime.",
                "Kwaheri. Piga tena wakati wowote."
            )
        else:
            response = "END " + t("Invalid choice", "Chaguo si sahihi")
    # -------------------------
    # REGISTRATION FLOW (after choosing 2)
    # -------------------------
    elif not profile["registered"] and inputs[0] == "2":
        if len(inputs) == 2:
            response = "CON " + t(
                "Choose County\n1. Kiambu\n2. Machakos\n3. Nakuru",
                "Chagua Kaunti\n1. Kiambu\n2. Machakos\n3. Nakuru"
            )
        elif len(inputs) == 3:
            response = "CON " + t(
                "Choose Crop\n1. Maize\n2. Beans\n3. Potatoes",
                "Chagua zao\n1. Mahindi\n2. Maharage\n3. Viazi"
            )
        elif len(inputs) == 4:
            response = "CON " + t(
                "Set 4 digit PIN",
                "Weka PIN ya tarakimu 4"
            )
        elif len(inputs) == 5:
            pin = inputs[4]
            if not pin.isdigit() or len(pin) != 4:
                response = "CON " + t(
                    "Invalid PIN. Enter 4 digits",
                    "PIN si sahihi. Weka tarakimu 4"
                )
            else:
                lang = "sw" if inputs[1] == "1" else "en"
                county = {"1": "Kiambu", "2": "Machakos", "3": "Nakuru"}.get(inputs[2], "Unknown")
                crop_map = {"1": "Maize", "2": "Beans", "3": "Potatoes"}
                crops = [crop_map.get(inputs[3], "Maize")]
                await register_user(phoneNumber, county, crops, pin, lang)
                response = "END " + t(
                    "Registration successful. Dial again.",
                    "Umesajiliwa. Piga tena."
                )
    # -------------------------
    # PIN VERIFICATION
    # -------------------------
    elif profile["registered"] and len(inputs) == 1:
        pin = inputs[0]
        if await verify_pin(phoneNumber, pin):
            profile["failed_attempts"] = 0
            fake_db[phoneNumber] = profile
            response = "CON " + t(
                "1. Daily Advice\n2. Report Rain\n3. My Farm\n0. Exit",
                "1. Ushauri Leo\n2. Ripoti Mvua\n3. Shamba Langu\n0. Ondoka"
            )
        else:
            await increment_failed(phoneNumber)
            profile = await get_profile(phoneNumber)
            attempts = profile.get("failed_attempts")
            if attempts >= 3:
                response = "END " + t(
                    "Too many wrong PIN attempts",
                    "PIN nyingi zisizo sahihi"
                )
            else:
                response = "CON " + t(
                    f"Wrong PIN ({attempts}/3). Try again",
                    f"PIN si sahihi ({attempts}/3). Jaribu tena"
                )
    # -------------------------
    # MAIN MENU
    # -------------------------
    elif profile["registered"] and len(inputs) > 1:
        pin = inputs[0]
        choice = inputs[1]
        if not await verify_pin(phoneNumber, pin):
            response = "END " + t(
                "Session expired. Dial again.",
                "Session imeisha. Piga tena."
            )
        elif choice == "1":
            advice = await get_daily_advice(profile)
            response = "END " + advice
        elif choice == "2":
            if len(inputs) == 2:
                response = "CON " + t(
                    "Did it rain?\n1. Yes\n0. No",
                    "Mvua imenyesha?\n1. Ndiyo\n0. Hapana"
                )
            elif len(inputs) == 3:
                if inputs[2] == "0":
                    await report_rain(phoneNumber, False, None)
                    response = "END " + t(
                        "Report received",
                        "Ripoti imepokelewa"
                    )
                else:
                    response = "CON " + t(
                        "Enter rain amount mm",
                        "Weka kiasi cha mvua mm"
                    )
            elif len(inputs) == 4:
                amount = int(inputs[3]) if inputs[3].isdigit() else 0
                await report_rain(phoneNumber, True, amount)
                response = "END " + t(
                    "Rain report saved",
                    "Ripoti imehifadhiwa"
                )
        elif choice == "3":
            response = "END " + t(
                f"Farm: {profile['county']} Crops: {', '.join(profile['crops'])}",
                f"Shamba: {profile['county']} Mazao: {', '.join(profile['crops'])}"
            )
        else:
            response = "END " + t(
                "Invalid choice",
                "Chaguo si sahihi"
            )
    else:
        response = "END Invalid request"
    return PlainTextResponse(response)