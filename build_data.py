"""
build_data.py - Pre-process the Tableau CSV into a safe, aggregated JSON file.

IMPORTANT: This script strips ALL PII (emails, names, phones, tax IDs).
Only aggregated metrics are included in the output JSON.

Usage:
    python build_data.py path/to/csv  [output.json]
"""

import json
import sys
from pathlib import Path

import pandas as pd


def load_csv(path: str) -> pd.DataFrame:
    for enc in ("utf-16", "utf-8-sig", "latin-1"):
        try:
            df = pd.read_csv(path, sep="\t", encoding=enc)
            break
        except (UnicodeDecodeError, UnicodeError):
            continue
    else:
        raise ValueError(f"Cannot read {path}")

    df.columns = [c.strip() for c in df.columns]
    df = df[df["country"] != "Total general"].copy()

    # Dedup
    df["_has_rec"] = df["Recurrency"].notna() & (df["Recurrency"].astype(str).str.strip() != "")
    df = df.sort_values("_has_rec", ascending=False)
    df = df.drop_duplicates(subset=["store_id"], keep="first")
    df = df.drop(columns=["_has_rec"])

    # Dates
    df["created_at"] = pd.to_datetime(df["created_at_formatado"], format="%Y-%m-%d", errors="coerce")
    df["first_payment_dt"] = pd.to_datetime(df["first_payment"], dayfirst=True, errors="coerce")

    # Normalize
    for col in ["store_status", "current_segment", "grupo_plano", "affiliate"]:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().str.lower()

    df["created_month"] = df["created_at"].dt.to_period("M")
    df["has_paid"] = df["first_payment_dt"].notna()
    df["has_sold"] = (
        df["current_segment"].str.contains("seller", na=False)
        & ~df["current_segment"].str.contains("no-seller", na=False)
    )
    df["is_churned"] = df["store_status"].str.contains("churn", na=False)
    df["plan"] = df["grupo_plano"].replace({"nan": "sin plan", "": "sin plan"})
    df.loc[df["plan"].isna(), "plan"] = "sin plan"

    return df


def build_json(df: pd.DataFrame) -> dict:
    affiliates = sorted(
        [a for a in df["affiliate"].unique() if a not in ("nan", "", "total")]
    )

    result = {
        "generated_at": pd.Timestamp.now().isoformat(),
        "total_stores": len(df),
        "affiliates": affiliates,
        "global": build_affiliate_data(df),
        "by_affiliate": {},
    }

    for aff in affiliates:
        aff_df = df[df["affiliate"] == aff]
        result["by_affiliate"][aff] = build_affiliate_data(aff_df)

    return result


def build_affiliate_data(df: pd.DataFrame) -> dict:
    # Monthly summary
    monthly = (
        df.groupby("created_month", observed=True)
        .agg(
            trials=("created_at", "size"),
            new_payments=("has_paid", "sum"),
            sellers=("has_sold", "sum"),
            churned=("is_churned", "sum"),
        )
        .reset_index()
        .sort_values("created_month")
    )
    monthly["no_sellers"] = monthly["trials"] - monthly["sellers"]
    monthly["conversion_pct"] = (
        monthly["new_payments"] / monthly["trials"] * 100
    ).round(1).fillna(0)
    monthly["churn_pct"] = (
        monthly["churned"] / monthly["trials"] * 100
    ).round(1).fillna(0)
    monthly["month_label"] = monthly["created_month"].astype(str)

    # Plan distribution
    plans = df["plan"].value_counts().reset_index()
    plans.columns = ["plan", "count"]
    plan_total = plans["count"].sum()
    plans["pct"] = (plans["count"] / plan_total * 100).round(1)

    # Segment distribution
    segs = df["current_segment"].value_counts().reset_index()
    segs.columns = ["segment", "count"]
    seg_total = segs["count"].sum()
    segs["pct"] = (segs["count"] / seg_total * 100).round(1)

    # Status distribution
    statuses = df["store_status"].value_counts().reset_index()
    statuses.columns = ["status", "count"]

    # Totals
    totals = {
        "total_stores": len(df),
        "total_paid": int(df["has_paid"].sum()),
        "total_sellers": int(df["has_sold"].sum()),
        "total_churned": int(df["is_churned"].sum()),
        "total_active": int((~df["is_churned"]).sum()),
    }

    return {
        "totals": totals,
        "monthly": {
            "labels": monthly["month_label"].tolist(),
            "trials": monthly["trials"].astype(int).tolist(),
            "new_payments": monthly["new_payments"].astype(int).tolist(),
            "sellers": monthly["sellers"].astype(int).tolist(),
            "no_sellers": monthly["no_sellers"].astype(int).tolist(),
            "churned": monthly["churned"].astype(int).tolist(),
            "conversion_pct": monthly["conversion_pct"].tolist(),
            "churn_pct": monthly["churn_pct"].tolist(),
        },
        "plans": {
            "labels": plans["plan"].tolist(),
            "counts": plans["count"].tolist(),
            "pcts": plans["pct"].tolist(),
        },
        "segments": {
            "labels": segs["segment"].tolist(),
            "counts": segs["count"].tolist(),
            "pcts": segs["pct"].tolist(),
        },
        "statuses": {
            "labels": statuses["status"].tolist(),
            "counts": statuses["count"].tolist(),
        },
    }


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else str(
        Path(__file__).parent.parent / "affiliate-dashboard" / "data" / "All Data List (2).csv"
    )
    out_path = sys.argv[2] if len(sys.argv) > 2 else str(
        Path(__file__).parent / "data.json"
    )

    print(f"Reading CSV: {csv_path}")
    df = load_csv(csv_path)
    print(f"Loaded {len(df)} stores")

    data = build_json(df)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Written aggregated JSON to: {out_path}")
    print(f"Affiliates found: {data['affiliates']}")


if __name__ == "__main__":
    main()
