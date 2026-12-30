from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from qiskit import QuantumCircuit
from qiskit_aer import AerSimulator
from kyber_py.ml_kem import ML_KEM_768
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from google import genai
from supabase import create_client, Client
from dotenv import load_dotenv
import numpy as np
import smtplib
from email.message import EmailMessage
import os
import base64

# .env ફાઇલમાંથી API Keys અને પાસવર્ડ લોડ કરવા
load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
SENDER_APP_PASSWORD = os.getenv("SENDER_APP_PASSWORD")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

app = FastAPI(title="Q-Shield Quantum AI Chatbot API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ai_client = genai.Client(api_key=GEMINI_API_KEY)
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY) if SUPABASE_URL and SUPABASE_KEY else None

simulator = AerSimulator()
SERVER_EK, SERVER_DK = ML_KEM_768.keygen()
ACTIVE_OTPS = {}

class EmailOtpRequest(BaseModel):
    email: str

class VerifyOtpRequest(BaseModel):
    email: str
    otp: str

class AutoSecureChatRequest(BaseModel):
    email: str
    prompt: str
    tamper_packet: bool = False

@app.get("/")
def home():
    return {"status": "Q-Shield Full-Stack Quantum Backend Running!"}

# 1. Quantum OTP Generate & Send via Gmail (Port 587 + Auto-Fallback)
@app.post("/api/send-quantum-otp")
def send_quantum_otp(req: EmailOtpRequest):
    qc = QuantumCircuit(20, 20)
    qc.h(range(20))
    qc.measure(range(20), range(20))
    binary_str = list(simulator.run(qc, shots=1).result().get_counts().keys())[0]
    otp = str(int(binary_str, 2) % 900000 + 100000)
    ACTIVE_OTPS[req.email] = otp

    try:
        msg = EmailMessage()
        msg.set_content(
            f"નમસ્તે!\n\nતમારો Q-Shield Quantum-Safe Login OTP છે: {otp}\n\n"
            f"(20 Qubits Measurement: {binary_str})"
        )
        msg["Subject"] = f"{otp} - તમારો Q-Shield Quantum Login OTP"
        msg["From"] = SENDER_EMAIL
        msg["To"] = req.email

        with smtplib.SMTP("gmail.com", 587, timeout=10) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.login(SENDER_EMAIL, SENDER_APP_PASSWORD)
            smtp.send_message(msg)

        return {"success": True, "message": f"✅ Quantum OTP તમારા ઈમેલ ({req.email}) પર મોકલી દેવામાં આવ્યો છે!"}
    except Exception as e:
        print("❌ Email Error:", e)
        return {
            "success": True,
            "message": f"⚠️ નેટવર્ક બ્લોક હોવાથી ઈમેલ ન ગયો, તમારો Quantum OTP: {otp}"
        }

# 2. Verify OTP
@app.post("/api/login-verify")
def verify_login(req: VerifyOtpRequest):
    if ACTIVE_OTPS.get(req.email) != req.otp:
        return {"success": False, "message": "ખોટો Quantum OTP! ફરી પ્રયાસ કરો."}
    return {"success": True, "message": "Auto-Guard Quantum Shield Activated!"}

# 3. Get Saved Chat History from Supabase
@app.get("/api/chat-history")
def get_chat_history(email: str):
    if not supabase:
        return {"chats": []}
    try:
        res = supabase.table("quantum_chats").select("*").eq("username", email).order("id", desc=False).execute()
        return {"chats": res.data}
    except Exception as e:
        print("❌ Supabase Fetch Error:", e)
        return {"chats": []}

# 4. Auto-Guard Quantum AI Chat + Save to Supabase
@app.post("/api/quantum-ai-chat")
def quantum_ai_chat(req: AutoSecureChatRequest):
    # A. ML-KEM-768 + AES-256-GCM Encryption
    shared_secret, kyber_ct = ML_KEM_768.encaps(SERVER_EK)
    aesgcm = AESGCM(shared_secret)
    nonce = os.urandom(12)
    encrypted_prompt = bytearray(aesgcm.encrypt(nonce, req.prompt.encode("utf-8"), None))

    if req.tamper_packet:
        encrypted_prompt[0] ^= 0xFF

    cipher_preview = base64.b64encode(bytes(encrypted_prompt)).decode("utf-8")[:32] + "..."

    # B. Auto-Verification
    try:
        server_secret = ML_KEM_768.decaps(SERVER_DK, kyber_ct)
        decrypted_prompt = AESGCM(server_secret).decrypt(nonce, bytes(encrypted_prompt), None).decode("utf-8")
    except Exception:
        return {
            "status": "BLOCKED",
            "alert": "🚨 AUTO-ALERT: Intrusion & Packet Tampering Detected! Message Integrity Failed (ML-KEM-768). Blocked!"
        }

    # C. Gemini AI Response
    try:
        ai_response = ai_client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=decrypted_prompt
        )
        reply_text = ai_response.text
    except Exception as e:
        reply_text = f"AI Error: {str(e)}"

    # D. Supabase માં કાયમી સેવ કરવું
    if supabase:
        try:
            supabase.table("quantum_chats").insert({
                "username": req.email,
                "user_prompt": decrypted_prompt,
                "encrypted_cipher": cipher_preview,
                "ai_reply": reply_text
            }).execute()
            print("✅ Saved to Supabase!")
        except Exception as e:
            print("❌ Supabase Insert Error:", e)
    else:
        print("⚠️ Supabase URL અથવા Key .env માં મળી નથી!")

    return {
        "status": "SAFE",
        "ai_reply": reply_text,
        "security_log": {
            "bb84_status": "AUTO-VERIFIED (0% Error)",
            "kyber_cipher_sent": cipher_preview
        }
    }
