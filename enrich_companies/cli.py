"""CLI for enrich-companies: enrich a CSV with financial data from 250M+ records."""

import argparse
import csv
import sys
import urllib.request
import urllib.parse
import json


API_BASE = "https://score.get-scala.com/api"
USER_AGENT = "enrich-companies-python/0.1.0"

ENRICHMENT_FIELDS = [
    "score_id", "revenue", "employees", "health_score",
    "nace_code", "nace_description", "legal_form", "status",
    "city", "postal_code", "country", "vat_number",
    "founded", "website", "phone", "email",
]


def search_company(name, country=None):
    params = {"q": name, "limit": "1", "format": "json"}
    if country:
        params["country"] = country
    url = f"{API_BASE}/search?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
            results = data.get("results", data.get("companies", data.get("data", [])))
            if results:
                return results[0]
    except Exception:
        pass
    return None


def enrich_row(row, name_col, country_col=None):
    name = row.get(name_col, "").strip()
    if not name:
        return {f: "" for f in ENRICHMENT_FIELDS}

    country = None
    if country_col and row.get(country_col):
        country = row[country_col].strip()

    match = search_company(name, country)
    if not match:
        return {f: "" for f in ENRICHMENT_FIELDS}

    enriched = {}
    for f in ENRICHMENT_FIELDS:
        val = match.get(f, match.get(f.replace("_", ""), ""))
        enriched[f] = str(val) if val is not None else ""
    enriched["score_id"] = match.get("id", "")
    enriched["health_score"] = match.get("health_score", match.get("score", ""))
    enriched["revenue"] = match.get("revenue", match.get("estimated_revenue", ""))
    enriched["employees"] = match.get("employees", match.get("employee_count", ""))
    enriched["founded"] = match.get("founded", match.get("incorporation_date", ""))
    return enriched


def detect_columns(headers):
    name_col = None
    country_col = None
    name_candidates = ["company_name", "company", "name", "business_name", "organisation", "organization", "firma", "societe", "empresa", "azienda"]
    country_candidates = ["country", "country_code", "cc", "land", "pays", "pais", "paese"]

    lower_headers = {h.lower().strip(): h for h in headers}
    for c in name_candidates:
        if c in lower_headers:
            name_col = lower_headers[c]
            break
    for c in country_candidates:
        if c in lower_headers:
            country_col = lower_headers[c]
            break

    if not name_col:
        name_col = headers[0]

    return name_col, country_col


def main():
    parser = argparse.ArgumentParser(
        prog="enrich-companies",
        description="Enrich a CSV of companies with revenue, employees, credit score, and financial data from 250M+ business records.",
        epilog="Free tier: 50 lookups/month. No signup needed. https://github.com/Alessandro114/enrich-companies",
    )
    parser.add_argument("input", help="Input CSV file path")
    parser.add_argument("-o", "--output", help="Output CSV file path (default: stdout)")
    parser.add_argument("--name-col", help="Column name containing company names")
    parser.add_argument("--country-col", help="Column name containing country codes")
    parser.add_argument("--delimiter", default=",", help="CSV delimiter (default: comma)")

    args = parser.parse_args()

    try:
        with open(args.input, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f, delimiter=args.delimiter)
            headers = reader.fieldnames or []

            if not headers:
                print("Error: CSV file has no headers", file=sys.stderr)
                sys.exit(1)

            name_col = args.name_col or detect_columns(headers)[0]
            country_col = args.country_col or detect_columns(headers)[1]

            if name_col not in headers:
                print(f"Error: column '{name_col}' not found. Available: {headers}", file=sys.stderr)
                sys.exit(1)

            out_headers = headers + [f for f in ENRICHMENT_FIELDS if f not in headers]

            out_file = open(args.output, "w", newline="", encoding="utf-8") if args.output else sys.stdout
            writer = csv.DictWriter(out_file, fieldnames=out_headers)
            writer.writeheader()

            total = 0
            enriched_count = 0
            rows = list(reader)
            total = len(rows)

            print(f"\n  Enriching {total} companies from {args.input}...\n", file=sys.stderr)

            for i, row in enumerate(rows, 1):
                company_name = row.get(name_col, "").strip()
                enrichment = enrich_row(row, name_col, country_col)
                merged = {**row, **enrichment}
                writer.writerow(merged)

                if enrichment.get("score_id"):
                    enriched_count += 1
                    rev = enrichment.get("revenue", "")
                    emp = enrichment.get("employees", "")
                    score = enrichment.get("health_score", "")
                    print(f"  [{i}/{total}] {company_name} — Revenue: {rev} | Employees: {emp} | Score: {score}", file=sys.stderr)
                else:
                    print(f"  [{i}/{total}] {company_name} — no match", file=sys.stderr)

            print(f"\n  Done! {enriched_count}/{total} companies enriched", file=sys.stderr)
            if args.output:
                print(f"  Output: {args.output}", file=sys.stderr)
                out_file.close()

    except FileNotFoundError:
        print(f"Error: file '{args.input}' not found", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n  Interrupted.", file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    main()
