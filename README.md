# Metronix

**Web-Based Personal Financial Management System**

## Overview

Metronix is a web-based personal financial management system built using Flask. It is designed to provide clear, structured visibility into personal finances by tracking income, expenses, budgets, account balances, and monthly financial performance through a dashboard-driven interface.

This project prioritizes correctness, maintainability, and real-world financial workflows over visual gimmicks.

## Objectives

- Centralize personal financial data
- Track income and expenses accurately
- Maintain consistent and reconcilable account balances
- Provide executive-style financial summaries
- Use a scalable and modular system architecture

## Key Features

- **Authentication & Isolation:** Session-based login with password hashing and per-user data scoping
- **Dashboard:** Liquid vs. non-liquid assets, total net worth, monthly income/expense chart, budget countdown utilization, recent transactions, and active savings goals
- **Accounts:** Cash, bank/savings, e-wallet, liability (credit/loans) management with edit, safe archive-on-linked-transactions, and a single auto-synced `Portfolio` investment account
- **Transactions:** Income, expense, and inter-account transfer tracking with atomic balance updates, overdraft protection (`allow_negative`), edit/delete with filter persistence, and client-side pagination
- **Budget:** Monthly category budgeting with actual spend tracking, MoM % comparison, and historical month views
- **Goals:** Savings and debt-payoff goal tracking linked to accounts, separating active and completed goals
- **Balance Sheet:** Live assets, liabilities, and net worth summary with monthly historical balance snapshots
- **Investments:** Holdings tracker with manual current-value updates, realized vs. unrealized gain/loss, and automatic `Portfolio` account synchronization
- **Analytics:** 8-section financial analytics module (Cashflow, Income, Expenses, Savings Rate Benchmark, Net Worth, Debt, Goal Progress with In Progress/Completed filters, and Cash Runway) supporting Year, Quarter, Month, and Custom date windows
- **Reports & Exports:** Printable PDF financial report plus CSV and JSON exports for transactions, assets, liabilities, and investments
- **Settings:** Income and expense category management (add, edit, archive/delete)
- **Unified UI:** Collapsible sidebar navigation, standardized typography, and dismissible flash notifications across all pages

## Tech Stack

### Backend
- Python & Flask (Modular Blueprints)
- PostgreSQL (`psycopg2`)
- APScheduler (automated monthly balance snapshots)
- ReportLab (PDF report generation)

### Frontend
- HTML & Jinja2 Templates (unified `base.html` layout)
- Tailwind CSS & custom design tokens (`metronix.css`)
- JavaScript & Apache ECharts (interactive data visualizations)

## System Architecture

Metronix follows a modular Flask architecture built around Blueprints:

- Each domain is isolated in its own route module (`routes/`)
- Shared financial logic (balance snapshots, portfolio syncing) lives in `services/`
- All authenticated pages extend a single `templates/base.html` layout
- Automated unit tests and transactional PostgreSQL UAT suites live in `tests/`

## Setup & Running Locally

1. Configure PostgreSQL and set environment variables (e.g. `DB_PASSWORD`, optional `SECRET_KEY`, `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PORT`).
2. Install dependencies and start the app from `flask_app/`:
   ```bash
   pip install -r requirements.txt
   python app.py
   ```
3. Run the automated test suite (unit + rolled-back live PostgreSQL UAT):
   ```bash
   python -m unittest discover -s tests -v
   ```

## Current Development Status

- **Core system complete:** Landing, Login, Dashboard, Transactions, Accounts, Budget, Goals, Balance Sheet, Investments, Analytics, Reports (PDF/CSV/JSON), and Settings
- **Verified:** 37/37 automated unit and live PostgreSQL UAT tests passing

## Potential Future Improvements

- CSRF protection and login rate limiting
- Optional PostgreSQL schema migration for persisted per-month budget targets (`budgets.year/month`) and fixed-expense flags (`categories.is_fixed`)
- REST API layer and mobile-first frontend

## License

**All Rights Reserved**

Copyright (c) 2026  
All rights reserved.

This source code is provided for viewing purposes only.  
No permission is granted to copy, modify, distribute, or use this software, in whole or in part, without explicit written permission from the author.

## Final Note

Metronix represents a structured and pragmatic approach to personal finance software development. It emphasizes architectural discipline, data correctness, and long-term maintainability, making it suitable for academic evaluation and controlled sharing.
