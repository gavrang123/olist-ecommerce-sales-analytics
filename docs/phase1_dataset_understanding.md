# Phase 1: Dataset Understanding

> Simple English first, then a **Hinglish** line where an idea is easy to get wrong.

## 1. The business problem

Olist is a Brazilian marketplace. Small sellers list products on Olist, customers buy, and the seller ships the item. You are the analyst at an e-commerce company, and the business wants answers to questions like:

| Area | Question the business asks |
|---|---|
| Sales | How much revenue do we make? Is it growing month over month? |
| Products | Which categories and products drive revenue? Which ones barely sell? |
| Customers | Do customers come back? Who are our best and our at-risk customers? |
| Geography | Which states and cities buy the most? Where are we weak? |
| Delivery | How long does delivery take? How often are we late? How many orders fail? |

*Hinglish:* Business ko dashboard nahi chahiye, usse **decisions** chahiye. Har chart ke peeche ek question aur ek action hona chahiye.

## 2. The dataset: Brazilian E-Commerce Public Dataset by Olist

Real, anonymised commercial data from Olist, covering orders placed at multiple marketplaces in Brazil. The Kaggle page describes it as roughly 100k orders from 2016 to 2018. Company and partner names in the review text were replaced with Game of Thrones house names. **You will verify the exact row counts yourself in the profiling step. Never copy a number from a blog.**

Download: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce (free Kaggle account needed). Unzip the 9 CSV files into `data/raw/`.

### The 9 files

| # | File | Grain (one row = ...) | Key columns | What it tells you |
|---|---|---|---|---|
| 1 | `olist_orders_dataset.csv` | one **order** | `order_id`, `customer_id`, `order_status`, 5 date columns | The heart of the data. Lifecycle of every order: purchased, approved, handed to carrier, delivered, and the promised delivery date |
| 2 | `olist_order_items_dataset.csv` | one **item inside an order** | `order_id`, `order_item_id`, `product_id`, `seller_id`, `price`, `freight_value` | What was bought and for how much. An order with 3 items has 3 rows. **Revenue comes from here** |
| 3 | `olist_order_payments_dataset.csv` | one **payment** of an order | `order_id`, `payment_sequential`, `payment_type`, `payment_installments`, `payment_value` | How customers paid. One order can have several payment rows (card plus voucher) |
| 4 | `olist_order_reviews_dataset.csv` | one **review** | `review_id`, `order_id`, `review_score`, comment columns, 2 dates | Customer satisfaction (1 to 5 stars) |
| 5 | `olist_customers_dataset.csv` | one **customer_id** (see trap below) | `customer_id`, `customer_unique_id`, zip prefix, city, state | Who and where the customer is |
| 6 | `olist_products_dataset.csv` | one **product** | `product_id`, `product_category_name`, weight, dimensions, photo count | Product attributes. Category names are in Portuguese |
| 7 | `olist_sellers_dataset.csv` | one **seller** | `seller_id`, zip prefix, city, state | Who sells and where they are |
| 8 | `olist_geolocation_dataset.csv` | one **lat/lng point** (many per zip) | `geolocation_zip_code_prefix`, lat, lng, city, state | Coordinates for maps. Large and repetitive |
| 9 | `product_category_name_translation.csv` | one **category** | `product_category_name`, `product_category_name_english` | Portuguese to English category names |

### How the tables connect

```
                         customers (customer_id)
                               |
 sellers --(seller_id)-- order_items --(order_id)-- orders --(order_id)-- order_payments
                               |                        |
                       (product_id)                (order_id)
                               |                        |
                           products               order_reviews
                               |
                category translation (product_category_name)

 geolocation links to customers / sellers through the zip code prefix
```

Join keys: `orders.customer_id = customers.customer_id`, `order_items.order_id = orders.order_id`, `order_items.product_id = products.product_id`, `order_items.seller_id = sellers.seller_id`, `order_payments.order_id = orders.order_id`, `order_reviews.order_id = orders.order_id`, `products.product_category_name = translation.product_category_name`.

## 3. The traps that decide whether your analysis is right

1. **`customer_id` is not a customer.** It is generated per order. The same human who orders twice gets two different `customer_id` values but one `customer_unique_id`. Counting customers, new vs returning and RFM must use **`customer_unique_id`**. *(Hinglish: `customer_id` ko customer mat samajhna, woh order ka ID jaisa hai.)*
2. **Join fan-out.** `order_items`, `order_payments` and `order_reviews` all have multiple rows per order. If you join them directly you duplicate rows and **revenue gets inflated**. Aggregate to one row per order first, then join. This is the most common mistake in interviews and the pipeline handles it explicitly.
3. **Revenue has more than one definition.** `price` (product sales), `price + freight_value` (what the customer pays for goods plus shipping) and `payment_value` (cash recorded in payments) can differ because of vouchers and rounding. Pick one and state it. This project uses **product revenue = sum of `price`** and reports freight separately.
4. **There is no cost data.** The brief asks for "most profitable categories, where cost data supports the calculation". The dataset has no cost or margin column, so **profit cannot be calculated**. We will rank categories by revenue, order volume and average price, and we will say so explicitly. Do not invent a margin.
5. **Order status matters.** Not every order is delivered (statuses include delivered, shipped, canceled, unavailable and others). Delivery metrics use delivered orders only. Cancellation rate uses all orders. Decide in advance whether revenue includes cancelled orders (this project excludes `canceled` and `unavailable`, and documents it).
6. **Missing values are meaningful.** A missing `order_delivered_customer_date` usually means the order was never delivered, not that the data is broken. Do not blindly fill it.
7. **Geolocation is huge and repetitive.** Many rows per zip prefix, and some coordinates fall outside Brazil. Aggregate per zip prefix before using it.
8. **Zip prefixes are codes, not numbers.** Read them as text and pad to 5 digits, or leading zeros are lost.
9. **Typo in a column name:** `product_name_lenght` and `product_description_lenght` are misspelled in the source. Rename them in cleaning.

## 4. Project architecture

```
Kaggle CSVs (9 files)
      |
 Phase 2  Python cleaning  -->  data/processed/*.csv  (clean star schema)
      |                                  |
 Phase 3  EDA (pandas, seaborn)          +--> Phase 4  MySQL (25+ queries)
      |                                  +--> Phase 5  Excel (pivots, KPIs)
      |                                  +--> Phase 6  Power BI (4 pages, DAX)
      v
 Phase 7  Insights (computed from real output)  -->  Phase 8  GitHub portfolio
```

**Analytical model** produced in Phase 2 (a star schema, which Power BI and MySQL both like):

| Table | Grain | Used for |
|---|---|---|
| `fact_order_items` | 1 row per order item | Revenue, products, categories, sellers |
| `orders_clean` | 1 row per order | Orders, delivery, payments, reviews, customers |
| `dim_customers` | 1 row per `customer_id` | Customer and state/city attributes |
| `dim_products` | 1 row per product | English category and product attributes |
| `dim_sellers` | 1 row per seller | Seller location |
| `dim_geolocation` | 1 row per zip prefix | Maps |
| `dim_date` | 1 row per day | Time intelligence in Power BI and SQL |

## 5. Expected final output

Python EDA project, cleaned CSVs, a MySQL database with 25+ queries, an Excel workbook with pivots and KPIs, a 4-page Power BI dashboard, 10+ insights computed from the data, a GitHub repo, a resume description and 20 interview questions.

## 6. Your Phase 1 practical tasks

1. Download the dataset and place the 9 CSVs in `data/raw/`.
2. Run `python src/phase2_cleaning.py --profile-only`. It prints rows, columns, duplicates and null counts per table and saves them to `reports/`.
3. From that output, answer in writing: (a) rows in each table, (b) which columns have the most nulls and why, (c) rows in `orders` vs unique `customer_unique_id` in `customers`, (d) the distinct values of `order_status`, (e) the date range of `order_purchase_timestamp`.
4. Draw the table relationship diagram yourself (paper is fine) without looking at this page.
5. Write 3 business questions of your own that this data can answer, and 1 question it cannot (hint: profit).

Send me your answers and the profiling output and I will check them before we start Phase 2.
