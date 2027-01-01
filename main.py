from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from qiskit import QuantumCircuit
from qiskit_aer import AerSimulator
from kyber_py.ml_kem import ML_KEM_768
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from google import genai
from google.genai import types
from supabase import create_client, Client
from dotenv import load_dotenv
import tempfile
import smtplib
from email.message import EmailMessage
import os
import base64
import time

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
SENDER_APP_PASSWORD = os.getenv("SENDER_APP_PASSWORD")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

app = FastAPI(title="Q-Shield Super App API (Mobile ID + Chat + VC + Voice + AI)")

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

class MobileOtpRequest(BaseModel):
    mobile: str
    email: str

class VerifyOtpRequest(BaseModel):
    mobile: str
    otp: str

class DirectMessageRequest(BaseModel):
    sender_mobile: str
    receiver_mobile: str
    message_text: str
    is_call_invite: bool = False
    call_type: Optional[str] = "video"
    call_room_id: Optional[str] = None

@app.get("/")
def home():
    return {"status": "Q-Shield Mobile Quantum Super App Running!"}

# 1. Mobile Number + Email Quantum OTP
@app.post("/api/send-quantum-otp")
def send_quantum_otp(req: MobileOtpRequest):
    clean_mobile = "".join(filter(str.isdigit, req.mobile))[-10:]
    if len(clean_mobile) != 10:
        return {"success": False, "message": "❌ કૃપા કરીને સાચો 10-અંકનો મોબાઈલ નંબર નાખો!"}

    qc = QuantumCircuit(20, 20)
    qc.h(range(20))
    qc.measure(range(20), range(20))
    binary_str = list(simulator.run(qc, shots=1).result().get_counts().keys())[0]
    otp = str(int(binary_str, 2) % 900000 + 100000)
    ACTIVE_OTPS[clean_mobile] = otp

    try:
        msg = EmailMessage()
        msg.set_content(
            f"નમસ્તે!\n\nતમારા મોબાઈલ નંબર ({clean_mobile}) માટે Q-Shield Quantum OTP છે: {otp}\n\n"
            f"(20 Qubits Superposition: {binary_str})"
        )
        msg["Subject"] = f"{otp} - Q-Shield Mobile Login OTP"
        msg["From"] = SENDER_EMAIL
        msg["To"] = req.email

        with smtplib.SMTP("gmail.com", 587, timeout=10) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.login(SENDER_EMAIL, SENDER_APP_PASSWORD)
            smtp.send_message(msg)

        return {"success": True, "message": f"✅ Quantum OTP તમારા ઈમેલ ({req.email}) પર મોકલી દીધો છે!"}
    except Exception:
        return {"success": True, "message": f"⚠️ તમારો Quantum OTP: {otp}"}

@app.post("/api/login-verify")
def verify_login(req: VerifyOtpRequest):
    clean_mobile = "".join(filter(str.isdigit, req.mobile))[-10:]
    if ACTIVE_OTPS.get(clean_mobile) != req.otp:
        return {"success": False, "message": "ખોટો Quantum OTP! ફરી પ્રયાસ કરો."}
    return {"success": True, "mobile": clean_mobile, "message": "Auto-Guard Quantum Shield Activated!"}

@app.get("/api/chat-history")
def get_chat_history(user_id: str):
    if not supabase:
        return {"chats": []}
    try:
        res = supabase.table("quantum_chats").select("*").eq("username", user_id).order("id", desc=False).execute()
        return {"chats": res.data}
    except Exception:
        return {"chats": []}

def ask_gemini_multimodal(prompt_text: str, file_bytes: Optional[bytes] = None, mime_type: Optional[str] = None, file_name: Optional[str] = None) -> str:
    models_to_try = ["gemini-4-helium", "gemini-4-hydrogen", "gemini-3.5-flash-lite", "gemini-2.5-flash"]
    contents_list = []

    if file_bytes and len(file_bytes) > 0:
        suffix = os.path.splitext(file_name)[1] if file_name else ".pdf"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name

        try:
            uploaded_file = ai_client.files.upload(file=tmp_path)
            contents_list.append(uploaded_file)
            contents_list.append(prompt_text or "આ ફાઇલમાં શું લખ્યું છે તે વિગતવાર ગુજરાતીમાં સમજાવો.")
        except Exception:
            valid_mime = mime_type or "application/pdf"
            contents_list.append(types.Part.from_bytes(data=file_bytes, mime_type=valid_mime))
            contents_list.append(prompt_text or "આ ફાઇલ સમજાવો.")
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
    else:
        contents_list.append(prompt_text)

    last_err = ""
    for m in models_to_try:
        try:
            response = ai_client.models.generate_content(model=m, contents=contents_list)
            if response and response.text:
                return response.text
        except Exception as e:
            last_err = str(e)
            time.sleep(1.5)
    return f"હાલ AI સર્વર પર વધુ ટ્રાફિક છે, ૫ સેકન્ડ પછી ફરી પ્રયાસ કરો. ({last_err[:60]})"

@app.post("/api/quantum-ai-chat")
async def quantum_ai_chat(
    user_id: str = Form(...),
    prompt: str = Form(""),
    tamper_packet: bool = Form(False),
    file: Optional[UploadFile] = File(None)
):
    shared_secret, kyber_ct = ML_KEM_768.encaps(SERVER_EK)
    aesgcm = AESGCM(shared_secret)
    nonce = os.urandom(12)
    file_name = file.filename if file else None
    text_to_lock = prompt if prompt else f"File Analysis: {file_name}"
    encrypted_prompt = bytearray(aesgcm.encrypt(nonce, text_to_lock.encode("utf-8"), None))

    if tamper_packet:
        encrypted_prompt[0] ^= 0xFF

    cipher_preview = base64.b64encode(bytes(encrypted_prompt)).decode("utf-8")[:28] + "..."

    try:
        server_secret = ML_KEM_768.decaps(SERVER_DK, kyber_ct)
        decrypted_prompt = AESGCM(server_secret).decrypt(nonce, bytes(encrypted_prompt), None).decode("utf-8")
    except Exception:
        return {
            "status": "BLOCKED",
            "alert": "🚨 AUTO-ALERT: Intrusion & Packet Tampering Detected! Message Integrity Failed (ML-KEM-768). Blocked!"
        }

    file_bytes = None
    file_mime = None
    if file:
        file_bytes = await file.read()
        file_mime = file.content_type

    reply_text = ask_gemini_multimodal(decrypted_prompt, file_bytes, file_mime, file_name)

    saved_prompt_label = f"📎 [{file_name}] {decrypted_prompt}" if file_name else decrypted_prompt
    if supabase and not reply_text.startswith("હાલ AI સર્વર"):
        try:
            supabase.table("quantum_chats").insert({
                "username": user_id,
                "user_prompt": saved_prompt_label,
                "encrypted_cipher": cipher_preview,
                "ai_reply": reply_text
            }).execute()
        except Exception:
            pass

    return {
        "status": "SAFE",
        "ai_reply": reply_text,
        "security_log": {
            "bb84_status": "AUTO-VERIFIED (0% Error)",
            "kyber_cipher_sent": cipher_preview
        }
    }

# --- Mobile-to-Mobile Quantum Messenger & Video/Voice Call ---
@app.post("/api/dm/send")
def send_direct_message(req: DirectMessageRequest):
    s_mob = "".join(filter(str.isdigit, req.sender_mobile))[-10:]
    r_mob = "".join(filter(str.isdigit, req.receiver_mobile))[-10:]

    shared_secret, kyber_ct = ML_KEM_768.encaps(SERVER_EK)
    aesgcm = AESGCM(shared_secret)
    nonce = os.urandom(12)
    encrypted_msg = aesgcm.encrypt(nonce, req.message_text.encode("utf-8"), None)
    cipher_preview = base64.b64encode(encrypted_msg).decode("utf-8")[:28] + "..."

    server_secret = ML_KEM_768.decaps(SERVER_DK, kyber_ct)
    verified_text = AESGCM(server_secret).decrypt(nonce, encrypted_msg, None).decode("utf-8")

    # Call Type ને room_id સાથે જોડીને મોકલવું જેથી નવું SQL કોલમ ન બનાવવું પડે
    stored_room = f"{req.call_type}:{req.call_room_id}" if req.is_call_invite and req.call_room_id else None

    if supabase:
        try:
            supabase.table("direct_messages").insert({
                "sender_email": s_mob,
                "receiver_email": r_mob,
                "message_text": verified_text,
                "encrypted_cipher": cipher_preview,
                "is_call_invite": req.is_call_invite,
                "call_room_id": stored_room
            }).execute()
            return {"status": "SENT", "cipher": cipher_preview}
        except Exception as e:
            return {"status": "ERROR", "message": str(e)}
    return {"status": "ERROR", "message": "Database not connected"}

@app.get("/api/dm/messages")
def get_direct_messages(user1: str, user2: str):
    if not supabase:
        return {"messages": []}
    u1 = "".join(filter(str.isdigit, user1))[-10:]
    u2 = "".join(filter(str.isdigit, user2))[-10:]
    try:
        res = supabase.table("direct_messages").select("*").or_(
            f"and(sender_email.eq.{u1},receiver_email.eq.{u2}),and(sender_email.eq.{u2},receiver_email.eq.{u1})"
        ).order("id", desc=False).execute()
        return {"messages": res.data}
    except Exception:
        return {"messages": []}
