"""Re-run only the rows of the search-once baseline that ended in search_error."""
import csv
import os
import time

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # run from the project root

from baseline_search import OUT, answer_once
from evaluate import FIELDS, auto_match

with open(OUT, encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))

for row in rows:
    if row["status"] != "search_error":
        continue
    time.sleep(10)   # pause between searches to avoid rate limiting
    answer, status = answer_once(row["question"])
    print(f"[{status}] {row['question']} -> {answer}")
    row.update(model_answer=answer, status=status,
               auto_match=auto_match(row["expected_answer"], answer),
               manual_correct="", human_score="", notes="Re-run after a search error.")

with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(rows)
