"""Turn an existing validated snapshot into a dated Turkish research report."""
import argparse
import json
import math
import sys
from datetime import datetime

import multi_asset as market
from agents.providers import DEFAULTS, PROVIDERS
from pipeline import BASE, COLS, ET, FEATURES, OUT, atomic, cutoff

EXCESS = "excess_ret_20_vs_spy"


def check_values(fields, expected):
    if set(fields) != set(expected) or any(
        type(v) not in (float, int) or not math.isfinite(v) for v in fields.values()
    ):
        raise ValueError("Invalid numeric fields")


def make_table(packet, now, names):
    day = cutoff(now).date().isoformat()
    if (packet.get("status") != "ok" or packet.get("schema") != market.SCHEMA
            or packet.get("scope") != "research_only" or packet.get("benchmark") != "SPY"
            or packet.get("as_of") != day or set(packet["assets"]) != set(names)):
        raise ValueError(f"Expected a complete snapshot for {day}. Run python multi_asset.py")
    metrics = {}
    for symbol, asset in packet["assets"].items():
        check_values(asset["bar"], COLS)
        check_values(asset["features"], FEATURES + [EXCESS])
        metrics[symbol] = asset["features"]

    lines = [f"İşlem günü {day} · Son 20 seans · SPY farkı yüzde puan",
             "", "| Sembol | Getiri | SPY farkı | Günlük oynaklık | Hacim / 20 günlük ort. |",
             "|---|---:|---:|---:|---:|"]
    for symbol in sorted(metrics, key=lambda s: (-metrics[s]["ret_20"], s)):
        f = metrics[symbol]
        excess = f["ret_20"] - metrics["SPY"]["ret_20"]
        if not math.isclose(excess, f[EXCESS], abs_tol=1e-10):
            raise ValueError(f"Inconsistent SPY comparison for {symbol}")
        lines.append(f"| {symbol} | {f['ret_20']:+.2%} | {excess * 100:+.2f} | "
                     f"{f['vol_20']:.2%} | {f['volume_ratio']:.2f}× |")
    return "\n".join(lines)


def observations(packet, response):
    """Use model output only to prioritize a verified observation."""
    rows = {s: a["features"] for s, a in packet["assets"].items()}
    top = max(rows, key=lambda s: rows[s]["ret_20"])
    low = min(rows, key=lambda s: rows[s]["ret_20"])
    volatile = max(rows, key=lambda s: rows[s]["vol_20"])
    quiet = sum(f["volume_ratio"] < 1 for f in rows.values())
    spy = rows["SPY"]
    facts = {
        "RETURN": (f"SPY son 20 seansta {spy['ret_20']:+.2%} getiri sağladı. "
                   f"En yüksek getiri {top} ({rows[top]['ret_20']:+.2%}), "
                   f"en düşük getiri {low} ({rows[low]['ret_20']:+.2%})."),
        "VOLATILITY": (f"En yüksek günlük oynaklık {volatile} için "
                       f"{rows[volatile]['vol_20']:.2%} olarak ölçüldü. "
                       f"SPY için bu oran {spy['vol_20']:.2%}."),
        "VOLUME": (f"Son seansta {len(rows)} sembolün {quiet} tanesinde hacim "
                   "20 günlük ortalamanın altında kaldı."),
    }
    questions = {
        "RETURN": "Getiri sıralaması son 5 seansta nasıl değişiyor?",
        "VOLATILITY": "Oynaklık sıralaması 60 seanslık dönemde nasıl değişiyor?",
        "VOLUME": "Kaç sembolde hacim üç seanstır ortalamanın altında?",
    }
    choice = response.strip().upper() if isinstance(response, str) else ""
    if choice in facts:
        note = "Konu önceliğini model seçti."
    else:
        choice = "RETURN"
        note = "Geçersiz model yanıtı atlandı. Standart sıralama kullanıldı."
    first = facts.pop(choice)
    return "\n\n".join([first, *facts.values(), questions[choice], note])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=PROVIDERS, default="ollama")
    parser.add_argument("--model")
    parser.add_argument("--dry-run", action="store_true", help="Print table without any API call")
    args = parser.parse_args()
    model = args.model or DEFAULTS[args.provider]
    packet = json.loads((OUT / market.OUTPUT).read_text(encoding="utf-8"))
    table = make_table(packet, datetime.now(ET), market.symbols(market.CONFIG))
    if args.dry_run:
        print(table)
        return
    summary = observations(packet, PROVIDERS[args.provider](model, table))
    day = packet["as_of"]
    if day != cutoff(datetime.now(ET)).date().isoformat():
        raise ValueError("Session changed. Refresh the snapshot.")
    path = BASE / "reports" / f"{day}-{args.provider}.md"
    report = (f"# QuantLab · {day}\n\n{table}\n\n## Hesaplanan bulgular\n\n"
              f"{summary.strip()}\n\n{args.provider} · {model} · Araştırma amaçlıdır.\n")
    atomic(path, report)
    print(report, path)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Research failed: {exc}", file=sys.stderr)
        sys.exit(1)
