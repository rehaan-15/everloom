import os
import re
import sqlite3
import uuid
from functools import wraps
from flask import (
    Flask,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from database import (
    BASE_DIR,
    CATEGORIES,
    DB_PATH,
    ORDER_STATUSES,
    REGIONAL_CRAFTS,
    get_connection,
    init_db,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get(
    "EVERLOOM_SECRET_KEY", "everloom-artisan-marketplace-secret-key-2026"
)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB request limit
app.config["UPLOAD_FOLDER"] = os.path.join(BASE_DIR, "static", "uploads")
app.config["DATABASE"] = DB_PATH

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}
MAX_IMAGE_BYTES = 4 * 1024 * 1024  # 4 MB per image file
EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
init_db(app.config["DATABASE"])


def get_db():
    """Return a request-scoped SQLite connection."""
    if "db" not in g:
        g.db = get_connection(app.config["DATABASE"])
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    """Close the request-scoped database connection if open."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def is_valid_image_bytes(header_bytes):
    """Validate image magic bytes without relying on deprecated stdlib imghdr."""
    if header_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if header_bytes.startswith(b"\xff\xd8\xff"):
        return True
    if header_bytes.startswith((b"GIF87a", b"GIF89a")):
        return True
    if header_bytes.startswith(b"RIFF") and header_bytes[8:12] == b"WEBP":
        return True
    return False


def save_uploaded_image(file_storage, prefix="upload"):
    """Validate and save an uploaded image into static/uploads, returning relative path."""
    if not file_storage or not file_storage.filename:
        return None, "No file selected."

    filename = secure_filename(file_storage.filename)
    if "." not in filename:
        return None, "Invalid image filename. Please upload a PNG, JPG, WEBP, or GIF file."

    ext = filename.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return None, "Unsupported image format. Allowed formats: PNG, JPG, JPEG, WEBP, GIF."

    stream = file_storage.stream
    stream.seek(0, os.SEEK_END)
    size = stream.tell()
    stream.seek(0)

    if size == 0:
        return None, "Uploaded image file is empty."
    if size > MAX_IMAGE_BYTES:
        return None, "Image size must not exceed 4 MB."

    header = stream.read(16)
    stream.seek(0)
    if not is_valid_image_bytes(header):
        return None, "Uploaded file is not a valid image."

    unique_name = f"{prefix}_{uuid.uuid4().hex[:12]}.{ext}"
    dest_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
    file_storage.save(dest_path)
    return f"uploads/{unique_name}", None


def cleanup_uploaded_file(rel_path):
    """Safely remove a user-uploaded file from static/uploads (never removes seed images)."""
    if not rel_path or not rel_path.startswith("uploads/"):
        return
    full_path = os.path.abspath(os.path.join(BASE_DIR, "static", rel_path))
    uploads_root = os.path.abspath(app.config["UPLOAD_FOLDER"])
    if full_path.startswith(uploads_root) and os.path.isfile(full_path):
        try:
            os.remove(full_path)
        except OSError:
            pass


def is_valid_email(email):
    return bool(email and EMAIL_REGEX.match(email.strip()))


def normalize_phone(phone):
    digits = re.sub(r"[\s\-\(\)\+]", "", phone or "")
    return digits


def is_valid_phone(phone):
    digits = normalize_phone(phone)
    return digits.isdigit() and 10 <= len(digits) <= 15


def is_safe_next_url(target):
    return bool(target and target.startswith("/") and not target.startswith("//"))


def get_current_user():
    """Fetch logged-in user details (excluding password hash)."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    db = get_db()
    return db.execute(
        "SELECT user_id, name, email, phone, role, address, created_at FROM Users WHERE user_id = ?",
        (user_id,),
    ).fetchone()


def get_current_artisan(user_id=None):
    """Fetch artisan profile row for the given or logged-in user."""
    uid = user_id or session.get("user_id")
    if not uid:
        return None
    db = get_db()
    return db.execute(
        """
        SELECT a.*, u.name, u.email, u.phone, u.address
        FROM Artisans a
        JOIN Users u ON a.user_id = u.user_id
        WHERE a.user_id = ?
        """,
        (uid,),
    ).fetchone()


@app.context_processor
def inject_globals():
    """Expose global template context: current user, cart count, categories, statuses."""
    user = get_current_user()
    artisan = get_current_artisan(user["user_id"]) if user and user["role"] == "artisan" else None
    cart_count = 0

    if user and user["role"] == "customer":
        db = get_db()
        row = db.execute(
            "SELECT COALESCE(SUM(quantity), 0) AS total_qty FROM Cart WHERE customer_id = ?",
            (user["user_id"],),
        ).fetchone()
        cart_count = int(row["total_qty"]) if row else 0
    elif not user:
        guest_cart = session.get("guest_cart", {})
        if isinstance(guest_cart, dict):
            cart_count = sum(int(q) for q in guest_cart.values() if isinstance(q, int) and q > 0)

    return {
        "current_user": user,
        "current_artisan": artisan,
        "cart_count": cart_count,
        "all_categories": CATEGORIES,
        "order_statuses": ORDER_STATUSES,
    }


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if not user:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("login", next=request.path))
            if user["role"] not in roles:
                flash("You do not have permission to access this page.", "danger")
                return redirect(url_for("index"))
            return view(*args, **kwargs)

        return wrapped

    return decorator


def approved_artisan_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if not user:
            flash("Please log in with your artisan account.", "warning")
            return redirect(url_for("login", next=request.path))
        if user["role"] != "artisan":
            flash("Access restricted to registered artisans.", "danger")
            return redirect(url_for("index"))
        artisan = get_current_artisan(user["user_id"])
        if not artisan or artisan["approval_status"] != "approved":
            session.clear()
            flash(
                "Your artisan account is awaiting administrator approval or is inactive.",
                "warning",
            )
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def merge_guest_cart_into_db(customer_id):
    """Persist any items added before login into the customer's SQLite Cart."""
    guest_cart = session.pop("guest_cart", None)
    if not isinstance(guest_cart, dict) or not guest_cart:
        return

    db = get_db()
    for pid_str, qty in guest_cart.items():
        try:
            pid = int(pid_str)
            req_qty = int(qty)
        except (TypeError, ValueError):
            continue
        if req_qty <= 0:
            continue

        product = db.execute(
            """
            SELECT p.product_id, p.stock
            FROM Products p
            JOIN Artisans a ON p.artisan_id = a.artisan_id
            WHERE p.product_id = ? AND a.approval_status = 'approved'
            """,
            (pid,),
        ).fetchone()
        if not product or product["stock"] <= 0:
            continue

        existing = db.execute(
            "SELECT cart_id, quantity FROM Cart WHERE customer_id = ? AND product_id = ?",
            (customer_id, pid),
        ).fetchone()
        if existing:
            new_qty = min(existing["quantity"] + req_qty, product["stock"])
            db.execute(
                "UPDATE Cart SET quantity = ? WHERE cart_id = ?",
                (new_qty, existing["cart_id"]),
            )
        else:
            db.execute(
                "INSERT INTO Cart (customer_id, product_id, quantity) VALUES (?, ?, ?)",
                (customer_id, pid, min(req_qty, product["stock"])),
            )
    db.commit()


# ==============================================================================
# PUBLIC PAGES
# ==============================================================================


@app.route("/")
def index():
    db = get_db()

    category_rows = db.execute(
        """
        SELECT p.category, COUNT(p.product_id) AS item_count
        FROM Products p
        JOIN Artisans a ON p.artisan_id = a.artisan_id
        WHERE a.approval_status = 'approved'
        GROUP BY p.category
        """
    ).fetchall()
    category_counts = {row["category"]: row["item_count"] for row in category_rows}

    category_meta = {
        "Pottery": {"icon": "fa-jar", "image": "images/prod_blue_pottery.jpg"},
        "Handloom and Textiles": {"icon": "fa-rug", "image": "images/prod_pashmina_shawl.jpg"},
        "Wooden Crafts": {"icon": "fa-tree", "image": "images/prod_channapatna_toys.jpg"},
        "Bamboo Crafts": {"icon": "fa-seedling", "image": "images/prod_assam_bamboo_basket.jpg"},
        "Jewellery": {"icon": "fa-gem", "image": "images/prod_dokra_necklace.jpg"},
        "Paintings": {"icon": "fa-palette", "image": "images/prod_pattachitra.jpg"},
        "Home Decor": {"icon": "fa-lightbulb", "image": "images/prod_brass_diya_decor.jpg"},
    }

    featured_categories = [
        {
            "name": cat,
            "count": category_counts.get(cat, 0),
            "icon": category_meta[cat]["icon"],
            "image": category_meta[cat]["image"],
        }
        for cat in CATEGORIES
    ]

    featured_products = db.execute(
        """
        SELECT p.*, a.location AS artisan_location, u.name AS artisan_name,
               COALESCE(AVG(r.rating), 0) AS avg_rating, COUNT(r.review_id) AS review_count
        FROM Products p
        JOIN Artisans a ON p.artisan_id = a.artisan_id
        JOIN Users u ON a.user_id = u.user_id
        LEFT JOIN Reviews r ON p.product_id = r.product_id
        WHERE a.approval_status = 'approved' AND p.stock > 0
        GROUP BY p.product_id
        ORDER BY p.created_at DESC, p.product_id DESC
        LIMIT 8
        """
    ).fetchall()

    featured_artisans = db.execute(
        """
        SELECT a.*, u.name, COUNT(p.product_id) AS product_count
        FROM Artisans a
        JOIN Users u ON a.user_id = u.user_id
        LEFT JOIN Products p ON a.artisan_id = p.artisan_id
        WHERE a.approval_status = 'approved'
        GROUP BY a.artisan_id
        ORDER BY a.artisan_id ASC
        LIMIT 4
        """
    ).fetchall()

    return render_template(
        "index.html",
        featured_categories=featured_categories,
        featured_products=featured_products,
        featured_artisans=featured_artisans,
        regional_crafts=REGIONAL_CRAFTS,
    )


@app.route("/marketplace")
def marketplace():
    db = get_db()
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    sort = request.args.get("sort", "newest").strip()
    artisan_filter = request.args.get("artisan", "").strip()
    region_filter = request.args.get("region", "").strip()

    sql = """
        SELECT p.*, a.location AS artisan_location, a.craft_type, u.name AS artisan_name,
               COALESCE(AVG(r.rating), 0) AS avg_rating, COUNT(r.review_id) AS review_count
        FROM Products p
        JOIN Artisans a ON p.artisan_id = a.artisan_id
        JOIN Users u ON a.user_id = u.user_id
        LEFT JOIN Reviews r ON p.product_id = r.product_id
        WHERE a.approval_status = 'approved'
    """
    params = []

    if q:
        like_q = f"%{q}%"
        sql += """
            AND (
                p.product_name LIKE ?
                OR p.description LIKE ?
                OR p.category LIKE ?
                OR u.name LIKE ?
                OR a.location LIKE ?
            )
        """
        params.extend([like_q, like_q, like_q, like_q, like_q])

    if category and category in CATEGORIES:
        sql += " AND p.category = ?"
        params.append(category)

    if artisan_filter.isdigit():
        sql += " AND a.artisan_id = ?"
        params.append(int(artisan_filter))

    if region_filter:
        sql += " AND a.location LIKE ?"
        params.append(f"%{region_filter}%")

    sql += " GROUP BY p.product_id"

    if sort == "price_asc":
        sql += " ORDER BY p.price ASC, p.product_id DESC"
    elif sort == "price_desc":
        sql += " ORDER BY p.price DESC, p.product_id DESC"
    else:
        sql += " ORDER BY p.created_at DESC, p.product_id DESC"

    products = db.execute(sql, params).fetchall()

    return render_template(
        "marketplace.html",
        products=products,
        search_query=q,
        selected_category=category,
        selected_sort=sort,
        selected_region=region_filter,
    )


@app.route("/product/<int:product_id>")
def product_details(product_id):
    db = get_db()
    product = db.execute(
        """
        SELECT p.*, a.artisan_id, a.location AS artisan_location, a.craft_type,
               a.biography AS artisan_bio, a.profile_image AS artisan_image,
               a.approval_status, u.name AS artisan_name, u.user_id AS artisan_user_id
        FROM Products p
        JOIN Artisans a ON p.artisan_id = a.artisan_id
        JOIN Users u ON a.user_id = u.user_id
        WHERE p.product_id = ?
        """,
        (product_id,),
    ).fetchone()

    user = get_current_user()
    is_owner_or_admin = bool(
        user
        and (
            user["role"] == "admin"
            or (user["role"] == "artisan" and product and user["user_id"] == product["artisan_user_id"])
        )
    )
    if not product or (product["approval_status"] != "approved" and not is_owner_or_admin):
        flash("Craft product not found.", "warning")
        return redirect(url_for("marketplace"))

    reviews = db.execute(
        """
        SELECT r.*, u.name AS customer_name
        FROM Reviews r
        JOIN Users u ON r.customer_id = u.user_id
        WHERE r.product_id = ?
        ORDER BY r.review_id DESC
        """,
        (product_id,),
    ).fetchall()

    avg_rating = 0.0
    if reviews:
        avg_rating = sum(r["rating"] for r in reviews) / len(reviews)

    related_products = db.execute(
        """
        SELECT p.*, u.name AS artisan_name, a.location AS artisan_location
        FROM Products p
        JOIN Artisans a ON p.artisan_id = a.artisan_id
        JOIN Users u ON a.user_id = u.user_id
        WHERE a.approval_status = 'approved'
          AND p.product_id != ?
          AND (p.category = ? OR p.artisan_id = ?)
        ORDER BY CASE WHEN p.category = ? THEN 0 ELSE 1 END, p.product_id DESC
        LIMIT 4
        """,
        (product_id, product["category"], product["artisan_id"], product["category"]),
    ).fetchall()

    existing_user_review = None
    if user and user["role"] == "customer":
        existing_user_review = db.execute(
            "SELECT * FROM Reviews WHERE customer_id = ? AND product_id = ?",
            (user["user_id"], product_id),
        ).fetchone()

    return render_template(
        "product_details.html",
        product=product,
        reviews=reviews,
        avg_rating=avg_rating,
        related_products=related_products,
        existing_user_review=existing_user_review,
    )


@app.route("/product/<int:product_id>/review", methods=["POST"])
@role_required("customer")
def submit_review(product_id):
    db = get_db()
    product = db.execute(
        """
        SELECT p.product_id
        FROM Products p
        JOIN Artisans a ON p.artisan_id = a.artisan_id
        WHERE p.product_id = ? AND a.approval_status = 'approved'
        """,
        (product_id,),
    ).fetchone()
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("marketplace"))

    try:
        rating = int(request.form.get("rating", 0))
    except ValueError:
        rating = 0
    comment = request.form.get("comment", "").strip()

    if rating < 1 or rating > 5:
        flash("Please select a rating between 1 and 5 stars.", "danger")
        return redirect(url_for("product_details", product_id=product_id))
    if not comment or len(comment) < 5 or len(comment) > 1000:
        flash("Review comment must be between 5 and 1000 characters.", "danger")
        return redirect(url_for("product_details", product_id=product_id))

    existing = db.execute(
        "SELECT review_id FROM Reviews WHERE customer_id = ? AND product_id = ?",
        (session["user_id"], product_id),
    ).fetchone()
    if existing:
        db.execute(
            "UPDATE Reviews SET rating = ?, comment = ? WHERE review_id = ?",
            (rating, comment, existing["review_id"]),
        )
        flash("Your review has been updated.", "success")
    else:
        db.execute(
            "INSERT INTO Reviews (customer_id, product_id, rating, comment) VALUES (?, ?, ?, ?)",
            (session["user_id"], product_id, rating, comment),
        )
        flash("Thank you for sharing your review!", "success")
    db.commit()
    return redirect(url_for("product_details", product_id=product_id))


@app.route("/artisans")
def artisans():
    db = get_db()
    craft_filter = request.args.get("craft", "").strip()
    search_q = request.args.get("q", "").strip()

    sql = """
        SELECT a.*, u.name, u.email, u.phone
        FROM Artisans a
        JOIN Users u ON a.user_id = u.user_id
        WHERE a.approval_status = 'approved'
    """
    params = []
    if craft_filter and craft_filter in CATEGORIES:
        sql += " AND a.craft_type = ?"
        params.append(craft_filter)
    if search_q:
        like_q = f"%{search_q}%"
        sql += " AND (u.name LIKE ? OR a.location LIKE ? OR a.craft_type LIKE ? OR a.biography LIKE ?)"
        params.extend([like_q, like_q, like_q, like_q])
    sql += " ORDER BY a.artisan_id ASC"

    artisan_rows = db.execute(sql, params).fetchall()

    artisan_products = {}
    if artisan_rows:
        ids = [row["artisan_id"] for row in artisan_rows]
        placeholders = ",".join("?" for _ in ids)
        products = db.execute(
            f"""
            SELECT * FROM Products
            WHERE artisan_id IN ({placeholders})
            ORDER BY product_id DESC
            """,
            ids,
        ).fetchall()
        for prod in products:
            artisan_products.setdefault(prod["artisan_id"], []).append(prod)

    return render_template(
        "artisans.html",
        artisans=artisan_rows,
        artisan_products=artisan_products,
        selected_craft=craft_filter,
        search_query=search_q,
        regional_crafts=REGIONAL_CRAFTS,
    )


@app.route("/artisan/<int:artisan_id>")
def artisan_profile(artisan_id):
    db = get_db()
    artisan = db.execute(
        """
        SELECT a.*, u.name, u.email, u.phone
        FROM Artisans a
        JOIN Users u ON a.user_id = u.user_id
        WHERE a.artisan_id = ? AND a.approval_status = 'approved'
        """,
        (artisan_id,),
    ).fetchone()
    if not artisan:
        flash("Artisan profile not found.", "warning")
        return redirect(url_for("artisans"))

    products = db.execute(
        """
        SELECT p.*, COALESCE(AVG(r.rating), 0) AS avg_rating, COUNT(r.review_id) AS review_count
        FROM Products p
        LEFT JOIN Reviews r ON p.product_id = r.product_id
        WHERE p.artisan_id = ?
        GROUP BY p.product_id
        ORDER BY p.product_id DESC
        """,
        (artisan_id,),
    ).fetchall()

    return render_template("artisan_profile.html", artisan=artisan, products=products)


@app.route("/about")
def about():
    db = get_db()
    stats = {
        "artisans": db.execute(
            "SELECT COUNT(*) FROM Artisans WHERE approval_status = 'approved'"
        ).fetchone()[0],
        "products": db.execute(
            """
            SELECT COUNT(*) FROM Products p
            JOIN Artisans a ON p.artisan_id = a.artisan_id
            WHERE a.approval_status = 'approved'
            """
        ).fetchone()[0],
        "regions": db.execute(
            "SELECT COUNT(DISTINCT location) FROM Artisans WHERE approval_status = 'approved'"
        ).fetchone()[0],
    }

    regional_enriched = []
    for craft in REGIONAL_CRAFTS:
        related = db.execute(
            """
            SELECT p.product_id, p.product_name, p.price, p.image, u.name AS artisan_name
            FROM Products p
            JOIN Artisans a ON p.artisan_id = a.artisan_id
            JOIN Users u ON a.user_id = u.user_id
            WHERE a.approval_status = 'approved'
              AND (a.location LIKE ? OR p.category = ?)
            ORDER BY CASE WHEN a.location LIKE ? THEN 0 ELSE 1 END, p.product_id DESC
            LIMIT 2
            """,
            (f"%{craft['region']}%", craft["category"], f"%{craft['region']}%"),
        ).fetchall()
        regional_enriched.append({**craft, "related_products": related})

    return render_template("about.html", stats=stats, regional_crafts=regional_enriched)


# ==============================================================================
# AUTHENTICATION ROUTES
# ==============================================================================


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("index"))

    selected_role = request.args.get("role", "customer").strip().lower()
    if selected_role not in ("customer", "artisan"):
        selected_role = "customer"

    if request.method == "POST":
        role = request.form.get("role", "customer").strip().lower()
        selected_role = role if role in ("customer", "artisan") else "customer"

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        errors = []
        if role not in ("customer", "artisan"):
            errors.append("Please choose whether to register as a Customer or an Artisan.")
        if not name or len(name) < 2 or len(name) > 100:
            errors.append("Full name must be between 2 and 100 characters.")
        if not is_valid_email(email):
            errors.append("Please provide a valid email address.")
        if not is_valid_phone(phone):
            errors.append("Please enter a valid 10 to 15 digit phone number.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        if confirm_password and password != confirm_password:
            errors.append("Passwords do not match.")

        address = request.form.get("address", "").strip()
        location = request.form.get("location", "").strip()
        craft_type = request.form.get("craft_type", "").strip()
        biography = request.form.get("biography", "").strip()
        profile_image_path = "images/artisan_default.jpg"

        if role == "customer":
            if not address or len(address) < 5:
                errors.append("Please enter your delivery address.")
        elif role == "artisan":
            if not location or len(location) < 2:
                errors.append("Please enter your town/city and state.")
            if craft_type not in CATEGORIES:
                errors.append("Please select a valid craft category.")
            if not biography or len(biography) < 15:
                errors.append("Please write a short biography (at least 15 characters) about your craft.")

            image_file = request.files.get("profile_image")
            if image_file and image_file.filename:
                saved_path, img_err = save_uploaded_image(image_file, prefix="artisan")
                if img_err:
                    errors.append(img_err)
                else:
                    profile_image_path = saved_path

        db = get_db()
        if not errors:
            existing = db.execute(
                "SELECT user_id FROM Users WHERE LOWER(email) = LOWER(?)", (email,)
            ).fetchone()
            if existing:
                errors.append("An account with this email already exists. Please log in instead.")

        if errors:
            if profile_image_path.startswith("uploads/"):
                cleanup_uploaded_file(profile_image_path)
            for err in errors:
                flash(err, "danger")
            return render_template("register.html", selected_role=selected_role, form_data=request.form)

        hashed_pw = generate_password_hash(password)
        try:
            cur = db.execute(
                """
                INSERT INTO Users (name, email, phone, password, role, address)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    email,
                    normalize_phone(phone),
                    hashed_pw,
                    role,
                    address if role == "customer" else location,
                ),
            )
            user_id = cur.lastrowid

            if role == "artisan":
                db.execute(
                    """
                    INSERT INTO Artisans (user_id, location, craft_type, biography, profile_image, approval_status)
                    VALUES (?, ?, ?, ?, ?, 'pending')
                    """,
                    (user_id, location, craft_type, biography, profile_image_path),
                )
                db.commit()
                flash(
                    "Artisan registration submitted! Your profile is pending administrator approval.",
                    "success",
                )
            else:
                db.commit()
                flash("Customer account created successfully! Please log in to start shopping.", "success")

            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            db.rollback()
            if profile_image_path.startswith("uploads/"):
                cleanup_uploaded_file(profile_image_path)
            flash("An account with this email already exists.", "danger")

    return render_template("register.html", selected_role=selected_role, form_data={})


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        role = session.get("role")
        if role == "admin":
            return redirect(url_for("admin_dashboard"))
        if role == "artisan":
            return redirect(url_for("artisan_dashboard"))
        return redirect(url_for("customer_dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        next_url = request.form.get("next") or request.args.get("next")

        if not email or not password:
            flash("Please enter both email and password.", "danger")
            return render_template("login.html")

        db = get_db()
        user = db.execute(
            "SELECT * FROM Users WHERE LOWER(email) = LOWER(?)", (email,)
        ).fetchone()

        if not user or not check_password_hash(user["password"], password):
            flash("Invalid email or password.", "danger")
            return render_template("login.html")

        if user["role"] == "artisan":
            artisan = db.execute(
                "SELECT approval_status FROM Artisans WHERE user_id = ?", (user["user_id"],)
            ).fetchone()
            if not artisan or artisan["approval_status"] == "pending":
                flash(
                    "Your artisan registration is pending administrator approval. Please check back once approved.",
                    "warning",
                )
                return render_template("login.html")
            if artisan["approval_status"] == "rejected":
                flash(
                    "Your artisan registration was declined by the administrator. Please reach out to support.",
                    "danger",
                )
                return render_template("login.html")

        session["user_id"] = user["user_id"]
        session["role"] = user["role"]
        session["user_name"] = user["name"]

        if user["role"] == "customer":
            merge_guest_cart_into_db(user["user_id"])

        flash(f"Welcome back, {user['name']}!", "success")

        if is_safe_next_url(next_url):
            return redirect(next_url)
        if user["role"] == "admin":
            return redirect(url_for("admin_dashboard"))
        if user["role"] == "artisan":
            return redirect(url_for("artisan_dashboard"))
        return redirect(url_for("customer_dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("index"))


# ==============================================================================
# SHOPPING CART, CHECKOUT & CUSTOMER ORDERS
# ==============================================================================


def build_cart_summary(user):
    """Return (items_list, grand_total, stock_issues) for customer DB cart or guest session cart."""
    db = get_db()
    items = []
    grand_total = 0.0
    stock_issues = []

    if user and user["role"] == "customer":
        rows = db.execute(
            """
            SELECT c.cart_id, c.quantity, p.product_id, p.product_name, p.price, p.image,
                   p.stock, p.category, u.name AS artisan_name, a.location AS artisan_location
            FROM Cart c
            JOIN Products p ON c.product_id = p.product_id
            JOIN Artisans a ON p.artisan_id = a.artisan_id
            JOIN Users u ON a.user_id = u.user_id
            WHERE c.customer_id = ? AND a.approval_status = 'approved'
            ORDER BY c.cart_id DESC
            """,
            (user["user_id"],),
        ).fetchall()

        for row in rows:
            item = dict(row)
            if item["stock"] <= 0:
                stock_issues.append(f"'{item['product_name']}' is currently out of stock.")
            elif item["quantity"] > item["stock"]:
                stock_issues.append(
                    f"Only {item['stock']} unit(s) of '{item['product_name']}' remain available."
                )
            item["subtotal"] = round(float(item["price"]) * int(item["quantity"]), 2)
            grand_total += item["subtotal"]
            items.append(item)
    elif not user:
        guest_cart = session.get("guest_cart", {})
        if isinstance(guest_cart, dict) and guest_cart:
            for pid_str, qty in guest_cart.items():
                if not str(pid_str).isdigit():
                    continue
                row = db.execute(
                    """
                    SELECT p.product_id, p.product_name, p.price, p.image, p.stock, p.category,
                           u.name AS artisan_name, a.location AS artisan_location
                    FROM Products p
                    JOIN Artisans a ON p.artisan_id = a.artisan_id
                    JOIN Users u ON a.user_id = u.user_id
                    WHERE p.product_id = ? AND a.approval_status = 'approved'
                    """,
                    (int(pid_str),),
                ).fetchone()
                if row and int(qty) > 0:
                    item = dict(row)
                    item["quantity"] = int(qty)
                    item["subtotal"] = round(float(item["price"]) * item["quantity"], 2)
                    if item["stock"] < item["quantity"]:
                        stock_issues.append(
                            f"Only {item['stock']} unit(s) of '{item['product_name']}' remain available."
                        )
                    grand_total += item["subtotal"]
                    items.append(item)

    return items, round(grand_total, 2), stock_issues


@app.route("/cart")
def cart():
    user = get_current_user()
    if user and user["role"] != "customer":
        flash("Shopping cart is available for customer accounts.", "info")
        return redirect(
            url_for("artisan_dashboard" if user["role"] == "artisan" else "admin_dashboard")
        )

    items, grand_total, stock_issues = build_cart_summary(user)
    return render_template(
        "cart.html", cart_items=items, grand_total=grand_total, stock_issues=stock_issues
    )


@app.route("/cart/add/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    user = get_current_user()
    if user and user["role"] != "customer":
        flash("Please sign in with a customer account to add crafts to a cart.", "warning")
        return redirect(url_for("product_details", product_id=product_id))

    try:
        qty = int(request.form.get("quantity", 1))
    except ValueError:
        qty = 1
    if qty < 1:
        qty = 1

    action = request.form.get("action", "add")
    db = get_db()
    product = db.execute(
        """
        SELECT p.product_id, p.product_name, p.stock
        FROM Products p
        JOIN Artisans a ON p.artisan_id = a.artisan_id
        WHERE p.product_id = ? AND a.approval_status = 'approved'
        """,
        (product_id,),
    ).fetchone()

    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("marketplace"))

    if product["stock"] <= 0:
        flash(f"Sorry, '{product['product_name']}' is currently out of stock.", "warning")
        return redirect(url_for("product_details", product_id=product_id))

    if user and user["role"] == "customer":
        existing = db.execute(
            "SELECT cart_id, quantity FROM Cart WHERE customer_id = ? AND product_id = ?",
            (user["user_id"], product_id),
        ).fetchone()
        current_qty = existing["quantity"] if existing else 0
        desired_qty = current_qty + qty

        if desired_qty > product["stock"]:
            desired_qty = product["stock"]
            flash(
                f"Adjusted quantity to maximum available stock ({product['stock']}) for '{product['product_name']}'.",
                "info",
            )
        else:
            flash(f"Added '{product['product_name']}' to your cart.", "success")

        if existing:
            db.execute(
                "UPDATE Cart SET quantity = ? WHERE cart_id = ?",
                (desired_qty, existing["cart_id"]),
            )
        else:
            db.execute(
                "INSERT INTO Cart (customer_id, product_id, quantity) VALUES (?, ?, ?)",
                (user["user_id"], product_id, desired_qty),
            )
        db.commit()

        if action == "buy_now":
            return redirect(url_for("checkout"))
    else:
        guest_cart = session.get("guest_cart", {})
        if not isinstance(guest_cart, dict):
            guest_cart = {}
        pid_key = str(product_id)
        desired_qty = int(guest_cart.get(pid_key, 0)) + qty
        if desired_qty > product["stock"]:
            desired_qty = product["stock"]
            flash(
                f"Added maximum available stock ({product['stock']}) of '{product['product_name']}'. Please log in as a customer to checkout.",
                "info",
            )
        else:
            flash(
                f"Added '{product['product_name']}' to cart. Log in as a customer to place your order.",
                "success",
            )
        guest_cart[pid_key] = desired_qty
        session["guest_cart"] = guest_cart
        session.modified = True

        if action == "buy_now":
            flash("Please log in with a customer account to complete your purchase.", "info")
            return redirect(url_for("login", next=url_for("checkout")))

    ref = request.form.get("next") or request.referrer
    if ref and is_safe_next_url(ref.replace(request.host_url.rstrip("/"), "")):
        return redirect(ref)
    return redirect(url_for("cart"))


@app.route("/cart/update/<int:product_id>", methods=["POST"])
def update_cart(product_id):
    user = get_current_user()
    if user and user["role"] != "customer":
        return redirect(url_for("index"))

    try:
        new_qty = int(request.form.get("quantity", 1))
    except ValueError:
        flash("Invalid quantity value.", "danger")
        return redirect(url_for("cart"))

    db = get_db()
    product = db.execute(
        "SELECT product_name, stock FROM Products WHERE product_id = ?", (product_id,)
    ).fetchone()
    if not product:
        flash("Product no longer exists.", "warning")
        return redirect(url_for("cart"))

    if new_qty <= 0:
        if user:
            db.execute(
                "DELETE FROM Cart WHERE customer_id = ? AND product_id = ?",
                (user["user_id"], product_id),
            )
            db.commit()
        else:
            guest_cart = session.get("guest_cart", {})
            guest_cart.pop(str(product_id), None)
            session["guest_cart"] = guest_cart
            session.modified = True
        flash(f"Removed '{product['product_name']}' from your cart.", "info")
        return redirect(url_for("cart"))

    if new_qty > product["stock"]:
        flash(
            f"Only {product['stock']} unit(s) of '{product['product_name']}' available in stock.",
            "warning",
        )
        new_qty = product["stock"]
        if new_qty <= 0:
            return redirect(url_for("cart"))

    if user:
        db.execute(
            "UPDATE Cart SET quantity = ? WHERE customer_id = ? AND product_id = ?",
            (new_qty, user["user_id"], product_id),
        )
        db.commit()
    else:
        guest_cart = session.get("guest_cart", {})
        guest_cart[str(product_id)] = new_qty
        session["guest_cart"] = guest_cart
        session.modified = True

    flash(f"Updated quantity for '{product['product_name']}'.", "success")
    return redirect(url_for("cart"))


@app.route("/cart/remove/<int:product_id>", methods=["POST"])
def remove_from_cart(product_id):
    user = get_current_user()
    if user and user["role"] == "customer":
        db = get_db()
        db.execute(
            "DELETE FROM Cart WHERE customer_id = ? AND product_id = ?",
            (user["user_id"], product_id),
        )
        db.commit()
    elif not user:
        guest_cart = session.get("guest_cart", {})
        guest_cart.pop(str(product_id), None)
        session["guest_cart"] = guest_cart
        session.modified = True

    flash("Item removed from your cart.", "info")
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["GET", "POST"])
@role_required("customer")
def checkout():
    user = get_current_user()
    items, grand_total, stock_issues = build_cart_summary(user)

    if not items:
        flash("Your cart is empty. Explore handcrafted products before checking out.", "warning")
        return redirect(url_for("marketplace"))

    if request.method == "POST":
        shipping_address = request.form.get("address", "").strip()
        shipping_phone = request.form.get("phone", "").strip()
        payment_method = request.form.get("payment_method", "Cash on Delivery").strip()

        if not shipping_address or len(shipping_address) < 5:
            flash("Please provide a complete delivery address.", "danger")
            return render_template(
                "checkout.html",
                cart_items=items,
                grand_total=grand_total,
                stock_issues=stock_issues,
            )
        if not is_valid_phone(shipping_phone):
            flash("Please provide a valid contact phone number.", "danger")
            return render_template(
                "checkout.html",
                cart_items=items,
                grand_total=grand_total,
                stock_issues=stock_issues,
            )

        db = get_db()
        try:
            db.execute("BEGIN IMMEDIATE")

            db.execute(
                "UPDATE Users SET address = ?, phone = ? WHERE user_id = ?",
                (shipping_address, normalize_phone(shipping_phone), user["user_id"]),
            )

            cart_rows = db.execute(
                """
                SELECT c.product_id, c.quantity, p.product_name, p.price, p.stock, a.approval_status
                FROM Cart c
                JOIN Products p ON c.product_id = p.product_id
                JOIN Artisans a ON p.artisan_id = a.artisan_id
                WHERE c.customer_id = ?
                """,
                (user["user_id"],),
            ).fetchall()

            if not cart_rows:
                db.rollback()
                flash("Your cart is empty.", "warning")
                return redirect(url_for("cart"))

            order_total = 0.0
            for row in cart_rows:
                if row["approval_status"] != "approved":
                    db.rollback()
                    flash(f"'{row['product_name']}' is currently unavailable.", "danger")
                    return redirect(url_for("cart"))
                if row["stock"] < row["quantity"]:
                    db.rollback()
                    flash(
                        f"Insufficient stock for '{row['product_name']}'. Only {row['stock']} left.",
                        "danger",
                    )
                    return redirect(url_for("cart"))
                order_total += float(row["price"]) * int(row["quantity"])

            cur_order = db.execute(
                """
                INSERT INTO Orders (customer_id, total_amount, order_status)
                VALUES (?, ?, 'Pending')
                """,
                (user["user_id"], round(order_total, 2)),
            )
            order_id = cur_order.lastrowid

            for row in cart_rows:
                db.execute(
                    """
                    INSERT INTO Order_Items (order_id, product_id, quantity, price)
                    VALUES (?, ?, ?, ?)
                    """,
                    (order_id, row["product_id"], row["quantity"], row["price"]),
                )
                db.execute(
                    "UPDATE Products SET stock = stock - ? WHERE product_id = ?",
                    (row["quantity"], row["product_id"]),
                )

            db.execute("DELETE FROM Cart WHERE customer_id = ?", (user["user_id"],))
            db.commit()

            flash(
                f"Order #{order_id} placed successfully via {payment_method}! Thank you for supporting local artisans.",
                "success",
            )
            return redirect(url_for("orders"))
        except sqlite3.Error:
            db.rollback()
            flash("An error occurred while placing your order. Please try again.", "danger")

    return render_template(
        "checkout.html",
        cart_items=items,
        grand_total=grand_total,
        stock_issues=stock_issues,
    )


@app.route("/orders")
@role_required("customer")
def orders():
    db = get_db()
    order_rows = db.execute(
        """
        SELECT * FROM Orders
        WHERE customer_id = ?
        ORDER BY order_date DESC, order_id DESC
        """,
        (session["user_id"],),
    ).fetchall()

    items_by_order = {}
    if order_rows:
        order_ids = [o["order_id"] for o in order_rows]
        placeholders = ",".join("?" for _ in order_ids)
        item_rows = db.execute(
            f"""
            SELECT oi.*, COALESCE(p.product_name, 'Handcrafted Item (Archived)') AS product_name,
                   COALESCE(p.image, 'images/prod_blue_pottery.jpg') AS image,
                   COALESCE(u.name, 'Local Artisan') AS artisan_name,
                   COALESCE(a.location, 'India') AS artisan_location
            FROM Order_Items oi
            LEFT JOIN Products p ON oi.product_id = p.product_id
            LEFT JOIN Artisans a ON p.artisan_id = a.artisan_id
            LEFT JOIN Users u ON a.user_id = u.user_id
            WHERE oi.order_id IN ({placeholders})
            """,
            order_ids,
        ).fetchall()
        for item in item_rows:
            items_by_order.setdefault(item["order_id"], []).append(item)

    return render_template("orders.html", orders=order_rows, items_by_order=items_by_order)


@app.route("/orders/<int:order_id>/cancel", methods=["POST"])
@role_required("customer")
def cancel_customer_order(order_id):
    db = get_db()
    order = db.execute(
        "SELECT * FROM Orders WHERE order_id = ? AND customer_id = ?",
        (order_id, session["user_id"]),
    ).fetchone()
    if not order:
        flash("Order not found.", "danger")
        return redirect(url_for("orders"))

    if order["order_status"] != "Pending":
        flash("Only orders in 'Pending' status can be cancelled directly.", "warning")
        return redirect(url_for("orders"))

    try:
        db.execute("BEGIN IMMEDIATE")
        order_items = db.execute(
            "SELECT product_id, quantity FROM Order_Items WHERE order_id = ?", (order_id,)
        ).fetchall()
        for item in order_items:
            if item["product_id"] is not None:
                db.execute(
                    "UPDATE Products SET stock = stock + ? WHERE product_id = ?",
                    (item["quantity"], item["product_id"]),
                )
        db.execute("UPDATE Orders SET order_status = 'Cancelled' WHERE order_id = ?", (order_id,))
        db.commit()
        flash(f"Order #{order_id} has been cancelled and item stock restored.", "info")
    except sqlite3.Error:
        db.rollback()
        flash("Could not cancel order. Please try again.", "danger")

    return redirect(url_for("orders"))


# ==============================================================================
# CUSTOMER DASHBOARD
# ==============================================================================


@app.route("/customer/dashboard")
@role_required("customer")
def customer_dashboard():
    db = get_db()
    user_id = session["user_id"]

    recent_orders = db.execute(
        """
        SELECT o.*, COUNT(oi.item_id) AS item_count
        FROM Orders o
        LEFT JOIN Order_Items oi ON o.order_id = oi.order_id
        WHERE o.customer_id = ?
        GROUP BY o.order_id
        ORDER BY o.order_date DESC, o.order_id DESC
        LIMIT 5
        """,
        (user_id,),
    ).fetchall()

    stats = {
        "total_orders": db.execute(
            "SELECT COUNT(*) FROM Orders WHERE customer_id = ?", (user_id,)
        ).fetchone()[0],
        "active_orders": db.execute(
            """
            SELECT COUNT(*) FROM Orders
            WHERE customer_id = ? AND order_status IN ('Pending', 'Confirmed', 'Processing', 'Shipped')
            """,
            (user_id,),
        ).fetchone()[0],
        "total_spent": db.execute(
            """
            SELECT COALESCE(SUM(total_amount), 0) FROM Orders
            WHERE customer_id = ? AND order_status != 'Cancelled'
            """,
            (user_id,),
        ).fetchone()[0],
        "reviews_count": db.execute(
            "SELECT COUNT(*) FROM Reviews WHERE customer_id = ?", (user_id,)
        ).fetchone()[0],
    }

    cart_items, cart_total, _ = build_cart_summary(get_current_user())

    return render_template(
        "customer_dashboard.html",
        recent_orders=recent_orders,
        stats=stats,
        cart_items=cart_items,
        cart_total=cart_total,
    )


@app.route("/customer/profile/update", methods=["POST"])
@role_required("customer")
def update_customer_profile():
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    address = request.form.get("address", "").strip()
    new_password = request.form.get("new_password", "")

    if not name or len(name) < 2:
        flash("Name must be at least 2 characters.", "danger")
        return redirect(url_for("customer_dashboard"))
    if not is_valid_phone(phone):
        flash("Please enter a valid phone number.", "danger")
        return redirect(url_for("customer_dashboard"))
    if not address or len(address) < 5:
        flash("Please enter a valid delivery address.", "danger")
        return redirect(url_for("customer_dashboard"))
    if new_password and len(new_password) < 6:
        flash("New password must be at least 6 characters.", "danger")
        return redirect(url_for("customer_dashboard"))

    db = get_db()
    if new_password:
        db.execute(
            "UPDATE Users SET name = ?, phone = ?, address = ?, password = ? WHERE user_id = ?",
            (
                name,
                normalize_phone(phone),
                address,
                generate_password_hash(new_password),
                session["user_id"],
            ),
        )
    else:
        db.execute(
            "UPDATE Users SET name = ?, phone = ?, address = ? WHERE user_id = ?",
            (name, normalize_phone(phone), address, session["user_id"]),
        )
    db.commit()
    session["user_name"] = name
    flash("Your customer profile has been updated.", "success")
    return redirect(url_for("customer_dashboard"))


# ==============================================================================
# ARTISAN DASHBOARD & PRODUCT / ORDER MANAGEMENT
# ==============================================================================


@app.route("/artisan/dashboard")
@approved_artisan_required
def artisan_dashboard():
    db = get_db()
    artisan = get_current_artisan()
    artisan_id = artisan["artisan_id"]

    products = db.execute(
        """
        SELECT * FROM Products
        WHERE artisan_id = ?
        ORDER BY product_id DESC
        """,
        (artisan_id,),
    ).fetchall()

    incoming_orders = db.execute(
        """
        SELECT DISTINCT o.order_id, o.order_date, o.order_status, o.total_amount,
                        cu.name AS customer_name, cu.phone AS customer_phone, cu.address AS customer_address
        FROM Orders o
        JOIN Order_Items oi ON o.order_id = oi.order_id
        JOIN Products p ON oi.product_id = p.product_id
        JOIN Users cu ON o.customer_id = cu.user_id
        WHERE p.artisan_id = ?
        ORDER BY o.order_date DESC, o.order_id DESC
        """,
        (artisan_id,),
    ).fetchall()

    artisan_order_items = {}
    artisan_revenue = 0.0
    if incoming_orders:
        order_ids = [o["order_id"] for o in incoming_orders]
        placeholders = ",".join("?" for _ in order_ids)
        rows = db.execute(
            f"""
            SELECT oi.*, p.product_name, p.image, o.order_status
            FROM Order_Items oi
            JOIN Products p ON oi.product_id = p.product_id
            JOIN Orders o ON oi.order_id = o.order_id
            WHERE oi.order_id IN ({placeholders}) AND p.artisan_id = ?
            """,
            [*order_ids, artisan_id],
        ).fetchall()
        for r in rows:
            artisan_order_items.setdefault(r["order_id"], []).append(r)
            if r["order_status"] != "Cancelled":
                artisan_revenue += float(r["price"]) * int(r["quantity"])

    stats = {
        "total_products": len(products),
        "total_orders": len(incoming_orders),
        "pending_orders": sum(1 for o in incoming_orders if o["order_status"] == "Pending"),
        "total_revenue": round(artisan_revenue, 2),
    }

    return render_template(
        "artisan_dashboard.html",
        artisan=artisan,
        products=products,
        incoming_orders=incoming_orders,
        artisan_order_items=artisan_order_items,
        stats=stats,
    )


@app.route("/artisan/profile/update", methods=["POST"])
@approved_artisan_required
def update_artisan_profile():
    artisan = get_current_artisan()
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    location = request.form.get("location", "").strip()
    craft_type = request.form.get("craft_type", "").strip()
    biography = request.form.get("biography", "").strip()

    if not name or len(name) < 2:
        flash("Name must be at least 2 characters.", "danger")
        return redirect(url_for("artisan_dashboard"))
    if not is_valid_phone(phone):
        flash("Please enter a valid phone number.", "danger")
        return redirect(url_for("artisan_dashboard"))
    if not location or craft_type not in CATEGORIES or len(biography) < 15:
        flash("Please complete location, valid craft category, and biography (15+ chars).", "danger")
        return redirect(url_for("artisan_dashboard"))

    new_image = artisan["profile_image"]
    image_file = request.files.get("profile_image")
    if image_file and image_file.filename:
        saved_path, err = save_uploaded_image(image_file, prefix="artisan")
        if err:
            flash(err, "danger")
            return redirect(url_for("artisan_dashboard"))
        if artisan["profile_image"].startswith("uploads/"):
            cleanup_uploaded_file(artisan["profile_image"])
        new_image = saved_path

    db = get_db()
    db.execute(
        "UPDATE Users SET name = ?, phone = ?, address = ? WHERE user_id = ?",
        (name, normalize_phone(phone), location, session["user_id"]),
    )
    db.execute(
        """
        UPDATE Artisans
        SET location = ?, craft_type = ?, biography = ?, profile_image = ?
        WHERE artisan_id = ?
        """,
        (location, craft_type, biography, new_image, artisan["artisan_id"]),
    )
    db.commit()
    session["user_name"] = name
    flash("Artisan profile updated successfully.", "success")
    return redirect(url_for("artisan_dashboard"))


@app.route("/artisan/products/add", methods=["POST"])
@approved_artisan_required
def add_product():
    artisan = get_current_artisan()
    product_name = request.form.get("product_name", "").strip()
    description = request.form.get("description", "").strip()
    category = request.form.get("category", "").strip()

    try:
        price = float(request.form.get("price", -1))
    except ValueError:
        price = -1
    try:
        stock = int(request.form.get("stock", -1))
    except ValueError:
        stock = -1

    errors = []
    if not product_name or len(product_name) < 3 or len(product_name) > 120:
        errors.append("Product name must be between 3 and 120 characters.")
    if not description or len(description) < 15:
        errors.append("Product description must be at least 15 characters.")
    if category not in CATEGORIES:
        errors.append("Please select a valid craft category.")
    if price <= 0:
        errors.append("Price must be greater than 0.")
    if stock < 0:
        errors.append("Stock cannot be negative.")

    image_file = request.files.get("image")
    if not image_file or not image_file.filename:
        errors.append("Please upload a product photograph.")
        saved_image = None
    else:
        saved_image, img_err = save_uploaded_image(image_file, prefix="prod")
        if img_err:
            errors.append(img_err)

    if errors:
        if saved_image:
            cleanup_uploaded_file(saved_image)
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("artisan_dashboard"))

    db = get_db()
    db.execute(
        """
        INSERT INTO Products (artisan_id, product_name, description, price, category, image, stock)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (artisan["artisan_id"], product_name, description, round(price, 2), category, saved_image, stock),
    )
    db.commit()
    flash(f"Product '{product_name}' added to the marketplace!", "success")
    return redirect(url_for("artisan_dashboard"))


@app.route("/artisan/products/<int:product_id>/edit", methods=["POST"])
@approved_artisan_required
def edit_product(product_id):
    artisan = get_current_artisan()
    db = get_db()
    product = db.execute(
        "SELECT * FROM Products WHERE product_id = ? AND artisan_id = ?",
        (product_id, artisan["artisan_id"]),
    ).fetchone()

    if not product:
        flash("Product not found or you are not authorized to modify it.", "danger")
        return redirect(url_for("artisan_dashboard"))

    product_name = request.form.get("product_name", "").strip()
    description = request.form.get("description", "").strip()
    category = request.form.get("category", "").strip()

    try:
        price = float(request.form.get("price", -1))
    except ValueError:
        price = -1
    try:
        stock = int(request.form.get("stock", -1))
    except ValueError:
        stock = -1

    if (
        not product_name
        or len(product_name) < 3
        or not description
        or len(description) < 15
        or category not in CATEGORIES
        or price <= 0
        or stock < 0
    ):
        flash("Invalid product details. Please verify name, description, category, price, and stock.", "danger")
        return redirect(url_for("artisan_dashboard"))

    image_path = product["image"]
    image_file = request.files.get("image")
    if image_file and image_file.filename:
        saved_path, img_err = save_uploaded_image(image_file, prefix="prod")
        if img_err:
            flash(img_err, "danger")
            return redirect(url_for("artisan_dashboard"))
        cleanup_uploaded_file(product["image"])
        image_path = saved_path

    db.execute(
        """
        UPDATE Products
        SET product_name = ?, description = ?, price = ?, category = ?, image = ?, stock = ?
        WHERE product_id = ? AND artisan_id = ?
        """,
        (
            product_name,
            description,
            round(price, 2),
            category,
            image_path,
            stock,
            product_id,
            artisan["artisan_id"],
        ),
    )
    db.commit()
    flash(f"Updated '{product_name}' successfully.", "success")
    return redirect(url_for("artisan_dashboard"))


@app.route("/artisan/products/<int:product_id>/delete", methods=["POST"])
@approved_artisan_required
def delete_product(product_id):
    artisan = get_current_artisan()
    db = get_db()
    product = db.execute(
        "SELECT * FROM Products WHERE product_id = ? AND artisan_id = ?",
        (product_id, artisan["artisan_id"]),
    ).fetchone()

    if not product:
        flash("Product not found or unauthorized action.", "danger")
        return redirect(url_for("artisan_dashboard"))

    db.execute(
        "DELETE FROM Products WHERE product_id = ? AND artisan_id = ?",
        (product_id, artisan["artisan_id"]),
    )
    db.commit()
    cleanup_uploaded_file(product["image"])
    flash(f"Deleted '{product['product_name']}' from your catalog.", "info")
    return redirect(url_for("artisan_dashboard"))


@app.route("/artisan/orders/<int:order_id>/status", methods=["POST"])
@approved_artisan_required
def update_artisan_order_status(order_id):
    artisan = get_current_artisan()
    new_status = request.form.get("order_status", "").strip()
    if new_status not in ORDER_STATUSES:
        flash("Invalid order status selected.", "danger")
        return redirect(url_for("artisan_dashboard"))

    db = get_db()
    authorized_order = db.execute(
        """
        SELECT DISTINCT o.order_id, o.order_status
        FROM Orders o
        JOIN Order_Items oi ON o.order_id = oi.order_id
        JOIN Products p ON oi.product_id = p.product_id
        WHERE o.order_id = ? AND p.artisan_id = ?
        """,
        (order_id, artisan["artisan_id"]),
    ).fetchone()

    if not authorized_order:
        flash("Order not found or you are not authorized to update it.", "danger")
        return redirect(url_for("artisan_dashboard"))

    old_status = authorized_order["order_status"]
    if old_status == new_status:
        return redirect(url_for("artisan_dashboard"))

    try:
        db.execute("BEGIN IMMEDIATE")
        if old_status != "Cancelled" and new_status == "Cancelled":
            items = db.execute(
                "SELECT product_id, quantity FROM Order_Items WHERE order_id = ?", (order_id,)
            ).fetchall()
            for item in items:
                if item["product_id"] is not None:
                    db.execute(
                        "UPDATE Products SET stock = stock + ? WHERE product_id = ?",
                        (item["quantity"], item["product_id"]),
                    )
        db.execute(
            "UPDATE Orders SET order_status = ? WHERE order_id = ?", (new_status, order_id)
        )
        db.commit()
        flash(f"Order #{order_id} status updated to '{new_status}'.", "success")
    except sqlite3.Error:
        db.rollback()
        flash("Unable to update order status.", "danger")

    return redirect(url_for("artisan_dashboard"))


# ==============================================================================
# ADMINISTRATOR DASHBOARD
# ==============================================================================


@app.route("/admin/dashboard")
@role_required("admin")
def admin_dashboard():
    db = get_db()

    stats = {
        "total_customers": db.execute(
            "SELECT COUNT(*) FROM Users WHERE role = 'customer'"
        ).fetchone()[0],
        "total_artisans": db.execute("SELECT COUNT(*) FROM Artisans").fetchone()[0],
        "pending_artisans": db.execute(
            "SELECT COUNT(*) FROM Artisans WHERE approval_status = 'pending'"
        ).fetchone()[0],
        "total_products": db.execute("SELECT COUNT(*) FROM Products").fetchone()[0],
        "total_orders": db.execute("SELECT COUNT(*) FROM Orders").fetchone()[0],
        "total_revenue": db.execute(
            "SELECT COALESCE(SUM(total_amount), 0) FROM Orders WHERE order_status != 'Cancelled'"
        ).fetchone()[0],
    }

    pending_artisans = db.execute(
        """
        SELECT a.*, u.name, u.email, u.phone, u.created_at
        FROM Artisans a
        JOIN Users u ON a.user_id = u.user_id
        WHERE a.approval_status = 'pending'
        ORDER BY u.created_at DESC
        """
    ).fetchall()

    all_artisans = db.execute(
        """
        SELECT a.*, u.name, u.email, u.phone, u.created_at, COUNT(p.product_id) AS product_count
        FROM Artisans a
        JOIN Users u ON a.user_id = u.user_id
        LEFT JOIN Products p ON a.artisan_id = p.artisan_id
        GROUP BY a.artisan_id
        ORDER BY CASE WHEN a.approval_status = 'pending' THEN 0 ELSE 1 END, a.artisan_id DESC
        """
    ).fetchall()

    customers = db.execute(
        """
        SELECT u.*, COUNT(o.order_id) AS order_count,
               COALESCE(SUM(CASE WHEN o.order_status != 'Cancelled' THEN o.total_amount ELSE 0 END), 0) AS total_spent
        FROM Users u
        LEFT JOIN Orders o ON u.user_id = o.customer_id
        WHERE u.role = 'customer'
        GROUP BY u.user_id
        ORDER BY u.created_at DESC
        """
    ).fetchall()

    products = db.execute(
        """
        SELECT p.*, u.name AS artisan_name, a.location AS artisan_location, a.approval_status
        FROM Products p
        JOIN Artisans a ON p.artisan_id = a.artisan_id
        JOIN Users u ON a.user_id = u.user_id
        ORDER BY p.created_at DESC, p.product_id DESC
        """
    ).fetchall()

    orders = db.execute(
        """
        SELECT o.*, u.name AS customer_name, u.email AS customer_email,
               COUNT(oi.item_id) AS item_count
        FROM Orders o
        JOIN Users u ON o.customer_id = u.user_id
        LEFT JOIN Order_Items oi ON o.order_id = oi.order_id
        GROUP BY o.order_id
        ORDER BY o.order_date DESC, o.order_id DESC
        """
    ).fetchall()

    recent_activities = db.execute(
        """
        SELECT 'Order #' || o.order_id || ' (' || o.order_status || ') by ' || u.name AS description,
               o.order_date AS timestamp,
               'order' AS kind
        FROM Orders o
        JOIN Users u ON o.customer_id = u.user_id
        UNION ALL
        SELECT 'New ' || u.role || ' registered: ' || u.name AS description,
               u.created_at AS timestamp,
               'user' AS kind
        FROM Users u
        WHERE u.role != 'admin'
        ORDER BY timestamp DESC
        LIMIT 10
        """
    ).fetchall()

    return render_template(
        "admin_dashboard.html",
        stats=stats,
        pending_artisans=pending_artisans,
        all_artisans=all_artisans,
        customers=customers,
        products=products,
        orders=orders,
        recent_activities=recent_activities,
    )


@app.route("/admin/artisans/<int:artisan_id>/status", methods=["POST"])
@role_required("admin")
def admin_update_artisan_status(artisan_id):
    new_status = request.form.get("approval_status", "").strip().lower()
    if new_status not in ("approved", "rejected", "pending"):
        flash("Invalid approval status.", "danger")
        return redirect(url_for("admin_dashboard"))

    db = get_db()
    artisan = db.execute(
        """
        SELECT a.artisan_id, u.name
        FROM Artisans a
        JOIN Users u ON a.user_id = u.user_id
        WHERE a.artisan_id = ?
        """,
        (artisan_id,),
    ).fetchone()
    if not artisan:
        flash("Artisan record not found.", "danger")
        return redirect(url_for("admin_dashboard"))

    db.execute(
        "UPDATE Artisans SET approval_status = ? WHERE artisan_id = ?",
        (new_status, artisan_id),
    )
    db.commit()
    flash(f"Artisan '{artisan['name']}' status updated to '{new_status}'.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@role_required("admin")
def admin_delete_user(user_id):
    if user_id == session.get("user_id"):
        flash("You cannot delete your own administrator account.", "danger")
        return redirect(url_for("admin_dashboard"))

    db = get_db()
    target = db.execute("SELECT user_id, name, role FROM Users WHERE user_id = ?", (user_id,)).fetchone()
    if not target or target["role"] == "admin":
        flash("Target user cannot be deleted.", "danger")
        return redirect(url_for("admin_dashboard"))

    # Clean up uploaded images if deleting an artisan
    if target["role"] == "artisan":
        art = db.execute("SELECT artisan_id, profile_image FROM Artisans WHERE user_id = ?", (user_id,)).fetchone()
        if art:
            cleanup_uploaded_file(art["profile_image"])
            prods = db.execute("SELECT image FROM Products WHERE artisan_id = ?", (art["artisan_id"],)).fetchall()
            for p in prods:
                cleanup_uploaded_file(p["image"])

    db.execute("DELETE FROM Users WHERE user_id = ?", (user_id,))
    db.commit()
    flash(f"User '{target['name']}' has been removed.", "info")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/products/<int:product_id>/delete", methods=["POST"])
@role_required("admin")
def admin_delete_product(product_id):
    db = get_db()
    product = db.execute(
        "SELECT product_id, product_name, image FROM Products WHERE product_id = ?",
        (product_id,),
    ).fetchone()
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("admin_dashboard"))

    db.execute("DELETE FROM Products WHERE product_id = ?", (product_id,))
    db.commit()
    cleanup_uploaded_file(product["image"])
    flash(f"Product '{product['product_name']}' removed from EVERLOOM.", "info")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/orders/<int:order_id>/status", methods=["POST"])
@role_required("admin")
def admin_update_order_status(order_id):
    new_status = request.form.get("order_status", "").strip()
    if new_status not in ORDER_STATUSES:
        flash("Invalid order status.", "danger")
        return redirect(url_for("admin_dashboard"))

    db = get_db()
    order = db.execute("SELECT * FROM Orders WHERE order_id = ?", (order_id,)).fetchone()
    if not order:
        flash("Order not found.", "danger")
        return redirect(url_for("admin_dashboard"))

    old_status = order["order_status"]
    if old_status != "Cancelled" and new_status == "Cancelled":
        items = db.execute(
            "SELECT product_id, quantity FROM Order_Items WHERE order_id = ?", (order_id,)
        ).fetchall()
        for item in items:
            if item["product_id"] is not None:
                db.execute(
                    "UPDATE Products SET stock = stock + ? WHERE product_id = ?",
                    (item["quantity"], item["product_id"]),
                )

    db.execute("UPDATE Orders SET order_status = ? WHERE order_id = ?", (new_status, order_id))
    db.commit()
    flash(f"Order #{order_id} updated to '{new_status}'.", "success")
    return redirect(url_for("admin_dashboard"))


# ==============================================================================
# ERROR HANDLERS
# ==============================================================================


@app.errorhandler(404)
def page_not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(413)
def request_entity_too_large(e):
    flash("Uploaded file is too large. Maximum total upload size is 5 MB.", "danger")
    return redirect(request.referrer or url_for("index"))


if __name__ == "__main__":
    init_db(app.config["DATABASE"])
    app.run(debug=True)
