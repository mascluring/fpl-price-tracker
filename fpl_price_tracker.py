import json
import os
import smtplib
from datetime import datetime, timezone, timedelta
from email.mime.text import MIMEText
import requests

FPL_API_URL = "https://fantasy.premierleague.com/api/bootstrap-static/"
STATE_FILE = "prices_state.json"

def get_fpl_data():
    resp = requests.get(FPL_API_URL, timeout=20)
    resp.raise_for_status()
    return resp.json()

def load_previous_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_current_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)

def send_email(subject, body):
    sender = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASS")
    recipient = os.environ.get("EMAIL_TO")

    if not all([sender, password, recipient]):
        print("Konfigurasi email belum lengkap, melewati pengiriman email.")
        return

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(sender, password)
        server.sendmail(sender, [recipient], msg.as_string())
    print("Email berhasil dikirim.")

def send_whatsapp_fonnte(message):
    token = os.environ.get("FONNTE_TOKEN")
    target = os.environ.get("WA_TARGET") # Format: 62812xxxx

    if not all([token, target]):
        print("Konfigurasi Fonnte belum lengkap, melewati pengiriman WhatsApp.")
        return

    resp = requests.post(
        "https://api.fonnte.com/send",
        headers={"Authorization": token},
        data={"target": target, "message": message},
        timeout=15,
    )
    print("Status WhatsApp:", resp.status_code, resp.text)

def main():
    data = get_fpl_data()
    teams = {t["id"]: t["short_name"] for t in data["teams"]}
    prev_state = load_previous_state()
    curr_state = {}

    risers = []
    fallers = []

    for p in data["elements"]:
        pid = str(p["id"])
        now_cost = p["now_cost"]  # dalam satuan 0.1m (misal 68 = £6.8m)
        curr_state[pid] = now_cost

        if pid in prev_state:
            old_cost = prev_state[pid]
            if now_cost > old_cost:
                risers.append(f"• {p['web_name']} ({teams[p['team']]}) — £{now_cost/10:.1f}m")
            elif now_cost < old_cost:
                fallers.append(f"• {p['web_name']} ({teams[p['team']]}) — £{now_cost/10:.1f}m")

    save_current_state(curr_state)

    if not prev_state:
        print("Inisialisasi awal selesai. Data harga disimpan.")
        return

    if not risers and not fallers:
        print("Tidak ada perubahan harga hari ini.")
        return

    wib = timezone(timedelta(hours=7))
    today_str = datetime.now(wib).strftime("%d %b %Y")

    lines = [f"*Rekap Perubahan Harga FPL — {today_str}*\n"]
    lines.append("*Naik Harga (+£0.1m):*")
    lines.extend(risers if risers else ["• Tidak ada"])
    lines.append("\n*Turun Harga (-£0.1m):*")
    lines.extend(fallers if fallers else ["• Tidak ada"])

    report = "\n".join(lines)
    print(report)

    send_email(f"Rekap Perubahan Harga FPL ({today_str})", report)
    send_whatsapp_fonnte(report)

if __name__ == "__main__":
    main()
