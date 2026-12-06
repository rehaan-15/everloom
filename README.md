# EVERLOOM — Local Artisan & Handicraft Marketplace

> **Tagline:** *Every craft has a story.*  
> **Subject:** Social and Community Responsibility (SCR) College Mini-Project

## Project Overview

**EVERLOOM** is a full-stack online marketplace connecting local Indian artisans directly with customers to promote handmade crafts, preserve traditional cultural heritage, and reduce dependency on middlemen.

Built with **Python (Flask)**, **SQLite**, **HTML5**, **CSS3**, **JavaScript**, and **Bootstrap 5**, the application provides separate portals for **Customers**, **Artisans**, and **Administrators**, along with dedicated Social & Community Responsibility (SCR) features and a rule-based **Everloom Assistant** chatbot.

---

## Key Features

### 1. Role-Based Portals & Authentication
- **Customer Accounts**: Register with delivery address, browse marketplace, manage SQLite-persisted cart, complete simulated checkout, track/cancel pending orders, post product reviews, and manage profile settings.
- **Artisan Accounts**: Apply with craft category, location, biography, and profile photo; registrations remain `pending` until approved by an administrator. Approved artisans manage their own catalog (create, edit, delete products with image upload validation) and update incoming order statuses.
- **Administrator Dashboard**: Review and approve/reject pending artisan registrations, oversee customers and artisans, moderate marketplace products, monitor orders and platform activity.
- **Security**: Werkzeug PBKDF2 password hashing, Flask session authentication, strict role-based route protection, ownership checks on products/orders, magic-byte & size validation for image uploads, and parameterized SQLite queries.

### 2. Marketplace & Shopping Workflow
- Keyword search across product names, descriptions, categories, artisan names, and regions.
- Filter by 7 craft categories (*Pottery*, *Handloom and Textiles*, *Wooden Crafts*, *Bamboo Crafts*, *Jewellery*, *Paintings*, *Home Decor*) and sort by price or recency.
- Product detail pages displaying craft origin, artisan story, stock availability, ratings/reviews, quantity stepper, **Add to Cart**, and **Buy Now**.
- Atomic SQLite checkout validating and deducting live inventory and preventing purchases exceeding available stock.

### 3. Social & Community Responsibility (SCR) Features
- **Know Your Artisan**: Dedicated artisan directory (`/artisans` and `/artisan/<id>`) showcasing artisan portraits, regions, craft specialties, biographies, and collections.
- **Regional Craft Discovery**: Highlights traditional craft clusters across India — Karnataka (*Channapatna wooden toys*), Rajasthan (*Jaipur Blue Pottery*), Kashmir (*Traditional Pashmina crafts*), Assam (*Bamboo handicrafts*), and Odisha (*Pattachitra paintings*).
- **Fair Trade Awareness**: Explains direct artisan-to-patron transparency around the core message: *"Behind every handmade product is a skilled artisan, a cultural tradition and a story worth preserving."*

### 4. Everloom Assistant Chatbot
- Floating sage-green virtual assistant available on every page (`static/js/chatbot.js`).
- Rule-based intent matching with clickable suggested questions and session history persistence (`sessionStorage`).

---

## Technology Stack

- **Frontend**: HTML5, CSS3, Vanilla JavaScript, Bootstrap 5.3, Font Awesome 6
- **Backend**: Python 3, Flask 3, Werkzeug
- **Database**: SQLite 3 (`database/everloom.db`)

---

## Project Structure

```text
EVERLOOM/
├── app.py
├── database.py
├── schema.sql
├── requirements.txt
├── README.md
├── database/
│   └── everloom.db
├── static/
│   ├── css/style.css
│   ├── js/
│   │   ├── script.js
│   │   └── chatbot.js
│   ├── images/
│   └── uploads/
└── templates/
    ├── base.html
    ├── index.html
    ├── login.html
    ├── register.html
    ├── marketplace.html
    ├── product_details.html
    ├── cart.html
    ├── checkout.html
    ├── customer_dashboard.html
    ├── artisan_dashboard.html
    ├── admin_dashboard.html
    ├── artisans.html
    ├── artisan_profile.html
    ├── about.html
    ├── orders.html
    └── 404.html
```

---

## Installation & Running Locally

1. **Navigate to the project folder**
   ```bash
   cd everloom
   ```

2. **Create and activate a virtual environment**
   - Windows (PowerShell):
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```
   - macOS / Linux:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the Flask application**
   ```bash
   python app.py
   ```
   The database (`database/everloom.db`) is automatically initialized and seeded with sample artisans, crafts, customers, orders, and reviews on first launch.

5. **Open in browser**
   Visit `http://127.0.0.1:5000/`

---

## Database Schema & Sample Accounts

### SQLite Tables (`schema.sql`)
- `Users` (`user_id`, `name`, `email`, `phone`, `password`, `role`, `address`, `created_at`)
- `Artisans` (`artisan_id`, `user_id`, `location`, `craft_type`, `biography`, `profile_image`, `approval_status`)
- `Products` (`product_id`, `artisan_id`, `product_name`, `description`, `price`, `category`, `image`, `stock`, `created_at`)
- `Orders` (`order_id`, `customer_id`, `total_amount`, `order_status`, `order_date`)
- `Order_Items` (`item_id`, `order_id`, `product_id`, `quantity`, `price`)
- `Cart` (`cart_id`, `customer_id`, `product_id`, `quantity`)
- `Reviews` (`review_id`, `customer_id`, `product_id`, `rating`, `comment`)

### Seeded Sample Accounts (For Local Testing Only)
- **Customer**: `anika.sharma@example.com` / `Customer@123`
- **Approved Artisan**: `ramesh@everloom.in` / `Artisan@123`
- **Pending Artisan** (for testing Admin approval): `kavita.pending@example.com` / `Artisan@123`
- **Administrator**: Seeded in `database.py` (see `seed_sample_data()` in `database.py` for local administrator email/password; never exposed on public pages).

---

## Image Attributions

Sample product and artisan photographs stored locally in `static/images/` are sourced from Wikimedia Commons under Creative Commons (CC BY / CC BY-SA) and Public Domain licenses.
