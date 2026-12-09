import argparse
import json
import os
import smtplib
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
import requests

FPL_API_URL = "https://fantasy.premierleague.com/api/bootstrap-static/"
STATE_FILE = "prices_state.json"

POSITION_MAP = {
    1: "GKP",
    2: "DEF",
    3: "MID",
    4: "FWD",
}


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

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
            server.login(sender, password)
            server.sendmail(sender, [recipient], msg.as_string())
        print("Email berhasil dikirim.")
    except Exception as exc:
        print(f"Gagal mengirim email: {exc}")


def send_whatsapp_fonnte(message):
    token = os.environ.get("FONNTE_TOKEN")
    target = os.environ.get("WA_TARGET")

    if not all([token, target]):
        print("Konfigurasi Fonnte belum lengkap, melewati pengiriman WhatsApp.")
        return

    try:
        resp = requests.post(
            "https://api.fonnte.com/send",
            headers={"Authorization": token},
            data={"target": target, "message": message},
            timeout=15,
        )
        print("Status WhatsApp:", resp.status_code, resp.text)
    except Exception as exc:
        print(f"Gagal mengirim WhatsApp: {exc}")


def format_diff(diff_tenths):
    sign = "+" if diff_tenths > 0 else "-"
    return f"{sign}£{abs(diff_tenths)/10:.1f}m"


def format_player_line(player, team_short, now_cost):
    pos = POSITION_MAP.get(player.get("element_type"), "UNK")
    ownership = player.get("selected_by_percent", "0.0")
    return (
        f"- {player['web_name']} ({team_short}, {pos}) — "
        f"£{now_cost/10:.1f}m | TSB: {ownership}%"
    )


def build_section(base_title, entries, default_diff):
    if not entries:
        return [f"*{base_title} ({default_diff}):*", "- Tidak ada"]

    diffs = sorted({diff for diff, _ in entries})
    diff_label = ", ".join(format_diff(d) for d in diffs)
    lines = [f"*{base_title} ({diff_label}):*"]
    lines.extend(line for _, line in entries)
    return lines


def main(init_only=False):
    data = get_fpl_data()
    teams = {t["id"]: t["short_name"] for t in data["teams"]}
    prev_state = load_previous_state()
    curr_state = {}

    risers = []
    fallers = []

    for p in data["elements"]:
        pid = str(p["id"])
        now_cost = p["now_cost"]
        curr_state[pid] = now_cost

        if pid in prev_state and not init_only:
            old_cost = prev_state[pid]
            diff = now_cost - old_cost
            team_short = teams.get(p["team"], "UNK")

            if diff > 0:
                risers.append((diff, format_player_line(p, team_short, now_cost)))
            elif diff < 0:
                fallers.append((diff, format_player_line(p, team_short, now_cost)))

    save_current_state(curr_state)

    if init_only:
        print("Baseline prices_state.json berhasil disinkronkan ke data terbaru (tanpa kirim notifikasi).")
        return

    if not prev_state:
        print("Inisialisasi awal selesai. Data harga disimpan.")
        return

    if not risers and not fallers:
        print("Tidak ada perubahan harga hari ini.")
        return

    wib = timezone(timedelta(hours=7))
    today_str = datetime.now(wib).strftime("%d %b %Y")

    lines = [f"*Rekap Perubahan Harga FPL — {today_str}*\n"]
    lines.extend(build_section("Naik Harga", risers, "+£0.1m"))
    lines.append("")
    lines.extend(build_section("Turun Harga", fallers, "-£0.1m"))

    report = "\n".join(lines)
    print(report)

    send_email(f"Rekap Perubahan Harga FPL ({today_str})", report)
    send_whatsapp_fonnte(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--init-only",
        action="store_true",
        help="Sinkronkan baseline prices_state.json tanpa mengirim notifikasi",
    )
    args = parser.parse_args()
    main(init_only=args.init_only)
