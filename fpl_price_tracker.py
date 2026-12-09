import argparse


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
    parser.add_argument("--init-only", action="store_true", help="Perbarui baseline state tanpa kirim notifikasi")
    args = parser.parse_args()
    main(init_only=args.init_only)
