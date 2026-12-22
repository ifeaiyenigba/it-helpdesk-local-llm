# Architecture and Data

## Request flow
Staff phone or PC browser sends the rough sentence to the ticketing server. The server calls the Ollama container on the same PC. Ollama returns structured ticket fields. The server validates category and priority, then returns the filled form to the client. Clients do not run the LLM.

If Ollama is unavailable, server-side offline rules fill the form so staff can still submit.

## Components
- Ticketing container: Python standard library web app, port 8080.
- Ollama container: Qwen2.5 0.5B model, internal Docker network only.
- SQLite database: `data\ticketing.db`.
- Attachments: `data\attachments`.
- Ollama model volume: managed by Docker.

## Main data
Users, tickets, comments, internal notes, categories, attachments, knowledge articles, notifications, activity and satisfaction ratings.

## Health
`GET /health` returns app version and LLM status, configured model, Ollama URL, installed models and exact connection error when unavailable.
