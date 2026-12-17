fastAPI 
import os
import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import PlainTextResponse
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()

VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "mera_secret_verify_token")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

expenses = {}

ai_client = None
if GEMINI_API_KEY:
    from google import genai
    ai_client = genai.Client(api_key=GEMINI_API_KEY)


def generate_reply(user_phone: str, text: str) -> str:
    msg = text.strip()
    low = msg.lower()

    if low in {"hi", "hello", "hey", "namaste"}:
        return (
            "Namaste! Main aapka WhatsApp Assistant hoon.\n\n"
            "Try karein:\n"
            "- expense 150 chai\n"
            "- total\n"
            "- clear\n"
            "- help"
        )

    if low == "help":
        return (
            "Available commands:\n"
            "1. expense <amount> <note> — Kharcha save karein\n"
            "2. total — Kul kharcha dekhein\n"
            "3. clear — List reset karein\n"
            "4. Koi bhi sawal bhejein — AI reply milega"
        )

    if low.startswith("expense "):
        parts = msg.split(maxsplit=2)
        if len(parts) < 2:
            return "Format: expense 150 chai"
        try:
            amount = float(parts[1])
        except ValueError:
            return "Amount number mein likhein. Example: expense 150 chai"
        note = parts[2] if len(parts) > 2 else "General"
        expenses.setdefault(user_phone, []).append((amount, note))
        return f"Saved: Rs. {amount:.2f} ({note})"

    if low == "total":
        user_list = expenses.get(user_phone, [])
        if not user_list:
            return "Abhi koi expense save nahi hai. Try: expense 100 lunch"
        total_amt = sum(a for a, _ in user_list)
        lines = [f"- Rs. {a:.2f}: {n}" for a, n in user_list[-10:]]
        return "Aapke recent expenses:\n" + "\n".join(lines) + f"\n\nTotal: Rs. {total_amt:.2f}"

    if low == "clear":
        expenses[user_phone] = []
        return "Aapki expense list clear kar di gayi hai."

    if ai_client:
        try:
            response = ai_client.models.generate_content(
                model="gemini-2.5-flash",
                contents=f"Reply briefly in friendly Hinglish: {msg}",
            )
            return response.text or "Samajh nahi aaya, dobara try karein."
        except Exception as e:
            print("AI Error:", e)
            return "Abhi AI reply dene mein dikkat aa rahi hai. Thodi der baad try karein."

    return f"Aapne bheja: {msg}\n(Commands ke liye help likhein)"


async def send_whatsapp_message(to: str, body: str):
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": body},
    }
    async with httpx.AsyncClient(timeout=15) as client:
        res = await client.post(url, headers=headers, json=payload)
        if res.status_code >= 400:
            print("WhatsApp API Error:", res.status_code, res.text)


@app.get("/")
async def home():
    return {"status": "WhatsApp bot is running"}


@app.get("/webhook")
async def verify_webhook(request: Request):
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN and challenge:
        return PlainTextResponse(content=challenge, status_code=200)
    raise HTTPException(status_code=403, detail="Verification failed")


@app.post("/webhook")
async def receive_webhook(request: Request):
    data = await request.json()
    try:
        entries = data.get("entry", [])
        for entry in entries:
            for change in entry.get("changes", []):
                value = change.get("value", {})
                messages = value.get("messages", [])
                for message in messages:
                    if message.get("type") == "text":
                        sender = message["from"]
                        text = message["text"]["body"]
                        reply = generate_reply(sender, text)
                        await send_whatsapp_message(sender, reply)
    except Exception as e:
        print("Webhook Error:", e)

    return {"status": "ok"}
  
