import os
import sqlite3
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database", "everloom.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")

CATEGORIES = [
    "Pottery",
    "Handloom and Textiles",
    "Wooden Crafts",
    "Bamboo Crafts",
    "Jewellery",
    "Paintings",
    "Home Decor",
]

ORDER_STATUSES = [
    "Pending",
    "Confirmed",
    "Processing",
    "Shipped",
    "Delivered",
    "Cancelled",
]

REGIONAL_CRAFTS = [
    {
        "region": "Karnataka",
        "city": "Channapatna",
        "craft_name": "Channapatna Wooden Toys",
        "category": "Wooden Crafts",
        "description": (
            "Known as the 'Toy Town of India', Channapatna artisans turn seasoned ivory wood "
            "and finish each piece with natural vegetable dyes like turmeric and indigo, plus pure beeswax."
        ),
        "image": "images/prod_channapatna_toys.jpg",
    },
    {
        "region": "Rajasthan",
        "city": "Jaipur",
        "craft_name": "Jaipur Blue Pottery",
        "category": "Pottery",
        "description": (
            "A distinctive Turko-Persian inspired ceramic tradition made from quartz stone powder, "
            "powdered glass, and Multani mitti rather than clay, decorated in cobalt and turquoise motifs."
        ),
        "image": "images/prod_blue_pottery.jpg",
    },
    {
        "region": "Kashmir",
        "city": "Srinagar",
        "craft_name": "Traditional Pashmina Crafts",
        "category": "Handloom and Textiles",
        "description": (
            "Hand-spun from ultra-fine Himalayan Changthangi wool and woven on traditional wooden pit looms, "
            "finished with delicate hand-stitched Sozni needle embroidery."
        ),
        "image": "images/prod_pashmina_shawl.jpg",
    },
    {
        "region": "Assam",
        "city": "Majuli",
        "craft_name": "Assam Bamboo Handicrafts",
        "category": "Bamboo Crafts",
        "description": (
            "Rooted in riverine sustainability, Assam artisans weave locally harvested cane and golden bamboo "
            "into breathable storage baskets, lighting shades, and everyday domestic wares."
        ),
        "image": "images/prod_assam_bamboo_basket.jpg",
    },
    {
        "region": "Odisha",
        "city": "Raghurajpur",
        "craft_name": "Pattachitra Paintings",
        "category": "Paintings",
        "description": (
            "Scroll paintings created on cotton cloth primed with tamarind seed paste and chalk, "
            "hand-painted using stone, shell, and plant pigments with intricate folk borders."
        ),
        "image": "images/prod_pattachitra.jpg",
    },
]


def get_connection(db_path=None):
    """Create a SQLite connection with Row factory and foreign keys enabled."""
    target_path = db_path or DB_PATH
    os.makedirs(os.path.dirname(target_path), exist_ok=True)
    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path=None):
    """Initialize database schema and seed demonstration records if empty."""
    conn = get_connection(db_path)
    try:
        with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
            conn.executescript(f.read())
        user_count = conn.execute("SELECT COUNT(*) FROM Users").fetchone()[0]
        if user_count == 0:
            seed_sample_data(conn)
        conn.commit()
    finally:
        conn.close()


def seed_sample_data(conn):
    """Insert initial admin, sample customers, artisans, products, orders, and reviews."""
    # 1. Admin account
    conn.execute(
        """
        INSERT INTO Users (name, email, phone, password, role, address)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "EVERLOOM Administrator",
            "admin@everloom.in",
            "9800000001",
            generate_password_hash("Admin@Everloom2026"),
            "admin",
            "EVERLOOM Heritage Hub, Indiranagar, Bengaluru, Karnataka",
        ),
    )

    # 2. Sample Customers
    customers = [
        (
            "Anika Sharma",
            "anika.sharma@example.com",
            "9845011223",
            generate_password_hash("Customer@123"),
            "customer",
            "42, 100 Feet Road, Indiranagar, Bengaluru, Karnataka 560038",
        ),
        (
            "Rohan Verma",
            "rohan.verma@example.com",
            "9820199887",
            generate_password_hash("Customer@123"),
            "customer",
            "18, Chapel Road, Bandra West, Mumbai, Maharashtra 400050",
        ),
    ]
    customer_ids = []
    for cust in customers:
        cur = conn.execute(
            """
            INSERT INTO Users (name, email, phone, password, role, address)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            cust,
        )
        customer_ids.append(cur.lastrowid)

    # 3. Sample Artisans
    artisans_seed = [
        {
            "name": "Ramesh Kumhar",
            "email": "ramesh@everloom.in",
            "phone": "9829011001",
            "address": "Sanganer Road, Jaipur, Rajasthan",
            "location": "Jaipur, Rajasthan",
            "craft_type": "Pottery",
            "biography": (
                "A third-generation potter from Jaipur preserving traditional lead-free Blue Pottery "
                "using quartz stone powder and natural mineral pigments fired in community kilns."
            ),
            "profile_image": "images/artisan_ramesh.jpg",
            "approval_status": "approved",
        },
        {
            "name": "Lakshman Gowda",
            "email": "lakshman@everloom.in",
            "phone": "9845222002",
            "address": "Craft Colony, Channapatna, Karnataka",
            "location": "Channapatna, Karnataka",
            "craft_type": "Wooden Crafts",
            "biography": (
                "Master woodworker in Channapatna shaping sustainably harvested ivory wood into "
                "heirloom toys and keepsakes colored exclusively with vegetable dyes and lac."
            ),
            "profile_image": "images/artisan_default.jpg",
            "approval_status": "approved",
        },
        {
            "name": "Farooq Ahmad Mir",
            "email": "farooq@everloom.in",
            "phone": "9906333003",
            "address": "Downtown Weaver Street, Srinagar, Kashmir",
            "location": "Srinagar, Kashmir",
            "craft_type": "Handloom and Textiles",
            "biography": (
                "With over 32 years on traditional wooden pit looms, Farooq weaves hand-spun Kashmiri "
                "Pashmina and organic cotton textiles adorned with patient Sozni hand-embroidery."
            ),
            "profile_image": "images/artisan_farooq.jpg",
            "approval_status": "approved",
        },
        {
            "name": "Anirban Das",
            "email": "anirban@everloom.in",
            "phone": "9435444004",
            "address": "Kamalabari Cluster, Majuli, Assam",
            "location": "Majuli, Assam",
            "craft_type": "Bamboo Crafts",
            "biography": (
                "Leads a rural bamboo-weaving collective in Majuli creating sustainable, "
                "moisture-resistant cane and Assam bamboo baskets, mats, and everyday homewares."
            ),
            "profile_image": "images/artisan_ananya.jpg",
            "approval_status": "approved",
        },
        {
            "name": "Subhashree Mohapatra",
            "email": "subhashree@everloom.in",
            "phone": "9437555005",
            "address": "Raghurajpur Heritage Village, Puri, Odisha",
            "location": "Raghurajpur, Odisha",
            "craft_type": "Paintings",
            "biography": (
                "Heritage craftsperson practicing classic Odisha Pattachitra scroll and palm-leaf painting "
                "using stone pigments, conch shell white, and tamarind-primed cotton cloth."
            ),
            "profile_image": "images/artisan_subhash.jpg",
            "approval_status": "approved",
        },
        {
            "name": "Mahesh Meher",
            "email": "mahesh@everloom.in",
            "phone": "9438666006",
            "address": "Silver Filigree & Craft Lane, Cuttack, Odisha",
            "location": "Cuttack, Odisha",
            "craft_type": "Jewellery",
            "biography": (
                "Specialist in Cuttack Tarakasi silver filigree and traditional brass craftwork, "
                "helping rural artisan families connect fairly with modern patrons."
            ),
            "profile_image": "images/artisan_meera.jpg",
            "approval_status": "approved",
        },
        {
            "name": "Kavita Patel",
            "email": "kavita.pending@example.com",
            "phone": "9825777007",
            "address": "Bhujodi Craft Village, Kutch, Gujarat",
            "location": "Kutch, Gujarat",
            "craft_type": "Handloom and Textiles",
            "biography": (
                "Hand-block Ajrakh and mirror-work textile artist from Kutch preserving desert "
                "natural-dye block printing techniques passed down in her family."
            ),
            "profile_image": "images/artisan_default.jpg",
            "approval_status": "pending",
        },
    ]

    artisan_map = {}
    for art in artisans_seed:
        cur = conn.execute(
            """
            INSERT INTO Users (name, email, phone, password, role, address)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                art["name"],
                art["email"],
                art["phone"],
                generate_password_hash("Artisan@123"),
                "artisan",
                art["address"],
            ),
        )
        u_id = cur.lastrowid
        cur_a = conn.execute(
            """
            INSERT INTO Artisans (user_id, location, craft_type, biography, profile_image, approval_status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                u_id,
                art["location"],
                art["craft_type"],
                art["biography"],
                art["profile_image"],
                art["approval_status"],
            ),
        )
        artisan_map[art["name"]] = cur_a.lastrowid

    # 4. Sample Products
    products_seed = [
        (
            artisan_map["Ramesh Kumhar"],
            "Jaipur Blue Pottery Floral Vase",
            (
                "Hand-molded in Jaipur from quartz stone powder and glazed without clay, this vase "
                "features hand-brushed cobalt blue and turquoise Persian floral motifs fired to a smooth ceramic luster."
            ),
            1450.00,
            "Pottery",
            "images/prod_blue_pottery.jpg",
            12,
        ),
        (
            artisan_map["Ramesh Kumhar"],
            "Hand-Thrown Terracotta Pots & Clay Diyas",
            (
                "Earthy kiln-fired terracotta water pitchers, serving bowls, and hand-pinched clay diyas. "
                "Naturally breathable red clay keeps water cool and brings rustic warmth to every home."
            ),
            980.00,
            "Pottery",
            "images/prod_terracotta_tea.jpg",
            18,
        ),
        (
            artisan_map["Farooq Ahmad Mir"],
            "Kashmiri Sozni Embroidered Pashmina Shawl",
            (
                "Authentic hand-spun Himalayan Pashmina shawl in soft ivory, finished with intricate "
                "sage and terracotta Sozni needle embroidery crafted over six weeks on a Srinagar handloom."
            ),
            6800.00,
            "Handloom and Textiles",
            "images/prod_pashmina_shawl.jpg",
            5,
        ),
        (
            artisan_map["Farooq Ahmad Mir"],
            "Natural-Dyed Organic Cotton Ikat Weave",
            (
                "Handwoven breathable cotton textile dyed with madder root terracotta, indigo, and sage "
                "extracts using traditional resist-yarn tying before pit-loom weaving."
            ),
            3450.00,
            "Handloom and Textiles",
            "images/prod_handloom_saree.jpg",
            9,
        ),
        (
            artisan_map["Lakshman Gowda"],
            "Channapatna Natural-Dyed Wooden Toy Set",
            (
                "Set of classic Channapatna lacquered wooden figures and beads turned from "
                "seasoned ivory wood and colored with safe turmeric, kumkum, and forest-leaf dyes."
            ),
            890.00,
            "Wooden Crafts",
            "images/prod_channapatna_toys.jpg",
            22,
        ),
        (
            artisan_map["Lakshman Gowda"],
            "Hand-Carved Heritage Wooden Wall Bracket",
            (
                "Finely hand-chiseled Indian hardwood architectural decor bracket featuring traditional "
                "floral and bird relief carving with a natural aged wood finish."
            ),
            1950.00,
            "Wooden Crafts",
            "images/prod_carved_box.jpg",
            10,
        ),
        (
            artisan_map["Anirban Das"],
            "Assam Handwoven Bamboo Basket & Cane Tray",
            (
                "Woven by Majuli artisans from sun-cured Assam golden bamboo and split cane. "
                "Ideal for storing linens, dry pantry staples, or tabletop styling."
            ),
            1150.00,
            "Bamboo Crafts",
            "images/prod_assam_bamboo_basket.jpg",
            16,
        ),
        (
            artisan_map["Anirban Das"],
            "Woven Bamboo Geometric Wall & Lamp Accent",
            (
                "Architectural hand-plaited bamboo craftwork engineered with traditional split-cane "
                "joinery, showcasing fine hexagonal and star-lattice weaving."
            ),
            1780.00,
            "Bamboo Crafts",
            "images/prod_bamboo_lamp.jpg",
            8,
        ),
        (
            artisan_map["Mahesh Meher"],
            "Traditional Handcrafted Gold-Toned Bead Necklace",
            (
                "Hand-strung heritage Indian statement necklace pairing etched metal work with "
                "timeless festive artistry crafted by skilled jewellery artisans."
            ),
            1290.00,
            "Jewellery",
            "images/prod_dokra_necklace.jpg",
            14,
        ),
        (
            artisan_map["Mahesh Meher"],
            "Cuttack Tarakasi Silver Filigree Jhumkas",
            (
                "Feather-light 925 sterling silver earrings and pendant crafted in Cuttack by twisting "
                "paper-thin silver wires into luminous floral lacework."
            ),
            2250.00,
            "Jewellery",
            "images/prod_silver_filigree.jpg",
            11,
        ),
        (
            artisan_map["Subhashree Mohapatra"],
            "Odisha Pattachitra Heritage Cloth Painting",
            (
                "Authentic Raghurajpur Pattachitra painting created with crushed conch shell, hingula, "
                "and natural earth pigments on tamarind-primed cotton with floral borders."
            ),
            3200.00,
            "Paintings",
            "images/prod_pattachitra.jpg",
            6,
        ),
        (
            artisan_map["Mahesh Meher"],
            "Hand-Cast Five-Wick Brass Arati Diya",
            (
                "Heirloom bell-metal and brass traditional five-wick oil lamp (Pancharti diya) "
                "hand-cast and polished for serene home decor and festive lighting."
            ),
            2100.00,
            "Home Decor",
            "images/prod_brass_diya_decor.jpg",
            11,
        ),
    ]

    product_ids = []
    for prod in products_seed:
        cur = conn.execute(
            """
            INSERT INTO Products (artisan_id, product_name, description, price, category, image, stock)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            prod,
        )
        product_ids.append(cur.lastrowid)

    # 5. Sample Orders & Order Items
    # Order 1: Anika Sharma - Delivered
    cur_o1 = conn.execute(
        """
        INSERT INTO Orders (customer_id, total_amount, order_status, order_date)
        VALUES (?, ?, ?, datetime('now', '-8 days'))
        """,
        (customer_ids[0], 2340.00, "Delivered"),
    )
    o1_id = cur_o1.lastrowid
    conn.execute(
        "INSERT INTO Order_Items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
        (o1_id, product_ids[0], 1, 1450.00),
    )
    conn.execute(
        "INSERT INTO Order_Items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
        (o1_id, product_ids[4], 1, 890.00),
    )

    # Order 2: Rohan Verma - Shipped
    cur_o2 = conn.execute(
        """
        INSERT INTO Orders (customer_id, total_amount, order_status, order_date)
        VALUES (?, ?, ?, datetime('now', '-3 days'))
        """,
        (customer_ids[1], 4350.00, "Shipped"),
    )
    o2_id = cur_o2.lastrowid
    conn.execute(
        "INSERT INTO Order_Items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
        (o2_id, product_ids[6], 1, 1150.00),
    )
    conn.execute(
        "INSERT INTO Order_Items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
        (o2_id, product_ids[10], 1, 3200.00),
    )

    # Order 3: Anika Sharma - Confirmed
    cur_o3 = conn.execute(
        """
        INSERT INTO Orders (customer_id, total_amount, order_status, order_date)
        VALUES (?, ?, ?, datetime('now', '-1 days'))
        """,
        (customer_ids[0], 1290.00, "Confirmed"),
    )
    o3_id = cur_o3.lastrowid
    conn.execute(
        "INSERT INTO Order_Items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
        (o3_id, product_ids[8], 1, 1290.00),
    )

    # 6. Sample Reviews
    reviews_seed = [
        (
            customer_ids[0],
            product_ids[0],
            5,
            "The cobalt brushwork on this Jaipur Blue Pottery vase is breathtaking. Safely packed in recycled straw!",
        ),
        (
            customer_ids[1],
            product_ids[4],
            5,
            "Bought these Channapatna toys for my niece—smooth finish, vibrant natural colors, zero plastic.",
        ),
        (
            customer_ids[1],
            product_ids[6],
            5,
            "Sturdy, finely plaited Assam bamboo basket with a lovely earthy scent. Worth supporting Anirban ji's Majuli collective.",
        ),
        (
            customer_ids[0],
            product_ids[8],
            4,
            "Unique Dokra brass piece that pairs effortlessly with handloom cottons.",
        ),
        (
            customer_ids[1],
            product_ids[10],
            5,
            "Every tiny border brushstroke shows Subhashree ji's mastery. A true heirloom painting.",
        ),
    ]
    for rev in reviews_seed:
        conn.execute(
            """
            INSERT INTO Reviews (customer_id, product_id, rating, comment)
            VALUES (?, ?, ?, ?)
            """,
            rev,
        )
