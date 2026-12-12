import csv
import io
import json
from datetime import date, datetime
from flask import Blueprint, Response, render_template, session, redirect, url_for, request
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from db import db_connection
from routes.investment import summarize_investments
from services.balance_snapshot_service import ASSET_TYPES, LIABILITY_TYPES, get_unlinked_investment_total

report_bp = Blueprint('report', __name__, url_prefix='/report')


def _fetch_yearly_report(user_id, year):
    today = date.today()
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT DISTINCT EXTRACT(YEAR FROM date)::int AS year
                FROM transactions
                WHERE user_id = %s
                UNION
                SELECT DISTINCT EXTRACT(YEAR FROM snapshot_date)::int AS year
                FROM balance_snapshots
                WHERE user_id = %s
                ORDER BY year DESC
            """, (user_id, user_id))
            years = [r['year'] for r in cur.fetchall()]
            if today.year not in years:
                years.insert(0, today.year)
            if year not in years:
                years.insert(0, year)
            years = sorted(set(years), reverse=True)

            # Income by category
            cur.execute("""
                SELECT COALESCE(c.name, 'Uncategorized') AS category, COALESCE(SUM(t.amount), 0) AS total
                FROM transactions t
                LEFT JOIN categories c ON t.category_id = c.id
                WHERE t.user_id = %s
                  AND t.type = 'income'
                  AND EXTRACT(YEAR FROM t.date) = %s
                GROUP BY 1
                ORDER BY total DESC
            """, (user_id, year))
            income_breakdown = [{'category': r['category'], 'total': float(r['total'])} for r in cur.fetchall()]

            # Expense by category
            cur.execute("""
                SELECT COALESCE(c.name, 'Uncategorized') AS category, COALESCE(SUM(t.amount), 0) AS total
                FROM transactions t
                LEFT JOIN categories c ON t.category_id = c.id
                WHERE t.user_id = %s
                  AND t.type = 'expense'
                  AND EXTRACT(YEAR FROM t.date) = %s
                GROUP BY 1
                ORDER BY total DESC
            """, (user_id, year))
            expense_breakdown = [{'category': r['category'], 'total': float(r['total'])} for r in cur.fetchall()]

            # Monthly totals for year
            cur.execute("""
                SELECT
                    EXTRACT(MONTH FROM date)::int AS month,
                    COALESCE(SUM(CASE WHEN type = 'income' THEN amount ELSE 0 END), 0) AS income,
                    COALESCE(SUM(CASE WHEN type = 'expense' THEN amount ELSE 0 END), 0) AS expense
                FROM transactions
                WHERE user_id = %s AND EXTRACT(YEAR FROM date) = %s
                GROUP BY 1
                ORDER BY 1
            """, (user_id, year))
            monthly_map = {r['month']: (float(r['income']), float(r['expense'])) for r in cur.fetchall()}

            # Net worth snapshots for year
            cur.execute("""
                SELECT snapshot_date, total_assets, total_liabilities, net_worth
                FROM balance_snapshots
                WHERE user_id = %s AND EXTRACT(YEAR FROM snapshot_date) = %s
                ORDER BY snapshot_date ASC
            """, (user_id, year))
            snapshots = cur.fetchall()

            # Current live net worth (active accounts + unlinked investments)
            cur.execute("""
                SELECT LOWER(type) AS type, balance
                FROM accounts
                WHERE user_id = %s AND is_active = TRUE
            """, (user_id,))
            accts = cur.fetchall()
            unlinked_inv = get_unlinked_investment_total(cur, user_id)

            # Investments
            cur.execute("""
                SELECT
                    i.id, i.name, i.investment_type, i.quantity, i.cost_basis,
                    i.current_value, i.linked_account_id, i.updated_at,
                    a.name AS linked_account_name
                FROM investments i
                LEFT JOIN accounts a ON i.linked_account_id = a.id AND a.user_id = i.user_id
                WHERE i.user_id = %s
                ORDER BY i.name
            """, (user_id,))
            inv_rows = cur.fetchall()

    total_income = round(sum(r['total'] for r in income_breakdown), 2)
    total_expense = round(sum(r['total'] for r in expense_breakdown), 2)
    net_cash_flow = round(total_income - total_expense, 2)
    savings_rate = round((net_cash_flow / total_income) * 100, 1) if total_income > 0 else 0.0

    monthly_rows = []
    for m in range(1, 13):
        inc, exp = monthly_map.get(m, (0.0, 0.0))
        monthly_rows.append({
            'month': date(year, m, 1).strftime('%b'),
            'income': round(inc, 2),
            'expense': round(exp, 2),
            'net': round(inc - exp, 2),
        })

    live_assets = sum(float(a['balance'] or 0) for a in accts if a['type'] in ASSET_TYPES) + unlinked_inv
    live_liabilities = sum(float(a['balance'] or 0) for a in accts if a['type'] in LIABILITY_TYPES)
    live_net_worth = round(live_assets + live_liabilities, 2)

    nw_start = float(snapshots[0]['net_worth']) if snapshots else (live_net_worth if year == today.year else 0.0)
    nw_start_label = snapshots[0]['snapshot_date'].strftime('%d %b %Y') if snapshots else 'No snapshot'
    if year == today.year:
        nw_end = live_net_worth
        nw_end_label = f"Current ({today.strftime('%d %b %Y')})"
    elif snapshots:
        nw_end = float(snapshots[-1]['net_worth'])
        nw_end_label = snapshots[-1]['snapshot_date'].strftime('%d %b %Y')
    else:
        nw_end = 0.0
        nw_end_label = 'No snapshot'

    holdings, inv_summary, _ = summarize_investments(inv_rows)

    return {
        'year': year,
        'years': years,
        'total_income': total_income,
        'total_expense': total_expense,
        'net_cash_flow': net_cash_flow,
        'savings_rate': savings_rate,
        'income_breakdown': income_breakdown,
        'expense_breakdown': expense_breakdown,
        'monthly_rows': monthly_rows,
        'nw_start': round(nw_start, 2),
        'nw_start_label': nw_start_label,
        'nw_end': round(nw_end, 2),
        'nw_end_label': nw_end_label,
        'nw_change': round(nw_end - nw_start, 2),
        'holdings': holdings,
        'inv_summary': inv_summary,
    }


def build_data_pdf(report):
    """Build a plain, data-only yearly financial report PDF (custom styling deferred)."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 48

    def next_line(step=15):
        nonlocal y
        y -= step
        if y < 50:
            c.showPage()
            c.setFont('Helvetica', 10)
            y = height - 48

    def heading(text):
        nonlocal y
        next_line(22)
        c.setFont('Helvetica-Bold', 12)
        c.drawString(40, y, text)
        c.setFont('Helvetica', 10)
        next_line(16)

    def row(label, value):
        c.drawString(50, y, str(label))
        c.drawRightString(width - 40, y, str(value))
        next_line(14)

    c.setFont('Helvetica-Bold', 15)
    c.drawString(40, y, f"Metronix Yearly Financial Report - {report['year']}")
    next_line(16)
    c.setFont('Helvetica', 9)
    c.drawString(40, y, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")

    heading("1. Yearly Cash Flow Summary")
    row("Total Income", f"RM {report['total_income']:,.2f}")
    row("Total Expense", f"RM {report['total_expense']:,.2f}")
    row("Net Cash Flow", f"RM {report['net_cash_flow']:,.2f}")
    row("Savings Rate", f"{report['savings_rate']:.1f}%")

    heading("2. Yearly Income Breakdown")
    if report['income_breakdown']:
        for item in report['income_breakdown']:
            row(item['category'], f"RM {item['total']:,.2f}")
    else:
        row("No income records", "--")

    heading("3. Yearly Expense Breakdown")
    if report['expense_breakdown']:
        for item in report['expense_breakdown']:
            row(item['category'], f"RM {item['total']:,.2f}")
    else:
        row("No expense records", "--")

    heading("4. Monthly Summary")
    for m in report['monthly_rows']:
        row(
            m['month'],
            f"Inc: RM {m['income']:,.2f} | Exp: RM {m['expense']:,.2f} | Net: RM {m['net']:,.2f}",
        )

    heading("5. Net Worth (Start vs End of Year)")
    row(f"Start ({report['nw_start_label']})", f"RM {report['nw_start']:,.2f}")
    row(f"End ({report['nw_end_label']})", f"RM {report['nw_end']:,.2f}")
    row("Net Worth Change", f"RM {report['nw_change']:+,.2f}")

    heading("6. Investment Summary")
    inv = report['inv_summary']
    row("Open Portfolio Value", f"RM {inv['total_value']:,.2f}")
    row("Open Cost Basis", f"RM {inv['total_cost']:,.2f}")
    row("Unrealized Gain / Loss", f"RM {inv['unrealized_gain']:+,.2f} ({inv['unrealized_pct']:+.2f}%)")
    row("Realized Gain / Loss", f"RM {inv['realized_gain']:+,.2f} ({inv['realized_pct']:+.2f}%)")

    if report['holdings']:
        next_line(6)
        for h in report['holdings']:
            status = 'Realized' if h['is_realized'] else 'Unrealized'
            row(
                f"{h['name']} ({h['type_label']} - {status})",
                f"Cost: RM {h['cost_basis']:,.2f} | Val: RM {h['current_value']:,.2f} | G/L: RM {h['gain_loss']:+,.2f}",
            )

    c.save()
    return buf.getvalue()


@report_bp.route('/', methods=['GET'])
def report_page():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    selected_year = request.args.get('year', date.today().year, type=int) or date.today().year
    report = _fetch_yearly_report(user_id, selected_year)

    return render_template(
        'report.html',
        report=report,
        selected_year=selected_year,
        years=report['years'],
        current_page='report',
    )


@report_bp.route('/pdf', methods=['GET'])
def download_pdf():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    year = request.args.get('year', date.today().year, type=int) or date.today().year
    report = _fetch_yearly_report(user_id, year)
    pdf_bytes = build_data_pdf(report)

    return Response(
        pdf_bytes,
        mimetype='application/pdf',
        headers={'Content-Disposition': f'attachment; filename="metronix_report_{year}.pdf"'},
    )


@report_bp.route('/export', methods=['GET'])
def export_data():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    year = request.args.get('year', date.today().year, type=int) or date.today().year
    dataset = (request.args.get('dataset') or 'transactions').lower()
    fmt = (request.args.get('format') or 'csv').lower()

    if dataset not in ('transactions', 'assets', 'liabilities', 'investments'):
        return redirect(url_for('report.report_page', year=year))
    if fmt not in ('csv', 'json'):
        fmt = 'csv'

    with db_connection() as conn:
        with conn.cursor() as cur:
            if dataset == 'transactions':
                cur.execute("""
                    SELECT
                        t.id, t.date, t.type, t.amount, t.description, t.notes,
                        COALESCE(c.name, '') AS category,
                        COALESCE(a.name, '') AS account,
                        COALESCE(ta.name, '') AS transfer_account
                    FROM transactions t
                    LEFT JOIN categories c ON t.category_id = c.id
                    LEFT JOIN accounts a ON t.account_id = a.id
                    LEFT JOIN accounts ta ON t.transfer_account_id = ta.id
                    WHERE t.user_id = %s AND EXTRACT(YEAR FROM t.date) = %s
                    ORDER BY t.date ASC, t.id ASC
                """, (user_id, year))
                rows = cur.fetchall()
                fields = ['id', 'date', 'type', 'amount', 'category', 'account', 'transfer_account', 'description', 'notes']
            elif dataset == 'assets':
                cur.execute("""
                    SELECT id, name, type, opening_balance, balance, is_active, created_at
                    FROM accounts
                    WHERE user_id = %s AND LOWER(type) = ANY(%s)
                    ORDER BY name
                """, (user_id, ASSET_TYPES))
                rows = cur.fetchall()
                fields = ['id', 'name', 'type', 'opening_balance', 'balance', 'is_active', 'created_at']
            elif dataset == 'liabilities':
                cur.execute("""
                    SELECT id, name, type, opening_balance, balance, is_active, created_at
                    FROM accounts
                    WHERE user_id = %s AND LOWER(type) = ANY(%s)
                    ORDER BY name
                """, (user_id, LIABILITY_TYPES))
                rows = cur.fetchall()
                fields = ['id', 'name', 'type', 'opening_balance', 'balance', 'is_active', 'created_at']
            else:  # investments
                cur.execute("""
                    SELECT
                        i.id, i.name, i.investment_type, i.quantity, i.cost_basis, i.current_value,
                        (i.current_value - i.cost_basis) AS gain_loss,
                        CASE WHEN i.quantity = 0 THEN 'realized' ELSE 'unrealized' END AS gain_status,
                        COALESCE(a.name, '') AS linked_account,
                        i.updated_at
                    FROM investments i
                    LEFT JOIN accounts a ON i.linked_account_id = a.id AND a.user_id = i.user_id
                    WHERE i.user_id = %s
                    ORDER BY i.name
                """, (user_id,))
                rows = cur.fetchall()
                fields = ['id', 'name', 'investment_type', 'quantity', 'cost_basis', 'current_value', 'gain_loss', 'gain_status', 'linked_account', 'updated_at']

    def _serialize(v):
        if isinstance(v, (date, datetime)):
            return v.isoformat()
        if v is None:
            return ''
        return float(v) if hasattr(v, 'as_tuple') else v

    serialized = [{f: _serialize(r.get(f)) for f in fields} for r in rows]
    filename = f"metronix_{dataset}_{year}.{fmt}"

    if fmt == 'json':
        payload = json.dumps({'year': year, 'dataset': dataset, 'records': serialized}, indent=2)
        return Response(
            payload,
            mimetype='application/json',
            headers={'Content-Disposition': f'attachment; filename="{filename}"'},
        )

    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    writer.writerows(serialized)
    return Response(
        out.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )
