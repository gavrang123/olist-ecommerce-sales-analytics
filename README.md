# E-Commerce Sales & Customer Analytics (Olist)

End-to-end data analytics project: **Python → MySQL → Excel → Power BI**, built on the Brazilian E-Commerce Public Dataset by Olist.

> **Status:** Phases 1 and 2 are complete. Results, screenshots and insights are added only after running the pipeline on the real dataset. Nothing in this README is invented.

## Business problem
Which products, customers and regions drive revenue, and where is delivery performance hurting the business? See [docs/phase1_dataset_understanding.md](docs/phase1_dataset_understanding.md).

## Dataset
[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce): 9 CSV files of real, anonymised orders. Not included in this repo (licence and size). Download it and unzip into `data/raw/`.

## Tools
Python (Pandas, NumPy, Matplotlib, Seaborn), SQL / MySQL, Advanced Excel, Power BI, DAX.

## Folder structure
```
data/raw/         original CSVs (not committed)
data/processed/   cleaned star-schema CSVs (generated)
docs/             phase guides
src/              Python scripts (phase2_cleaning.py ...)
notebooks/        EDA notebooks (Phase 3)
sql/              MySQL scripts (Phase 4)
excel/            workbook (Phase 5)
powerbi/          .pbix (Phase 6)
reports/          data profile, null report, cleaning log (generated)
images/           dashboard screenshots
tests/            make_mock_data.py (FAKE data, only to test the code)
```

## Setup
```bash
git clone <your-repo-url> && cd olist-analytics
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# put the 9 Olist CSVs into data/raw/
python src/phase2_cleaning.py --profile-only         # profile the raw data
python src/phase2_cleaning.py                        # clean + build star schema
```

## Roadmap
| Phase | Topic | Status |
|---|---|---|
| 1 | Dataset understanding | Done |
| 2 | Cleaning with Python | Code done, run it on the real data |
| 3 | EDA | Next |
| 4 | SQL (25+ queries) | Pending |
| 5 | Excel analysis | Pending |
| 6 | Power BI (4 pages, DAX) | Pending |
| 7 | Business insights | Pending, computed from real output |
| 8 | GitHub portfolio polish | Pending |

## Key decisions (documented, not hidden)
- Customers are counted by `customer_unique_id`, not `customer_id`.
- Revenue = sum of item `price`. Freight is reported separately. Orders with status `canceled` or `unavailable` are flagged `is_sale = False`.
- The dataset has no cost data, so **profit is not calculated**. Categories are ranked by revenue and volume.
- Payments and reviews are aggregated to one row per order before joining, to avoid inflated revenue.
- Outliers are flagged, not deleted.

## Results and insights
_To be filled from the real dataset in Phases 3 to 7._
