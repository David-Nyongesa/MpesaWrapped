# M-Pesa Wrapped

A Python script that turns a password-protected M-Pesa PDF statement into a year-in-review summary: a terminal report, a CSV of your transactions and a shareable-style image card.

Everything runs on your own computer. The script does not send your data anywhere.

![Sample summary card built from invented data](sample_card.png)

*Sample card made from invented data.*

## Features

- Money received and money out
- Transaction fees and Fuliza usage
- Peak spending month and biggest single spend
- Top 10 people and places you paid, ranked by amount
- Top 10 sources of money in, ranked by amount
- Phone, till and paybill numbers, plus account numbers, as they appear in the statement

## Requirements

- Python 3 (tested on 3.13)
- An M-Pesa statement in PDF format and its password

## Installation

```bash
git clone https://github.com/David-Nyongesa/MpesaWrapped.git
cd MpesaWrapped
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1`.

## Usage

Run the script with the path to your statement:

```bash
python mpesa_wrapped.py path/to/statement.pdf
```

Without a path, it looks for `statement.pdf` in the current folder. Enter the PDF password when prompted. It is not shown as you type and is not saved.

### Sample card

```bash
python mpesa_wrapped.py --sample
```

This creates `sample_card.png` from invented transactions. No statement or password is needed.

## Tests

```bash
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
pytest
```

## Output

| Output | Description |
| --- | --- |
| Terminal report | Summary figures and both top 10 lists |
| `mpesa_cleaned.csv` | Completed transactions read from the statement |
| `mpesa_wrapped_card.png` | Summary card image |

## Privacy

The statement, CSV and card contain personal financial details, including other people's names and numbers. Do not commit or share them. Keep these entries in `.gitignore`:

```gitignore
*.pdf
*.csv
*.png
!sample_card.png
```

## Accuracy

- Columns are located by their header names.
- Parsed totals are compared with the statement's summary, and a warning is shown if they differ.
- "Money received" excludes Fuliza overdraft credit, which is reported separately.

## Limitations

- A statement layout that differs significantly may not be read.
- Masked phone numbers stay masked.
- "Money out" includes fees and Fuliza repayments.

## License

Released under the [MIT License](LICENSE).

This is an independent project and is not affiliated with or endorsed by Safaricom.
