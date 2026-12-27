"""Regenerates the fictional sample data. Seeded, so the example reports always show the same numbers."""
import csv
import datetime as dt
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent


def tr(value: float) -> str:
    return f"{value:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def write(path, header, rows, delimiter=";"):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=delimiter)
        writer.writerow(header)
        writer.writerows(rows)


def orders(rng):
    categories = {  # price, cost share, return rate, weight
        "Mont ve kaban": (2650, .62, .13, 16), "Jean": (1290, .56, .16, 24), "Sweatshirt": (890, .52, .09, 22),
        "Gömlek": (840, .55, .10, 13), "Ayakkabı": (1980, .71, .19, 14), "Aksesuar": (420, .49, .04, 11)}
    cancel = {7: .018, 8: .021, 9: .027, 10: .061, 11: .049, 12: .024}
    reasons = [("Rafta bulunamadı", 46), ("Mağazada satılmış", 24), ("Kusurlu ürün", 12), ("Beden karışıklığı", 11), ("Kargoya geç verildi", 7)]
    volume = {7: 7.2, 8: 8.4, 9: 10.4, 10: 13.6, 11: 17.8, 12: 15.2}
    rows, day, number = [], dt.date(2026, 7, 1), 100001
    while day <= dt.date(2026, 12, 27):
        weekend = 1.28 if day.weekday() >= 5 else 1
        for _ in range(max(1, round(rng.gauss(volume[day.month] * weekend, 1.9)))):
            name = rng.choices(list(categories), [c[3] for c in categories.values()])[0]
            price, cost_share, return_rate, _ = categories[name]
            amount = round(price * rng.uniform(.72, 1.32)) - .01
            state, reason, roll = "Teslim", "", rng.random()
            if roll < cancel[day.month] * (1.5 if name in ("Mont ve kaban", "Jean") else .8):
                state, reason = "İptal", rng.choices([r[0] for r in reasons], [r[1] for r in reasons])[0]
            elif roll > 1 - return_rate:
                state = "İade"
            rows.append([number, day.strftime("%d.%m.%Y"), name, state, reason, tr(amount), tr(amount * cost_share * rng.uniform(.94, 1.06)),
                         tr(amount * .195), tr(98.34 if amount > 1000 else 79)])
            number += 1
        day += dt.timedelta(days=1)
    write(HERE / "e-ticaret" / "siparisler.csv", ["siparis_no", "tarih", "kategori", "durum", "iptal_nedeni", "tutar", "maliyet", "komisyon", "kargo"], rows)


def stock():
    rows = [["Mont ve kaban", 412, 71, 1640], ["Jean", 655, 118, 720], ["Sweatshirt", 238, 104, 465], ["Gömlek", 540, 58, 460],
            ["Ayakkabı", 196, 62, 1400], ["Aksesuar", 730, 49, 205], ["Tişört", 905, 38, 310], ["Elbise", 268, 17, 690]]
    write(HERE / "e-ticaret" / "stok.csv", ["grup", "stok_adet", "satis_30_gun", "birim_maliyet"], rows)


def service(rng):
    teams = {"Billing": (6.5, .93), "Delivery": (15, .81), "Technical": (24, .74), "Account": (9, .9)}
    rows, start = [], dt.date(2026, 7, 6)
    for week in range(24):
        for team, (minutes, solved) in teams.items():
            wait = minutes * (1.5 - .028 * week if team == "Delivery" else 1) * rng.uniform(.9, 1.12)
            contacts = round(rng.uniform(170, 320) * (1.3 if team == "Delivery" else 1))
            rows.append([(start + dt.timedelta(weeks=week)).isoformat(), team, contacts, round(contacts * min(.98, solved * rng.uniform(.96, 1.04))), round(contacts * wait)])
    write(HERE / "hizmet" / "support.csv", ["week", "team", "contacts", "solved_first_time", "wait_minutes"], rows, ",")


if __name__ == "__main__":
    orders(random.Random(41))
    stock()
    service(random.Random(7))
