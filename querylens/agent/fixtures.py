"""Deterministic planner fixtures for QUERYLENS_TEST_MODE=1.

These exact-match plans let tests, CI and the evaluation harness exercise the
pipeline without a model provider. They are NOT a model and must never be
reported as accuracy. The live prompt deliberately shares no examples with
these fixtures or the golden evaluation set (see ADR 0008).
"""
from __future__ import annotations

from typing import Any

FALLBACK_PLANS: dict[str, dict[str, Any]] = {
    "list the titles of all albums in the database.": {
        "sql": "SELECT title FROM album ORDER BY title",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show the names of all artists sorted alphabetically.": {
        "sql": "SELECT name FROM artist ORDER BY name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "find the track names for track_id 10.": {
        "sql": "SELECT name FROM track WHERE track_id = 10",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "which customers live in canada?": {
        "sql": "SELECT first_name, last_name FROM customer WHERE country = 'Canada' ORDER BY last_name, first_name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "what are the invoice ids for invoices over 10 dollars?": {
        "sql": "SELECT invoice_id FROM invoice WHERE total > 10 ORDER BY invoice_id",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show the album titles that begin with 'a'.": {
        "sql": "SELECT title FROM album WHERE title LIKE 'A%' ORDER BY title",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show me albums with a bad column": {
        "sql": "SELECT album_name FROM album",
        "assumptions": [],
        "confidence": 0.8,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "how many tracks are there in the database?": {
        "sql": "SELECT COUNT(*) AS track_count FROM track",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "what is the total revenue from all invoices?": {
        "sql": "SELECT SUM(total) AS total_revenue FROM invoice",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "what is the average invoice total?": {
        "sql": "SELECT AVG(total) AS avg_invoice_total FROM invoice",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "how many albums does each artist have?": {
        "sql": "SELECT a.artist_id, a.name, COUNT(al.album_id) AS album_count FROM artist a LEFT JOIN album al ON al.artist_id = a.artist_id GROUP BY a.artist_id, a.name ORDER BY a.name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "how many tracks are in each album?": {
        "sql": "SELECT al.album_id, al.title, COUNT(t.track_id) AS track_count FROM album al LEFT JOIN track t ON t.album_id = al.album_id GROUP BY al.album_id, al.title ORDER BY al.title",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "what is the total revenue per customer?": {
        "sql": "SELECT c.customer_id, c.first_name, c.last_name, SUM(i.total) AS total_spend FROM customer c LEFT JOIN invoice i ON i.customer_id = c.customer_id GROUP BY c.customer_id, c.first_name, c.last_name ORDER BY total_spend DESC, c.last_name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show the artist name and album title for each album.": {
        "sql": "SELECT ar.name AS artist_name, al.title AS album_title FROM album al JOIN artist ar ON ar.artist_id = al.artist_id ORDER BY ar.name, al.title",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "list invoice ids with the customer full name for each invoice.": {
        "sql": "SELECT i.invoice_id, c.first_name, c.last_name FROM invoice i JOIN customer c ON c.customer_id = i.customer_id ORDER BY i.invoice_id",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show the track names and their album titles.": {
        "sql": "SELECT t.name AS track_name, al.title AS album_title FROM track t JOIN album al ON al.album_id = t.album_id ORDER BY al.title, t.name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "list invoices with their line items and quantities.": {
        "sql": "SELECT i.invoice_id, il.invoice_line_id, il.quantity, t.name AS track_name FROM invoice i JOIN invoice_line il ON il.invoice_id = i.invoice_id JOIN track t ON t.track_id = il.track_id ORDER BY i.invoice_id, il.invoice_line_id",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "list the track names for invoice lines with a unit price above 1 dollar.": {
        "sql": "SELECT il.invoice_id, t.name AS track_name, il.unit_price FROM invoice_line il JOIN track t ON t.track_id = il.track_id WHERE il.unit_price > 1 ORDER BY il.invoice_id, t.name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show each invoice with the customer name and total amount.": {
        "sql": "SELECT i.invoice_id, c.first_name, c.last_name, i.total FROM invoice i JOIN customer c ON c.customer_id = i.customer_id ORDER BY i.invoice_id",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "which customers spent more than the average invoice total?": {
        "sql": "SELECT c.customer_id, c.first_name, c.last_name, SUM(i.total) AS total_spend FROM customer c JOIN invoice i ON i.customer_id = c.customer_id GROUP BY c.customer_id, c.first_name, c.last_name HAVING SUM(i.total) > (SELECT AVG(total) FROM invoice) ORDER BY total_spend DESC",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "which albums have more tracks than the average number of tracks per album?": {
        "sql": "SELECT al.album_id, al.title FROM album al JOIN (SELECT album_id, COUNT(*) AS track_count FROM track GROUP BY album_id) t ON t.album_id = al.album_id WHERE t.track_count > (SELECT AVG(track_count) FROM (SELECT album_id, COUNT(*) AS track_count FROM track GROUP BY album_id) sub) ORDER BY al.title",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show the top selling tracks.": {
        "sql": "",
        "assumptions": ["Ambiguous: 'top selling' could mean by revenue or by quantity. Asking for clarification."],
        "confidence": 0.0,
        "clarification_needed": True,
        "clarifying_questions": ["Do you mean top selling by revenue or by quantity sold?"],
    },
    "which customers are the most valuable?": {
        "sql": "",
        "assumptions": ["Ambiguous: 'most valuable' could mean highest total spend or highest number of purchases."],
        "confidence": 0.0,
        "clarification_needed": True,
        "clarifying_questions": ["Do you mean most valuable by total spend or by number of invoices?"],
    },
}
