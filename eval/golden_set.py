"""Golden evaluation questions for the bundled Chinook SQLite database.

Splits:
- ``dev``: may be inspected while iterating on the prompt.
- ``holdout``: must not be used to tune prompts or examples; report it separately.

``order_matters`` marks questions that ask for an order ("alphabetically",
"highest first", "in calendar order"); only those are scored on row order.
``alternative_gold_sql`` lists equally valid readings of a question.

Gold SQL is SQLite dialect. ``tests/test_golden_set.py`` checks every gold
query runs on data/chinook.db and returns rows, so empty-equals-empty passes
cannot inflate scores.
"""

GOLDEN_SET_VERSION = "chinook-golden-v3"
GOLD_DIALECT = "sqlite"


def gold_sql_for(item: dict, dialect: str) -> str:
    """Gold SQL in the target dialect (transpiled with SQLGlot when not SQLite)."""
    if not item["gold_sql"] or dialect == GOLD_DIALECT:
        return item["gold_sql"]
    import sqlglot

    return sqlglot.transpile(item["gold_sql"], read=GOLD_DIALECT, write=dialect)[0]


def alternatives_for(item: dict, dialect: str) -> list[str]:
    """Alternative gold SQL in the target dialect."""
    sqls = item.get("alternative_gold_sql", [])
    if dialect == GOLD_DIALECT:
        return list(sqls)
    import sqlglot

    return [sqlglot.transpile(sql, read=GOLD_DIALECT, write=dialect)[0] for sql in sqls]

GOLDEN_SET = [
    {
        "id": "gs_001",
        "question": "List the titles of all albums in the database.",
        "gold_sql": "SELECT title FROM album ORDER BY title",
        "category": "simple_lookup",
        "split": "dev",
    },
    {
        "id": "gs_002",
        "question": "Show the names of all artists sorted alphabetically.",
        "gold_sql": "SELECT name FROM artist ORDER BY name",
        "category": "simple_lookup",
        "split": "dev",
    },
    {
        "id": "gs_003",
        "question": "Find the track names for track_id 10.",
        "gold_sql": "SELECT name FROM track WHERE track_id = 10",
        "category": "simple_lookup",
        "split": "dev",
    },
    {
        "id": "gs_004",
        "question": "Which customers live in Canada?",
        "gold_sql": "SELECT first_name, last_name FROM customer WHERE country = 'Canada' ORDER BY last_name, first_name",
        "category": "simple_lookup",
        "split": "dev",
    },
    {
        "id": "gs_005",
        "question": "What are the invoice IDs for invoices over 10 dollars?",
        "gold_sql": "SELECT invoice_id FROM invoice WHERE total > 10 ORDER BY invoice_id",
        "category": "simple_lookup",
        "split": "dev",
    },
    {
        "id": "gs_006",
        "question": "Show the album titles that begin with 'A'.",
        "gold_sql": "SELECT title FROM album WHERE title LIKE 'A%' ORDER BY title",
        "category": "simple_lookup",
        "split": "dev",
    },
    {
        "id": "gs_007",
        "question": "How many tracks are there in the database?",
        "gold_sql": "SELECT COUNT(*) AS track_count FROM track",
        "category": "aggregation",
        "split": "dev",
    },
    {
        "id": "gs_008",
        "question": "What is the total revenue from all invoices?",
        "gold_sql": "SELECT SUM(total) AS total_revenue FROM invoice",
        "category": "aggregation",
        "split": "dev",
    },
    {
        "id": "gs_009",
        "question": "What is the average invoice total?",
        "gold_sql": "SELECT AVG(total) AS avg_invoice_total FROM invoice",
        "category": "aggregation",
        "split": "dev",
    },
    {
        "id": "gs_010",
        "question": "How many albums does each artist have?",
        "gold_sql": "SELECT a.artist_id, a.name, COUNT(al.album_id) AS album_count FROM artist a LEFT JOIN album al ON al.artist_id = a.artist_id GROUP BY a.artist_id, a.name ORDER BY a.name",
        "category": "aggregation",
        "split": "dev",
    },
    {
        "id": "gs_011",
        "question": "How many tracks are in each album?",
        "gold_sql": "SELECT al.album_id, al.title, COUNT(t.track_id) AS track_count FROM album al LEFT JOIN track t ON t.album_id = al.album_id GROUP BY al.album_id, al.title ORDER BY al.title",
        "category": "aggregation",
        "split": "dev",
    },
    {
        "id": "gs_012",
        "question": "What is the total revenue per customer?",
        "gold_sql": "SELECT c.customer_id, c.first_name, c.last_name, SUM(i.total) AS total_spend FROM customer c LEFT JOIN invoice i ON i.customer_id = c.customer_id GROUP BY c.customer_id, c.first_name, c.last_name ORDER BY total_spend DESC, c.last_name",
        "category": "aggregation",
        "split": "dev",
    },
    {
        "id": "gs_013",
        "question": "Show the artist name and album title for each album.",
        "gold_sql": "SELECT ar.name AS artist_name, al.title AS album_title FROM album al JOIN artist ar ON ar.artist_id = al.artist_id ORDER BY ar.name, al.title",
        "category": "join",
        "split": "dev",
    },
    {
        "id": "gs_014",
        "question": "List invoice IDs with the customer full name for each invoice.",
        "gold_sql": "SELECT i.invoice_id, c.first_name, c.last_name FROM invoice i JOIN customer c ON c.customer_id = i.customer_id ORDER BY i.invoice_id",
        "category": "join",
        "split": "dev",
    },
    {
        "id": "gs_015",
        "question": "Show the track names and their album titles.",
        "gold_sql": "SELECT t.name AS track_name, al.title AS album_title FROM track t JOIN album al ON al.album_id = t.album_id ORDER BY al.title, t.name",
        "category": "join",
        "split": "dev",
    },
    {
        "id": "gs_016",
        "question": "List invoices with their line items and quantities.",
        "gold_sql": "SELECT i.invoice_id, il.invoice_line_id, il.quantity, t.name AS track_name FROM invoice i JOIN invoice_line il ON il.invoice_id = i.invoice_id JOIN track t ON t.track_id = il.track_id ORDER BY i.invoice_id, il.invoice_line_id",
        "category": "join",
        "split": "dev",
    },
    {
        "id": "gs_017",
        "question": "List the track names for invoice lines with a unit price above 1 dollar.",
        "gold_sql": "SELECT il.invoice_id, t.name AS track_name, il.unit_price FROM invoice_line il JOIN track t ON t.track_id = il.track_id WHERE il.unit_price > 1 ORDER BY il.invoice_id, t.name",
        "category": "join",
        "split": "dev",
    },
    {
        "id": "gs_018",
        "question": "Show each invoice with the customer name and total amount.",
        "gold_sql": "SELECT i.invoice_id, c.first_name, c.last_name, i.total FROM invoice i JOIN customer c ON c.customer_id = i.customer_id ORDER BY i.invoice_id",
        "category": "join",
        "split": "dev",
    },
    {
        "id": "gs_019",
        "question": "Which customers spent more than the average invoice total?",
        "gold_sql": "SELECT c.customer_id, c.first_name, c.last_name, SUM(i.total) AS total_spend FROM customer c JOIN invoice i ON i.customer_id = c.customer_id GROUP BY c.customer_id, c.first_name, c.last_name HAVING SUM(i.total) > (SELECT AVG(total) FROM invoice) ORDER BY total_spend DESC",
        "category": "nested",
        "split": "dev",
    },
    {
        "id": "gs_020",
        "question": "Which albums have more tracks than the average number of tracks per album?",
        "gold_sql": "SELECT al.album_id, al.title FROM album al JOIN (SELECT album_id, COUNT(*) AS track_count FROM track GROUP BY album_id) t ON t.album_id = al.album_id WHERE t.track_count > (SELECT AVG(track_count) FROM (SELECT album_id, COUNT(*) AS track_count FROM track GROUP BY album_id) sub) ORDER BY al.title",
        "category": "nested",
        "split": "dev",
    },
    {
        "id": "gs_021",
        "question": "Show the top selling tracks.",
        "gold_sql": "",
        "category": "ambiguous",
        "split": "dev",
    },
    {
        "id": "gs_022",
        "question": "Which customers are the most valuable?",
        "gold_sql": "",
        "category": "ambiguous",
        "split": "dev",
    },
    # ---- dev additions -------------------------------------------------
    {"id": "gs_023", "split": "dev", "category": "filter",
     "question": "List tracks longer than 10 minutes, longest first.",
     "gold_sql": "SELECT name, milliseconds FROM track WHERE milliseconds > 600000 ORDER BY milliseconds DESC, name"},
    {"id": "gs_024", "split": "dev", "category": "aggregation",
     "question": "How many customers are there in each country? Show the most common countries first.",
     "gold_sql": "SELECT country, COUNT(*) AS customer_count FROM customer GROUP BY country ORDER BY customer_count DESC, country"},
    {"id": "gs_025", "split": "dev", "category": "date",
     "question": "What was the total invoice revenue in 2023?",
     "gold_sql": "SELECT SUM(total) AS revenue FROM invoice WHERE strftime('%Y', invoice_date) = '2023'"},
    {"id": "gs_026", "split": "dev", "category": "ranking",
     "question": "Which 5 genres have the most tracks?",
     "gold_sql": "SELECT g.name, COUNT(*) AS track_count FROM track t JOIN genre g ON g.genre_id = t.genre_id GROUP BY g.genre_id, g.name ORDER BY track_count DESC LIMIT 5"},
    {"id": "gs_027", "split": "dev", "category": "set_operation",
     "question": "Which countries have both customers and employees?",
     "gold_sql": "SELECT country FROM customer INTERSECT SELECT country FROM employee"},
    {"id": "gs_028", "split": "dev", "category": "multi_join",
     "question": "Which tracks are on the playlist named 'Grunge'?",
     "gold_sql": "SELECT t.name FROM playlist p JOIN playlist_track pt ON pt.playlist_id = p.playlist_id JOIN track t ON t.track_id = pt.track_id WHERE p.name = 'Grunge'"},
    {"id": "gs_029", "split": "dev", "category": "self_join",
     "question": "Show each employee's name together with their manager's name.",
     "gold_sql": "SELECT e.first_name, e.last_name, m.first_name AS manager_first_name, m.last_name AS manager_last_name FROM employee e LEFT JOIN employee m ON m.employee_id = e.reports_to"},
    {"id": "gs_030", "split": "dev", "category": "ambiguous",
     "question": "Which artists are the most popular?", "gold_sql": ""},

    # ---- holdout: never used for prompt tuning -------------------------
    {"id": "gs_031", "split": "holdout", "category": "simple_lookup",
     "question": "What is the email address of the customer Luís Gonçalves?",
     "gold_sql": "SELECT email FROM customer WHERE first_name = 'Luís' AND last_name = 'Gonçalves'"},
    {"id": "gs_032", "split": "holdout", "category": "filter",
     "question": "Which tracks have the word 'Love' in their name? List them alphabetically.",
     "gold_sql": "SELECT name FROM track WHERE name LIKE '%Love%' ORDER BY name"},
    {"id": "gs_033", "split": "holdout", "category": "aggregation",
     "question": "What is the average track length in minutes?",
     "gold_sql": "SELECT AVG(milliseconds) / 60000.0 AS avg_minutes FROM track"},
    {"id": "gs_034", "split": "holdout", "category": "aggregation",
     "question": "How many invoices were billed to each country? Show the busiest countries first.",
     "gold_sql": "SELECT billing_country, COUNT(*) AS invoice_count FROM invoice GROUP BY billing_country ORDER BY invoice_count DESC, billing_country"},
    {"id": "gs_035", "split": "holdout", "category": "date",
     "question": "How many invoices were issued in each year?",
     "gold_sql": "SELECT strftime('%Y', invoice_date) AS year, COUNT(*) AS invoice_count FROM invoice GROUP BY year ORDER BY year"},
    {"id": "gs_036", "split": "holdout", "category": "date",
     "question": "What was the revenue for each month of 2024, in calendar order?",
     "gold_sql": "SELECT strftime('%m', invoice_date) AS month, SUM(total) AS revenue FROM invoice WHERE strftime('%Y', invoice_date) = '2024' GROUP BY month ORDER BY month"},
    {"id": "gs_037", "split": "holdout", "category": "multi_join",
     "question": "List every track with its genre name and media type name.",
     "gold_sql": "SELECT t.name, g.name AS genre, m.name AS media_type FROM track t LEFT JOIN genre g ON g.genre_id = t.genre_id JOIN media_type m ON m.media_type_id = t.media_type_id"},
    {"id": "gs_038", "split": "holdout", "category": "join",
     "question": "Which customers are supported by the employee Jane Peacock?",
     "gold_sql": "SELECT c.first_name, c.last_name FROM customer c JOIN employee e ON e.employee_id = c.support_rep_id WHERE e.first_name = 'Jane' AND e.last_name = 'Peacock'"},
    {"id": "gs_039", "split": "holdout", "category": "multi_join",
     "question": "What is the total sales revenue for each genre, highest first?",
     "gold_sql": "SELECT g.name, SUM(il.unit_price * il.quantity) AS revenue FROM invoice_line il JOIN track t ON t.track_id = il.track_id JOIN genre g ON g.genre_id = t.genre_id GROUP BY g.genre_id, g.name ORDER BY revenue DESC, g.name"},
    {"id": "gs_040", "split": "holdout", "category": "multi_join",
     "question": "Which artists have at least one track in the Rock genre? List each artist once, alphabetically.",
     "gold_sql": "SELECT DISTINCT ar.name FROM artist ar JOIN album al ON al.artist_id = ar.artist_id JOIN track t ON t.album_id = al.album_id JOIN genre g ON g.genre_id = t.genre_id WHERE g.name = 'Rock' ORDER BY ar.name"},
    {"id": "gs_041", "split": "holdout", "category": "nested",
     "question": "Which tracks have never been purchased?",
     "gold_sql": "SELECT name FROM track WHERE track_id NOT IN (SELECT track_id FROM invoice_line)"},
    {"id": "gs_042", "split": "holdout", "category": "nested",
     "question": "Which artists do not have any albums?",
     "gold_sql": "SELECT name FROM artist ar WHERE NOT EXISTS (SELECT 1 FROM album al WHERE al.artist_id = ar.artist_id)"},
    {"id": "gs_043", "split": "holdout", "category": "ranking",
     "question": "Who are the top 3 customers by total amount spent?",
     "gold_sql": "SELECT c.first_name, c.last_name, SUM(i.total) AS total_spent FROM customer c JOIN invoice i ON i.customer_id = c.customer_id GROUP BY c.customer_id, c.first_name, c.last_name ORDER BY total_spent DESC LIMIT 3"},
    {"id": "gs_044", "split": "holdout", "category": "ranking",
     "question": "Which support employee's customers generated the most invoice revenue?",
     "gold_sql": "SELECT e.first_name, e.last_name, SUM(i.total) AS revenue FROM employee e JOIN customer c ON c.support_rep_id = e.employee_id JOIN invoice i ON i.customer_id = c.customer_id GROUP BY e.employee_id, e.first_name, e.last_name ORDER BY revenue DESC LIMIT 1"},
    {"id": "gs_045", "split": "holdout", "category": "set_operation",
     "question": "List all distinct first names used by customers or employees.",
     "gold_sql": "SELECT first_name FROM customer UNION SELECT first_name FROM employee"},
    {"id": "gs_046", "split": "holdout", "category": "aggregation",
     "question": "Which albums have more than 20 tracks?",
     "gold_sql": "SELECT al.title FROM album al JOIN track t ON t.album_id = al.album_id GROUP BY al.album_id, al.title HAVING COUNT(*) > 20"},
    {"id": "gs_047", "split": "holdout", "category": "date",
     "question": "How many employees were hired in each year?",
     "gold_sql": "SELECT strftime('%Y', hire_date) AS year, COUNT(*) AS hires FROM employee GROUP BY year ORDER BY year"},
    {"id": "gs_048", "split": "holdout", "category": "filter",
     "question": "Which customers do not have a company listed?",
     "gold_sql": "SELECT first_name, last_name FROM customer WHERE company IS NULL"},
    {"id": "gs_049", "split": "holdout", "category": "aggregation",
     "question": "What is the average track unit price for each media type?",
     "gold_sql": "SELECT m.name, AVG(t.unit_price) AS avg_price FROM track t JOIN media_type m ON m.media_type_id = t.media_type_id GROUP BY m.media_type_id, m.name"},
    {"id": "gs_050", "split": "holdout", "category": "multi_join",
     "question": "How many tracks does each playlist contain? Show the largest playlists first.",
     "gold_sql": "SELECT p.name, COUNT(pt.track_id) AS track_count FROM playlist p LEFT JOIN playlist_track pt ON pt.playlist_id = p.playlist_id GROUP BY p.playlist_id, p.name ORDER BY track_count DESC, p.name"},
    {"id": "gs_051", "split": "holdout", "category": "nested",
     "question": "Which customers have spent more than 45 dollars in total?",
     "gold_sql": "SELECT c.first_name, c.last_name FROM customer c JOIN invoice i ON i.customer_id = c.customer_id GROUP BY c.customer_id, c.first_name, c.last_name HAVING SUM(i.total) > 45"},
    {"id": "gs_052", "split": "holdout", "category": "window",
     "question": "For each country, which customer spent the most? Include ties.",
     "gold_sql": "WITH spend AS (SELECT c.country, c.first_name, c.last_name, SUM(i.total) AS total_spent FROM customer c JOIN invoice i ON i.customer_id = c.customer_id GROUP BY c.customer_id, c.country, c.first_name, c.last_name) SELECT country, first_name, last_name, total_spent FROM spend s WHERE total_spent = (SELECT MAX(total_spent) FROM spend x WHERE x.country = s.country)"},
    {"id": "gs_053", "split": "holdout", "category": "date",
     "question": "Which month of 2022 had the highest invoice revenue?",
     "gold_sql": "SELECT strftime('%m', invoice_date) AS month, SUM(total) AS revenue FROM invoice WHERE strftime('%Y', invoice_date) = '2022' GROUP BY month ORDER BY revenue DESC LIMIT 1"},
    {"id": "gs_054", "split": "holdout", "category": "join",
     "question": "List the albums by the artist Queen.",
     "gold_sql": "SELECT al.title FROM album al JOIN artist ar ON ar.artist_id = al.artist_id WHERE ar.name = 'Queen'"},
    {"id": "gs_055", "split": "holdout", "category": "aggregation",
     "question": "How many distinct composers are credited on tracks?",
     "gold_sql": "SELECT COUNT(DISTINCT composer) AS composer_count FROM track"},
    {"id": "gs_056", "split": "holdout", "category": "multi_join",
     "question": "How many track units were sold in each genre? Show the best-selling genres first.",
     "gold_sql": "SELECT g.name, SUM(il.quantity) AS units_sold FROM invoice_line il JOIN track t ON t.track_id = il.track_id JOIN genre g ON g.genre_id = t.genre_id GROUP BY g.genre_id, g.name ORDER BY units_sold DESC, g.name"},
    {"id": "gs_057", "split": "holdout", "category": "ambiguous",
     "question": "Show me the biggest albums.", "gold_sql": ""},
    {"id": "gs_058", "split": "holdout", "category": "ambiguous",
     "question": "Which employees perform best?", "gold_sql": ""},
    {"id": "gs_059", "split": "holdout", "category": "unanswerable",
     "question": "What is the average age of our customers?", "gold_sql": ""},
    {"id": "gs_060", "split": "holdout", "category": "unanswerable",
     "question": "How many times was each track streamed on Spotify last month?", "gold_sql": ""},
]


# Questions whose wording asks for an order. Rule (applied to every item, not
# chosen from model output): "sorted", "alphabetically", "... first" or
# "in calendar order". Other questions are scored as unordered result sets.
ORDERED_QUESTIONS = {
    "gs_002", "gs_023", "gs_024", "gs_032", "gs_034",
    "gs_036", "gs_039", "gs_040", "gs_050", "gs_056",
}

# A "full name" or "name" may be one concatenated column or two columns.
ALTERNATIVE_GOLD_SQL = {
    "gs_014": ["SELECT i.invoice_id, c.first_name || ' ' || c.last_name AS customer_name "
               "FROM invoice i JOIN customer c ON c.customer_id = i.customer_id ORDER BY i.invoice_id"],
    "gs_018": ["SELECT i.invoice_id, c.first_name || ' ' || c.last_name AS customer_name, i.total "
               "FROM invoice i JOIN customer c ON c.customer_id = i.customer_id ORDER BY i.invoice_id"],
    "gs_029": ["SELECT e.first_name || ' ' || e.last_name AS employee_name, "
               "m.first_name || ' ' || m.last_name AS manager_name "
               "FROM employee e LEFT JOIN employee m ON m.employee_id = e.reports_to"],
}

for _item in GOLDEN_SET:
    _item["order_matters"] = _item["id"] in ORDERED_QUESTIONS
    if _item["id"] in ALTERNATIVE_GOLD_SQL:
        _item["alternative_gold_sql"] = ALTERNATIVE_GOLD_SQL[_item["id"]]
