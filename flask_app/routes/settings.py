from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from db import db_connection

settings_bp = Blueprint('settings', __name__, url_prefix='/settings')


def _has_is_fixed(cur):
    cur.execute("""
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'categories'
          AND column_name = 'is_fixed'
        LIMIT 1
    """)
    return cur.fetchone() is not None


@settings_bp.route('/', methods=['GET'])
def settings_page():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    with db_connection() as conn:
        with conn.cursor() as cur:
            has_is_fixed = _has_is_fixed(cur)
            fixed_col = "COALESCE(is_fixed, FALSE) AS is_fixed" if has_is_fixed else "FALSE AS is_fixed"
            cur.execute(f"""
                SELECT id, name, LOWER(type) AS type, is_active, {fixed_col}
                FROM categories
                WHERE user_id = %s
                ORDER BY type ASC, is_active DESC, name ASC
            """, (user_id,))
            rows = cur.fetchall()

    income_categories = [r for r in rows if r['type'] == 'income']
    expense_categories = [r for r in rows if r['type'] == 'expense']

    return render_template(
        'settings.html',
        income_categories=income_categories,
        expense_categories=expense_categories,
        has_is_fixed=has_is_fixed,
        current_page='settings',
    )


@settings_bp.route('/categories/add', methods=['POST'])
def add_category():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    name = (request.form.get('name') or '').strip()
    cat_type = (request.form.get('type') or '').strip().lower()
    is_fixed = request.form.get('is_fixed') == 'on' and cat_type == 'expense'

    if not name or cat_type not in ('income', 'expense'):
        flash('Please provide a valid category name and type.', 'error')
        return redirect(url_for('settings.settings_page'))

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM categories WHERE user_id = %s AND LOWER(name) = LOWER(%s) AND LOWER(type) = %s LIMIT 1",
                (user_id, name, cat_type),
            )
            if cur.fetchone():
                flash(f'Category "{name}" already exists.', 'error')
                return redirect(url_for('settings.settings_page'))

            if _has_is_fixed(cur):
                cur.execute("""
                    INSERT INTO categories (user_id, name, type, is_active, is_fixed, created_at)
                    VALUES (%s, %s, %s, TRUE, %s, NOW())
                """, (user_id, name, cat_type, is_fixed))
            else:
                cur.execute("""
                    INSERT INTO categories (user_id, name, type, is_active, created_at)
                    VALUES (%s, %s, %s, TRUE, NOW())
                """, (user_id, name, cat_type))
            conn.commit()

    flash(f'Category "{name}" created.', 'success')
    return redirect(url_for('settings.settings_page'))


@settings_bp.route('/categories/edit/<int:category_id>', methods=['POST'])
def edit_category(category_id):
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    name = (request.form.get('name') or '').strip()
    is_active = request.form.get('is_active', 'true').lower() in ('true', '1', 'on', 'active')
    is_fixed = request.form.get('is_fixed', 'false').lower() in ('true', '1', 'on')

    if not name:
        flash('Category name cannot be empty.', 'error')
        return redirect(url_for('settings.settings_page'))

    with db_connection() as conn:
        with conn.cursor() as cur:
            if _has_is_fixed(cur):
                cur.execute("""
                    UPDATE categories
                    SET name = %s,
                        is_active = %s,
                        is_fixed = CASE WHEN LOWER(type) = 'expense' THEN %s ELSE FALSE END
                    WHERE id = %s AND user_id = %s
                """, (name, is_active, is_fixed, category_id, user_id))
            else:
                cur.execute("""
                    UPDATE categories
                    SET name = %s, is_active = %s
                    WHERE id = %s AND user_id = %s
                """, (name, is_active, category_id, user_id))
            conn.commit()

    flash(f'Category "{name}" updated.', 'success')
    return redirect(url_for('settings.settings_page'))


@settings_bp.route('/categories/delete/<int:category_id>', methods=['POST'])
def delete_category(category_id):
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT name FROM categories WHERE id = %s AND user_id = %s", (category_id, user_id))
            cat = cur.fetchone()
            if not cat:
                return redirect(url_for('settings.settings_page'))

            cur.execute("""
                SELECT (
                    EXISTS (SELECT 1 FROM transactions WHERE category_id = %s)
                    OR EXISTS (SELECT 1 FROM budgets WHERE category_id = %s)
                ) AS has_links
            """, (category_id, category_id))
            if cur.fetchone()['has_links']:
                cur.execute(
                    "UPDATE categories SET is_active = FALSE WHERE id = %s AND user_id = %s",
                    (category_id, user_id),
                )
                conn.commit()
                flash(f'Category "{cat["name"]}" has linked records and was archived.', 'success')
            else:
                cur.execute(
                    "DELETE FROM categories WHERE id = %s AND user_id = %s",
                    (category_id, user_id),
                )
                conn.commit()
                flash(f'Category "{cat["name"]}" deleted.', 'success')

    return redirect(url_for('settings.settings_page'))
