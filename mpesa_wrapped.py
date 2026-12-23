import argparse
import random
import re
from getpass import getpass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # save to file, no window needed

import matplotlib.pyplot as plt
import pandas as pd
import pdfplumber
from matplotlib import patches

# 1. CONFIGURATION (Update these lines)
PDF_FILE = "statement.pdf"
EXPORT_CSV = "mpesa_cleaned.csv"
OUTPUT_IMAGE = "mpesa_wrapped_card.png"
SAMPLE_IMAGE = "sample_card.png"

# Card colours
BG = "#0B1A12"
PANEL = "#12281C"
GREEN = "#39B54A"
LIGHT_GREEN = "#A8E6B0"
TEXT_WHITE = "#FFFFFF"
TEXT_MUTED = "#8AA596"

RECEIPT_PATTERN = re.compile(r"^[A-Z0-9]{10}$")
COLUMNS = ["Receipt", "Date", "Details", "Paid_In", "Withdrawn", "Entity", "Month"]


def clean_amount(val):
    """Turn '-1,250.00' into 1250.0. Direction comes from the column, not the sign."""
    if not val or str(val).strip() in ["", "-", "None"]:
        return 0.0
    cleaned = re.sub(r"[^\d.]", "", str(val))
    return float(cleaned) if cleaned else 0.0


PARTY_PATTERN = re.compile(
    r"\b(?:to|from|at)\b[\s-]*(?:Agent Till\s*)?"
    r"(?P<number>\+?\d[\d*]{3,})[\s-]*"
    r"(?P<name>.*?)"
    r"(?:\s+Acc\.\s*(?P<account>.*?))?"
    r"(?:\s+via\b.*)?$",
    re.IGNORECASE,
)


def extract_recipient(details):
    """Return 'Name|number and account'. The part after | may be empty."""
    details = " ".join(str(details).split())
    match = PARTY_PATTERN.search(details)
    if not match:
        return f"{details[:45]}|"
    name = match["name"].strip(" -") or "Unknown"
    info = match["number"]
    if match["account"]:
        info += f"  Acc: {match['account'].strip()}"
    return f"{name}|{info}"


# Order used if a page has no header row
DEFAULT_COLUMNS = {
    "receipt": 0,
    "time": 1,
    "details": 2,
    "status": 3,
    "paid_in": 4,
    "withdrawn": 5,
}
HEADER_KEYWORDS = {
    "receipt": "receipt",
    "time": "completiontime",
    "details": "details",
    "status": "status",
    "paid_in": "paidin",
    "withdrawn": "withdr",
}


def normalise(text):
    return re.sub(r"[^a-z]", "", str(text or "").lower())


def find_columns(row):
    """Return column positions if this row is the transaction header."""
    found = {}
    for i, cell in enumerate(row):
        for key, word in HEADER_KEYWORDS.items():
            if word in normalise(cell):
                found.setdefault(key, i)
    return found if len(found) == len(HEADER_KEYWORDS) else None


def find_summary(table):
    """Return (paid_in, paid_out) from the statement's summary TOTAL row."""
    header = [normalise(c) for c in table[0]]
    if "paidin" not in header or "paidout" not in header:
        return None
    paid_in, paid_out = header.index("paidin"), header.index("paidout")
    for row in table[1:]:
        if normalise(row[0]).startswith("total"):
            return clean_amount(row[paid_in]), clean_amount(row[paid_out])
    return None


def parse_mpesa_pdf(pdf_path, password):
    rows = []
    summary = None
    skipped = 0
    columns = DEFAULT_COLUMNS
    with pdfplumber.open(pdf_path, password=password) as pdf:
        total_pages = len(pdf.pages)
        print(f"Unlocked {pdf_path} ({total_pages} pages). Parsing...")

        for idx, page in enumerate(pdf.pages, start=1):
            print(f"Reading page {idx}/{total_pages}...", end="\r")
            for table in page.extract_tables():
                summary = summary or find_summary(table)
                for row in table:
                    header = find_columns(row)
                    if header:
                        columns = header
                        continue
                    if len(row) <= max(columns.values()):
                        continue

                    cell = {
                        key: " ".join(str(row[i] or "").split())
                        for key, i in columns.items()
                    }
                    if not RECEIPT_PATTERN.match(cell["receipt"]):
                        continue

                    date = pd.to_datetime(cell["time"], errors="coerce")
                    if cell["status"].lower() != "completed" or pd.isna(date):
                        skipped += 1
                        continue

                    rows.append(
                        {
                            "Receipt": cell["receipt"],
                            "Date": date,
                            "Details": cell["details"],
                            "Paid_In": clean_amount(cell["paid_in"]),
                            "Withdrawn": clean_amount(cell["withdrawn"]),
                            "Entity": extract_recipient(cell["details"]),
                            "Month": date.strftime("%Y-%m"),
                        }
                    )

    print()
    if skipped:
        print(f"Skipped {skipped} rows that were not completed or had no valid date.")
    df = pd.DataFrame(rows, columns=COLUMNS)
    check_totals(df, summary)
    return df


def check_totals(df, summary):
    if summary is None:
        print("Could not find the statement summary, so totals are unverified.")
        return
    for label, column, expected in [
        ("Paid in", "Paid_In", summary[0]),
        ("Paid out", "Withdrawn", summary[1]),
    ]:
        parsed = df[column].sum()
        if abs(parsed - expected) < 1:
            print(f"{label}: matches the statement (KES {parsed:,.2f})")
        else:
            print(
                f"WARNING {label}: read KES {parsed:,.2f}, "
                f"statement says KES {expected:,.2f}"
            )


def shorten(name, limit=30):
    return name[:limit] + ("..." if len(name) > limit else "")


def draw_stat(ax, x, y, label, value):
    ax.add_patch(patches.Rectangle((x, y), 42.5, 7.5, color=PANEL))
    ax.text(x + 2, y + 5, label, fontsize=8.5, color=TEXT_MUTED)
    ax.text(x + 2, y + 1.6, value, fontsize=13, fontweight="bold", color=TEXT_WHITE)


def draw_top_list(ax, title, table, y_top):
    ax.text(6, y_top, title, fontsize=11.5, fontweight="bold", color=GREEN)
    y_pos = y_top - 2.3
    for rank, (entity, row) in enumerate(table.iterrows(), start=1):
        name, info = entity.rsplit("|", 1)
        ax.text(
            6,
            y_pos,
            f"{rank:>2}. {shorten(name)}",
            fontsize=9.5,
            color=TEXT_WHITE,
            family="monospace",
        )
        ax.text(
            94,
            y_pos,
            f"{int(row['count'])}x  |  KES {row['sum']:,.0f}",
            fontsize=9.5,
            color=LIGHT_GREEN,
            ha="right",
            family="monospace",
        )
        ax.text(
            11,
            y_pos - 1.15,
            shorten(info, 55),
            fontsize=8,
            color=TEXT_MUTED,
            family="monospace",
        )
        y_pos -= 2.65


def generate_summary_card(stats, top_spend, top_inflow, output_path):
    plt.rcParams["text.parse_math"] = False  # names containing "$" stay as text
    fig, ax = plt.subplots(figsize=(9, 16), dpi=120)
    fig.patch.set_facecolor(BG)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    # Header
    ax.text(
        50,
        96,
        "M-PESA WRAPPED",
        fontsize=28,
        fontweight="bold",
        color=GREEN,
        ha="center",
    )
    ax.text(
        50,
        93.5,
        f"{stats['total_tx']:,} transactions",
        fontsize=12,
        color=TEXT_MUTED,
        ha="center",
    )

    # Headline numbers
    draw_stat(ax, 6, 84, "MONEY RECEIVED", f"KES {stats['total_in']:,.0f}")
    draw_stat(ax, 51.5, 84, "MONEY OUT", f"KES {stats['total_out']:,.0f}")
    draw_stat(ax, 6, 75.5, "TRANSACTION FEES", f"KES {stats['total_fees']:,.0f}")
    draw_stat(ax, 51.5, 75.5, "PEAK SPEND MONTH", stats["peak_month"])
    draw_stat(
        ax,
        6,
        67,
        "FULIZA",
        f"{stats['fuliza_count']}x  |  KES {stats['fuliza_amt']:,.0f}",
    )
    draw_stat(ax, 51.5, 67, "BIGGEST SPEND", f"KES {stats['biggest_amt']:,.0f}")
    ax.text(
        94,
        65,
        f"Biggest spend: {shorten(stats['biggest_entity'].split('|')[0])}",
        fontsize=8.5,
        color=TEXT_MUTED,
        ha="right",
    )

    draw_top_list(ax, "TOP 10 PLACES / PEOPLE YOU PAID", top_spend, 62.3)
    ax.plot([6, 94], [33.6, 33.6], color="#1F3D2C", linewidth=1)
    draw_top_list(ax, "TOP 10 SOURCES OF MONEY IN", top_inflow, 31.5)

    # Footer
    ax.text(
        50,
        1.2,
        "Generated Locally  •  100% Private",
        fontsize=8,
        color=TEXT_MUTED,
        ha="center",
    )

    plt.subplots_adjust(left=0, right=1, top=1, bottom=0)
    plt.savefig(output_path, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"Saved shareable summary card to {output_path}")


def top_ten(data, column, exclude):
    return (
        data[~data["Details"].str.contains(exclude, case=False, na=False)]
        .groupby("Entity")[column]
        .agg(["count", "sum"])
        .sort_values(by="sum", ascending=False)
        .head(10)
    )


def money_received(df):
    """Money paid in, leaving out Fuliza credit because it is borrowed."""
    is_fuliza = df["Details"].str.contains("OverDraft of Credit", case=False, na=False)
    return df.loc[~is_fuliza, "Paid_In"].sum()


def sample_transactions():
    """Invent a year of transactions for the demo card. No statement is read."""
    rng = random.Random(2026)  # fixed seed, so the card is the same every run
    rows = []

    def add(details, paid_in=0, withdrawn=0):
        month = rng.randint(1, 12)
        date = pd.Timestamp(2026, month, rng.randint(1, 28))
        rows.append(
            {
                "Receipt": "SAMPLE0000",
                "Date": date,
                "Details": details,
                "Paid_In": float(paid_in),
                "Withdrawn": float(withdrawn),
                "Entity": extract_recipient(details),
                "Month": date.strftime("%Y-%m"),
            }
        )

    senders = ["EMPLOYER", "CLIENT ONE", "CLIENT TWO", "FRIEND A", "FRIEND B"]
    senders += ["FAMILY A", "FAMILY B", "CHAMA", "ROOMMATE", "SIDE GIG"]
    for n, name in enumerate(senders, start=1):
        for _ in range(rng.randint(4, 14)):
            add(
                f"Funds received from 07******{n:03d} - SAMPLE {name}",
                paid_in=rng.randrange(500, 6000, 50),
            )

    payees = [
        "Merchant Payment to 000101 - SAMPLE SUPERMARKET",
        "Merchant Payment to 000102 - SAMPLE CAFE",
        "Merchant Payment to 000103 - SAMPLE FUEL STATION",
        "Merchant Payment to 000104 - SAMPLE PHARMACY",
        "Pay Bill to 000201 - SAMPLE POWER Acc. 0001",
        "Pay Bill to 000202 - SAMPLE WATER Acc. 0002",
        "Pay Bill to 000203 - SAMPLE INTERNET Acc. 0003",
        "Customer Transfer to 07******101 - SAMPLE LANDLORD",
        "Customer Transfer to 07******102 - SAMPLE MAMA MBOGA",
        "Customer Transfer to 07******103 - SAMPLE BODA RIDER",
    ]
    for details in payees:
        for _ in range(rng.randint(8, 24)):
            add(details, withdrawn=rng.randrange(100, 2500, 10))
            if "Transfer" in details:
                add("Customer Transfer of Funds Charge", withdrawn=rng.choice([7, 13]))

    for _ in range(9):
        amount = rng.randrange(100, 900, 10)
        add("OverDraft of Credit Party", paid_in=amount)
        add("OD Loan Repayment to 232323 - M-PESA Overdraw", withdrawn=amount)
    for _ in range(30):
        add("Airtime Purchase", withdrawn=rng.choice([20, 50, 100]))

    return pd.DataFrame(rows, columns=COLUMNS)


def generate_wrapped(df, output_image=OUTPUT_IMAGE):
    is_fee = df["Details"].str.contains("Charge", case=False, na=False)
    fees_df = df[is_fee & (df["Withdrawn"] > 0)]
    spend_df = df[~is_fee & (df["Withdrawn"] > 0)]
    inflow_df = df[df["Paid_In"] > 0]

    total_fees = fees_df["Withdrawn"].sum()

    top_spend = top_ten(spend_df, "Withdrawn", "OD Loan|OverDraft")
    top_inflow = top_ten(inflow_df, "Paid_In", "OverDraft of Credit")

    monthly_spend = df.groupby("Month")["Withdrawn"].sum()
    peak_month = str(monthly_spend.idxmax()) if not monthly_spend.empty else "N/A"
    peak_month_amt = monthly_spend.max() if not monthly_spend.empty else 0.0

    biggest_tx = (
        spend_df.loc[spend_df["Withdrawn"].idxmax()] if not spend_df.empty else None
    )
    fuliza_df = df[
        df["Details"].str.contains("OverDraft of Credit Party", case=False, na=False)
    ]

    total_in = money_received(df)
    total_out = df["Withdrawn"].sum()

    stats = {
        "total_tx": len(df),
        "total_in": total_in,
        "total_out": total_out,
        "total_fees": total_fees,
        "peak_month": peak_month,
        "biggest_amt": biggest_tx["Withdrawn"] if biggest_tx is not None else 0.0,
        "biggest_entity": biggest_tx["Entity"] if biggest_tx is not None else "N/A",
        "fuliza_count": len(fuliza_df),
        "fuliza_amt": fuliza_df["Paid_In"].sum(),
    }

    print("\n" + "=" * 52)
    print("               YOUR M-PESA WRAPPED")
    print("=" * 52)
    print(f"Total Transactions  : {len(df):,}")
    print(f"Money Received      : KES {total_in:,.2f}")
    print(f"Total Money Out     : KES {total_out:,.2f}")
    print(f"Transaction Fees    : KES {total_fees:,.2f} ({len(fees_df)} charges)")
    print(
        f"Fuliza Used         : {len(fuliza_df)} times (KES {stats['fuliza_amt']:,.2f})"
    )
    print(f"Peak Spend Month    : {peak_month} (KES {peak_month_amt:,.2f})")

    if biggest_tx is not None:
        print(
            f"Biggest Single Spend: KES {stats['biggest_amt']:,.2f} -> {stats['biggest_entity'].replace('|', '  ')}"
        )

    for title, table in [
        ("TOP 10 PLACES / PEOPLE YOU PAID", top_spend),
        ("TOP 10 SOURCES OF MONEY IN", top_inflow),
    ]:
        print(f"\n--- {title} ---")
        for rank, (entity, row) in enumerate(table.iterrows(), start=1):
            print(
                f"{rank:>2}. {entity.replace('|', '  '):<55} | {int(row['count']):>3}x | KES {row['sum']:,.2f}"
            )
    print("=" * 52 + "\n")

    generate_summary_card(stats, top_spend, top_inflow, output_image)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Summarise an M-Pesa statement.")
    parser.add_argument(
        "pdf", nargs="?", default=PDF_FILE, help=f"statement PDF (default: {PDF_FILE})"
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help=f"make {SAMPLE_IMAGE} from invented data (no statement needed)",
    )
    return parser.parse_args(argv)


def main():
    args = parse_args()
    if args.sample:
        generate_wrapped(sample_transactions(), SAMPLE_IMAGE)
        return
    if not Path(args.pdf).is_file():
        raise SystemExit(f"File not found: {args.pdf}")

    df = parse_mpesa_pdf(args.pdf, getpass("PDF password: "))
    if df.empty:
        raise SystemExit("No transactions found. The table layout may differ.")

    df.to_csv(EXPORT_CSV, index=False)
    print(f"Saved full cleaned data to {EXPORT_CSV}")
    generate_wrapped(df)


if __name__ == "__main__":
    main()
