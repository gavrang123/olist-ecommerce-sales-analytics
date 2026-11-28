"""Phase 2: Data cleaning for the Olist E-Commerce Analytics project.

Reads the 9 raw Olist CSVs, profiles them, cleans them, and writes a clean
star schema to data/processed/.

Usage:
    python src/phase2_cleaning.py --profile-only          # Phase 1 task: just profile
    python src/phase2_cleaning.py                         # full cleaning
    python src/phase2_cleaning.py --raw path/ --out path/ # custom folders

Why pandas? It handles ~1M rows (geolocation) comfortably and is the standard
analyst tool for cleaning. (Hinglish: pandas = Excel jaisa, bas code se aur
bahut bade data par.)

The file uses `# %%` cell markers, so VS Code / Jupytext can open it as a notebook.
"""
import argparse
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

# %% ---------------------------------------------------------------- settings
FILES = {
    "customers": "olist_customers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "translation": "product_category_name_translation.csv",
}
# Zip prefixes are CODES, not numbers: read as text so leading zeros are not lost.
ZIP_COLS = {"customer_zip_code_prefix", "seller_zip_code_prefix", "geolocation_zip_code_prefix"}
ORDER_DATE_COLS = [
    "order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
    "order_delivered_customer_date", "order_estimated_delivery_date",
]
# Statuses that do not represent real sales. Documented decision (see Phase 1, trap 5).
NON_SALE_STATUSES = {"canceled", "unavailable"}
# Rough bounding box of Brazil, used to drop impossible coordinates.
BRAZIL_LAT, BRAZIL_LNG = (-34.0, 6.0), (-74.0, -34.0)

LOG = []  # cleaning log: every step records rows before/after


def log(step, table, before, after, note=""):
    LOG.append({"step": step, "table": table, "rows_before": before, "rows_after": after, "note": note})
    changed = f"{before:,} -> {after:,}" if before != after else f"{before:,} (unchanged)"
    print(f"  [{table}] {step}: {changed} {note}")


# %% ---------------------------------------------------------------- loading
def load_raw(raw_dir: Path) -> dict:
    """Load every raw CSV. Fails early with a clear message if one is missing."""
    missing = [f for f in FILES.values() if not (raw_dir / f).exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing in {raw_dir}: {missing}\n"
            "Download the dataset from https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce "
            "and unzip all 9 CSVs there.")
    dfs = {}
    for name, fname in FILES.items():
        header = pd.read_csv(raw_dir / fname, nrows=0).columns
        dtype = {c: "string" for c in header if c in ZIP_COLS}
        dfs[name] = pd.read_csv(raw_dir / fname, dtype=dtype)
    return dfs


# %% ---------------------------------------------------------------- profiling
def profile(dfs: dict, report_dir: Path):
    """Print and save rows / columns / duplicates / nulls for every table."""
    summary, nulls = [], []
    for name, df in dfs.items():
        summary.append({"table": name, "rows": len(df), "columns": df.shape[1],
                        "duplicate_rows": int(df.duplicated().sum()),
                        "null_cells": int(df.isna().sum().sum())})
        for col in df.columns:
            n = int(df[col].isna().sum())
            nulls.append({"table": name, "column": col, "dtype": str(df[col].dtype),
                          "nulls": n, "null_pct": round(100 * n / max(len(df), 1), 2),
                          "unique_values": int(df[col].nunique())})
    summary, nulls = pd.DataFrame(summary), pd.DataFrame(nulls)
    report_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(report_dir / "data_profile.csv", index=False)
    nulls.to_csv(report_dir / "null_report.csv", index=False)
    print("\n=== TABLE PROFILE ===")
    print(summary.to_string(index=False))
    print("\n=== COLUMNS WITH NULLS ===")
    print(nulls[nulls.nulls > 0].to_string(index=False))
    o, c = dfs["orders"], dfs["customers"]
    print("\n=== KEY FACTS TO NOTE ===")
    print("order_status values:\n", o["order_status"].value_counts(dropna=False).to_string())
    print(f"orders rows: {len(o):,} | customer_id unique: {c['customer_id'].nunique():,} | "
          f"customer_unique_id unique: {c['customer_unique_id'].nunique():,}")
    ts = pd.to_datetime(o["order_purchase_timestamp"], errors="coerce")
    print(f"purchase date range: {ts.min()} to {ts.max()}")
    print(f"\nSaved profile to {report_dir}/")


# %% ---------------------------------------------------------------- helpers
def norm_text(s: pd.Series) -> pd.Series:
    """strip, lowercase, remove accents: 'São Paulo ' -> 'sao paulo'."""
    def f(x):
        return unicodedata.normalize("NFKD", x.strip().lower()).encode("ascii", "ignore").decode()
    return s.astype("object").map(f, na_action="ignore")


def pad_zip(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().str.zfill(5)


def iqr_flag(s: pd.Series, k: float = 1.5) -> pd.Series:
    """True where a value is above Q3 + k*IQR. Outliers are FLAGGED, not deleted:
    a 6000 BRL item can be a legitimate sale. (Hinglish: outlier ko delete nahi, flag karo.)"""
    q1, q3 = s.quantile([0.25, 0.75])
    return s > q3 + k * (q3 - q1)


# %% ---------------------------------------------------------------- table cleaners
def clean_orders(df):
    n = len(df)
    df = df.drop_duplicates().drop_duplicates(subset="order_id", keep="first")
    log("drop duplicates", "orders", n, len(df))
    df = df.copy()
    for c in ORDER_DATE_COLS:
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df["order_status"] = df["order_status"].str.strip().str.lower()
    # Data-quality flags (kept, not removed)
    df["flag_delivered_no_date"] = (df.order_status == "delivered") & df.order_delivered_customer_date.isna()
    df["flag_delivery_before_purchase"] = df.order_delivered_customer_date < df.order_purchase_timestamp
    log("flags added", "orders", len(df), len(df),
        f"(delivered w/o date: {int(df.flag_delivered_no_date.sum())}, "
        f"delivery before purchase: {int(df.flag_delivery_before_purchase.sum())})")
    return df


def clean_customers(df):
    n = len(df)
    df = df.drop_duplicates(subset="customer_id").copy()
    log("drop duplicates", "customers", n, len(df))
    df["customer_zip_code_prefix"] = pad_zip(df["customer_zip_code_prefix"])
    df["customer_city"] = norm_text(df["customer_city"])
    df["customer_state"] = df["customer_state"].str.strip().str.upper()
    return df


def clean_items(df):
    n = len(df)
    df = df.drop_duplicates(subset=["order_id", "order_item_id"]).copy()
    log("drop duplicates", "order_items", n, len(df))
    df["shipping_limit_date"] = pd.to_datetime(df["shipping_limit_date"], errors="coerce")
    bad = int((df.price <= 0).sum())
    df = df[df.price > 0]
    log("remove non-positive price", "order_items", n, len(df), f"({bad} rows)")
    df = df.assign(flag_price_outlier=iqr_flag(df.price), flag_freight_outlier=iqr_flag(df.freight_value))
    return df


def clean_payments(df):
    n = len(df)
    df = df.drop_duplicates(subset=["order_id", "payment_sequential"]).copy()
    log("drop duplicates", "payments", n, len(df))
    df["payment_type"] = df["payment_type"].str.strip().str.lower()
    return df


def aggregate_payments(df) -> pd.DataFrame:
    """Payments -> ONE row per order (prevents join fan-out)."""
    main = (df.sort_values("payment_value", ascending=False)
              .drop_duplicates("order_id")[["order_id", "payment_type"]]
              .rename(columns={"payment_type": "main_payment_type"}))
    agg = df.groupby("order_id").agg(
        payment_total=("payment_value", "sum"),
        n_payment_rows=("payment_sequential", "count"),
        max_installments=("payment_installments", "max")).reset_index()
    return agg.merge(main, on="order_id", how="left")


def aggregate_reviews(df) -> pd.DataFrame:
    """Reviews -> ONE row per order. If an order has several, keep the latest answered."""
    n = len(df)
    df = df.drop_duplicates().copy()
    df["review_answer_timestamp"] = pd.to_datetime(df["review_answer_timestamp"], errors="coerce")
    df = (df.sort_values("review_answer_timestamp")
            .drop_duplicates("order_id", keep="last")[["order_id", "review_score"]])
    log("one review per order", "reviews", n, len(df))
    return df


def clean_products(df, translation):
    df = df.drop_duplicates(subset="product_id").copy()
    df = df.rename(columns={"product_name_lenght": "product_name_length",
                            "product_description_lenght": "product_description_length"})
    df["product_category_name"] = df["product_category_name"].str.strip().str.lower()
    tr = translation.drop_duplicates("product_category_name")
    df = df.merge(tr, on="product_category_name", how="left")
    no_cat = int(df.product_category_name.isna().sum())
    # Missing category -> 'unknown'. Missing English name -> fall back to the Portuguese name.
    df["product_category_name"] = df["product_category_name"].fillna("unknown")
    df["product_category_name_english"] = (df["product_category_name_english"]
                                           .fillna(df["product_category_name"]))
    log("category cleanup", "products", len(df), len(df), f"({no_cat} products had no category -> 'unknown')")
    return df  # weight/dimension NaNs are left as NaN on purpose (no honest way to impute)


def clean_sellers(df):
    df = df.drop_duplicates(subset="seller_id").copy()
    df["seller_zip_code_prefix"] = pad_zip(df["seller_zip_code_prefix"])
    df["seller_city"] = norm_text(df["seller_city"])
    df["seller_state"] = df["seller_state"].str.strip().str.upper()
    return df


def clean_geolocation(df):
    """~1M rows -> one row per zip prefix (median coordinates)."""
    n = len(df)
    df = df.copy()
    df["geolocation_zip_code_prefix"] = pad_zip(df["geolocation_zip_code_prefix"])
    inside = df.geolocation_lat.between(*BRAZIL_LAT) & df.geolocation_lng.between(*BRAZIL_LNG)
    df = df[inside]
    log("drop coords outside Brazil", "geolocation", n, len(df))
    df["geolocation_city"] = norm_text(df["geolocation_city"])
    df["geolocation_state"] = df["geolocation_state"].str.strip().str.upper()
    coords = df.groupby("geolocation_zip_code_prefix").agg(
        lat=("geolocation_lat", "median"), lng=("geolocation_lng", "median")).reset_index()
    top = (df.groupby(["geolocation_zip_code_prefix", "geolocation_city", "geolocation_state"]).size()
             .reset_index(name="n").sort_values("n", ascending=False)
             .drop_duplicates("geolocation_zip_code_prefix")
             .drop(columns="n"))
    out = coords.merge(top, on="geolocation_zip_code_prefix")
    log("aggregate per zip prefix", "geolocation", len(df), len(out))
    return out


# %% ---------------------------------------------------------------- analytical tables
def build_orders_clean(orders, customers, items, pay_agg, rev_agg):
    """ONE row per order. Delivery metrics live here."""
    item_agg = items.groupby("order_id").agg(
        n_items=("order_item_id", "count"),
        order_revenue=("price", "sum"),          # product revenue (excl. freight)
        freight_total=("freight_value", "sum")).reset_index()
    df = (orders.merge(customers[["customer_id", "customer_unique_id", "customer_city", "customer_state"]],
                       on="customer_id", how="left")
                .merge(item_agg, on="order_id", how="left")
                .merge(pay_agg, on="order_id", how="left")
                .merge(rev_agg, on="order_id", how="left"))
    d = df
    d["delivery_days"] = (d.order_delivered_customer_date - d.order_purchase_timestamp).dt.total_seconds() / 86400
    d["estimated_days"] = (d.order_estimated_delivery_date - d.order_purchase_timestamp).dt.total_seconds() / 86400
    d["delay_days"] = (d.order_delivered_customer_date - d.order_estimated_delivery_date).dt.total_seconds() / 86400
    d["approval_hours"] = (d.order_approved_at - d.order_purchase_timestamp).dt.total_seconds() / 3600
    delivered = (d.order_status == "delivered") & d.order_delivered_customer_date.notna()
    d["is_delivered"] = delivered
    # is_late is only defined for delivered orders; others stay missing (NaN) on purpose
    d["is_late"] = np.where(delivered, d.order_delivered_customer_date > d.order_estimated_delivery_date, np.nan)
    d["is_sale"] = ~d.order_status.isin(NON_SALE_STATUSES)
    d["purchase_date"] = d.order_purchase_timestamp.dt.date
    d["purchase_year"] = d.order_purchase_timestamp.dt.year
    d["purchase_month"] = d.order_purchase_timestamp.dt.to_period("M").astype(str)
    return d


def build_fact_items(items, orders_clean, products):
    """ONE row per order item. Only item-level measures: no payments (would double count)."""
    cols = ["order_id", "customer_id", "customer_unique_id", "customer_city", "customer_state",
            "order_status", "is_sale", "order_purchase_timestamp", "purchase_month"]
    f = (items.merge(orders_clean[cols], on="order_id", how="left")
              .merge(products[["product_id", "product_category_name_english"]], on="product_id", how="left"))
    f["item_total"] = f.price + f.freight_value
    return f.rename(columns={"product_category_name_english": "category"})


def build_dim_date(orders_clean):
    d = orders_clean.order_purchase_timestamp.dropna()
    days = pd.date_range(d.min().normalize(), d.max().normalize(), freq="D")
    return pd.DataFrame({"date": days, "year": days.year, "quarter": days.quarter, "month": days.month,
                         "month_name": days.month_name(), "year_month": days.to_period("M").astype(str),
                         "day_of_week": days.day_name(), "is_weekend": days.dayofweek >= 5})


# %% ---------------------------------------------------------------- quality checks
def quality_checks(items, fact, orders_clean):
    """Fail loudly if the cleaned data breaks a rule the analysis depends on."""
    checks = {
        "fact rows == cleaned item rows (no join fan-out)": len(fact) == len(items),
        "no duplicate (order_id, order_item_id) in fact":
            not fact.duplicated(["order_id", "order_item_id"]).any(),
        "orders_clean has one row per order_id": orders_clean.order_id.is_unique,
        "sum(price) in fact == sum(price) in items":
            bool(np.isclose(fact.price.sum(), items.price.sum())),
        "is_late is only set for delivered orders":
            bool(orders_clean.loc[~orders_clean.is_delivered, "is_late"].isna().all()),
        "no negative delivery_days": bool((orders_clean.delivery_days.dropna() >= 0).all()),
    }
    print("\n=== QUALITY CHECKS ===")
    for name, ok in checks.items():
        print(("  PASS  " if ok else "  FAIL  ") + name)
    failed = [n for n, ok in checks.items() if not ok]
    if failed:
        raise AssertionError(f"Quality checks failed: {failed}")


# %% ---------------------------------------------------------------- main
def main(raw_dir: Path, out_dir: Path, report_dir: Path, profile_only: bool):
    print(f"Loading raw data from {raw_dir} ...")
    dfs = load_raw(raw_dir)
    profile(dfs, report_dir)
    if profile_only:
        return

    print("\n=== CLEANING ===")
    orders = clean_orders(dfs["orders"])
    customers = clean_customers(dfs["customers"])
    items = clean_items(dfs["order_items"])
    payments = clean_payments(dfs["payments"])
    pay_agg = aggregate_payments(payments)
    rev_agg = aggregate_reviews(dfs["reviews"])
    products = clean_products(dfs["products"], dfs["translation"])
    sellers = clean_sellers(dfs["sellers"])
    geo = clean_geolocation(dfs["geolocation"])

    print("\n=== BUILDING ANALYTICAL TABLES ===")
    orders_clean = build_orders_clean(orders, customers, items, pay_agg, rev_agg)
    fact = build_fact_items(items, orders_clean, products)
    dim_date = build_dim_date(orders_clean)
    quality_checks(items, fact, orders_clean)

    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "fact_order_items": fact, "orders_clean": orders_clean, "dim_customers": customers,
        "dim_products": products, "dim_sellers": sellers, "dim_geolocation": geo, "dim_date": dim_date,
    }
    for name, df in outputs.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)
        print(f"  saved {name}.csv  ({len(df):,} rows, {df.shape[1]} cols)")
    pd.DataFrame(LOG).to_csv(report_dir / "cleaning_log.csv", index=False)
    print(f"\nDone. Cleaning log: {report_dir / 'cleaning_log.csv'}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=Path, default=root / "data" / "raw")
    ap.add_argument("--out", type=Path, default=root / "data" / "processed")
    ap.add_argument("--reports", type=Path, default=root / "reports")
    ap.add_argument("--profile-only", action="store_true", help="only profile the raw data (Phase 1)")
    a = ap.parse_args()
    main(a.raw, a.out, a.reports, a.profile_only)
