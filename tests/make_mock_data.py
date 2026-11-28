"""TEST-ONLY mock data with the same 9 tables/columns as the Olist dataset.

!! This is FAKE data used only to check that src/phase2_cleaning.py runs and
!! its quality checks work. NEVER use it for analysis, insights or screenshots.

Usage: python tests/make_mock_data.py <output_folder>
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(0)
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
fmt = "%Y-%m-%d %H:%M:%S"

# --- products (some with missing category, one category missing a translation)
cats = ["beleza_saude", "cama_mesa_banho", "informatica_acessorios", "esporte_lazer", "pc_gamer"]
products = pd.DataFrame({
    "product_id": [f"p{i}" for i in range(60)],
    "product_category_name": rng.choice(cats + [None], 60),
    "product_name_lenght": rng.integers(20, 60, 60),
    "product_description_lenght": rng.integers(100, 900, 60),
    "product_photos_qty": rng.integers(1, 6, 60),
    "product_weight_g": rng.integers(100, 5000, 60),
    "product_length_cm": rng.integers(10, 50, 60), "product_height_cm": rng.integers(5, 40, 60),
    "product_width_cm": rng.integers(10, 40, 60)})
products.loc[3, "product_weight_g"] = np.nan
translation = pd.DataFrame({"product_category_name": cats[:4],
                            "product_category_name_english": ["health_beauty", "bed_bath_table",
                                                              "computers_accessories", "sports_leisure"]})

# --- sellers & geolocation
states = ["SP", "RJ", "MG", "BA"]
cities = ["são paulo", "Rio de Janeiro ", "belo horizonte", "SALVADOR"]
zips = [1037, 20040, 30140, 40020]  # stored WITHOUT leading zero, like the real files
sellers = pd.DataFrame({"seller_id": [f"s{i}" for i in range(12)],
                        "seller_zip_code_prefix": rng.choice(zips, 12),
                        "seller_city": rng.choice(cities, 12), "seller_state": rng.choice(states, 12)})
geo = pd.DataFrame({"geolocation_zip_code_prefix": np.repeat(zips, 25),
                    "geolocation_lat": -23 + rng.normal(0, .05, 100),
                    "geolocation_lng": -46 + rng.normal(0, .05, 100),
                    "geolocation_city": np.repeat(cities, 25), "geolocation_state": np.repeat(states, 25)})
geo.loc[0, ["geolocation_lat", "geolocation_lng"]] = [40.0, 10.0]  # impossible coordinate

# --- customers & orders (some people order twice -> same unique id, different customer_id)
n_orders = 300
unique_ids = [f"u{i}" for i in range(220)]
customers = pd.DataFrame({
    "customer_id": [f"c{i}" for i in range(n_orders)],
    "customer_unique_id": rng.choice(unique_ids, n_orders),
    "customer_zip_code_prefix": rng.choice(zips, n_orders),
    "customer_city": rng.choice(cities, n_orders), "customer_state": rng.choice(states, n_orders)})
purchase = pd.Timestamp("2017-01-01") + pd.to_timedelta(rng.integers(0, 600, n_orders), "D") \
    + pd.to_timedelta(rng.integers(0, 86400, n_orders), "s")
status = rng.choice(["delivered", "shipped", "canceled", "unavailable", "processing"], n_orders,
                    p=[.86, .05, .05, .02, .02])
approved = purchase + pd.to_timedelta(rng.integers(1, 48, n_orders), "h")
carrier = approved + pd.to_timedelta(rng.integers(1, 5, n_orders), "D")
delivered = carrier + pd.to_timedelta(rng.integers(2, 25, n_orders), "D")
estimated = purchase + pd.to_timedelta(rng.integers(10, 30, n_orders), "D")
orders = pd.DataFrame({"order_id": [f"o{i}" for i in range(n_orders)],
                       "customer_id": customers.customer_id, "order_status": status,
                       "order_purchase_timestamp": purchase, "order_approved_at": approved,
                       "order_delivered_carrier_date": carrier, "order_delivered_customer_date": delivered,
                       "order_estimated_delivery_date": estimated})
not_delivered = orders.order_status != "delivered"
orders.loc[not_delivered, ["order_delivered_customer_date", "order_delivered_carrier_date"]] = pd.NaT
for c in orders.columns[3:]:
    orders[c] = pd.to_datetime(orders[c]).dt.strftime(fmt)
orders = pd.concat([orders, orders.iloc[:2]])  # 2 exact duplicate rows

# --- items (1-3 per order), payments (1-2), reviews (with duplicate review_id/order)
rows = []
for oid in orders.order_id.unique():
    for k in range(1, rng.integers(1, 4) + 1):
        rows.append((oid, k, rng.choice(products.product_id), rng.choice(sellers.seller_id),
                     "2017-06-01 10:00:00", round(float(rng.lognormal(4.2, .8)), 2),
                     round(float(rng.uniform(5, 40)), 2)))
items = pd.DataFrame(rows, columns=["order_id", "order_item_id", "product_id", "seller_id",
                                    "shipping_limit_date", "price", "freight_value"])
items.loc[0, "price"] = 6000.0  # legitimate outlier -> should be flagged, not deleted
items = pd.concat([items, items.iloc[:3]])  # duplicates

pay = []
for oid in orders.order_id.unique():
    tot = items[items.order_id == oid][["price", "freight_value"]].drop_duplicates().sum().sum()
    pay.append((oid, 1, rng.choice(["credit_card", "boleto", "voucher"]), int(rng.integers(1, 6)), round(float(tot), 2)))
payments = pd.DataFrame(pay, columns=["order_id", "payment_sequential", "payment_type",
                                      "payment_installments", "payment_value"])

rev = pd.DataFrame({"review_id": [f"r{i}" for i in range(n_orders)], "order_id": orders.order_id.unique(),
                    "review_score": rng.integers(1, 6, n_orders), "review_comment_title": None,
                    "review_comment_message": None, "review_creation_date": "2017-08-01 00:00:00",
                    "review_answer_timestamp": "2017-08-02 09:00:00"})
rev = pd.concat([rev, rev.iloc[:5].assign(review_score=1, review_answer_timestamp="2017-09-01 09:00:00")])

for name, df in {
    "olist_customers_dataset": customers, "olist_geolocation_dataset": geo,
    "olist_order_items_dataset": items, "olist_order_payments_dataset": payments,
    "olist_order_reviews_dataset": rev, "olist_orders_dataset": orders,
    "olist_products_dataset": products, "olist_sellers_dataset": sellers,
    "product_category_name_translation": translation}.items():
    df.to_csv(out / f"{name}.csv", index=False)
print(f"Mock data written to {out}")
