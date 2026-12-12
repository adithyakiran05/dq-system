import os
import pg8000
from dotenv import load_dotenv

load_dotenv("middleware/.env")

DB_HOST = os.getenv("DB_HOST")
DB_PORT = int(os.getenv("DB_PORT", 5432))
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")

CUSTOMER_DB = "customer_db"
READONLY_USER = "customer_readonly"
READONLY_PASS = "CustomerRead123!"


def get_conn(database="postgres"):
    conn = pg8000.connect(
        host=DB_HOST,
        port=DB_PORT,
        database=database,
        user=DB_USER,
        password=DB_PASSWORD,
        timeout=15,
    )
    conn.autocommit = True
    return conn


def setup_customer_db():
    print(f"1. Connecting to RDS ({DB_HOST}) as admin '{DB_USER}'...")
    admin_conn = get_conn("postgres")
    cur = admin_conn.cursor()

    # Create database if not exists
    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (CUSTOMER_DB,))
    if not cur.fetchone():
        cur.execute(f"CREATE DATABASE {CUSTOMER_DB};")
        print(f"   [OK] Created database '{CUSTOMER_DB}'")
    else:
        print(f"   [OK] Database '{CUSTOMER_DB}' already exists")

    # Create strict read-only role if not exists
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s;", (READONLY_USER,))
    if not cur.fetchone():
        cur.execute(f"CREATE USER {READONLY_USER} WITH PASSWORD '{READONLY_PASS}';")
        print(f"   [OK] Created read-only user '{READONLY_USER}'")
    else:
        cur.execute(f"ALTER USER {READONLY_USER} WITH PASSWORD '{READONLY_PASS}';")
        print(f"   [OK] Verified read-only user '{READONLY_USER}'")

    cur.execute(f"REVOKE ALL ON DATABASE {CUSTOMER_DB} FROM PUBLIC;")
    cur.execute(f"GRANT CONNECT ON DATABASE {CUSTOMER_DB} TO {READONLY_USER};")
    admin_conn.close()

    # Connect to customer_db to create schema & seed realistic enterprise data with DQ defects
    print(f"\n2. Seeding realistic enterprise tables in '{CUSTOMER_DB}'...")
    cust_conn = get_conn(CUSTOMER_DB)
    ccur = cust_conn.cursor()

    ccur.execute("""
        DROP TABLE IF EXISTS transactions CASCADE;
        DROP TABLE IF EXISTS orders CASCADE;
        DROP TABLE IF EXISTS products CASCADE;
        DROP TABLE IF EXISTS customers CASCADE;

        CREATE TABLE customers (
            customer_id INT PRIMARY KEY,
            full_name VARCHAR(120),
            email VARCHAR(150),
            phone VARCHAR(30),
            country_code VARCHAR(10),
            loyalty_tier VARCHAR(20),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE products (
            product_id INT PRIMARY KEY,
            sku VARCHAR(50),
            product_name VARCHAR(150) NOT NULL,
            category VARCHAR(60),
            unit_price NUMERIC(10, 2),
            stock_qty INT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE orders (
            order_id INT PRIMARY KEY,
            customer_id INT,
            product_id INT,
            quantity INT,
            discount_pct NUMERIC(5, 2),
            total_amount NUMERIC(12, 2),
            order_status VARCHAR(30),
            order_date TIMESTAMP
        );

        CREATE TABLE transactions (
            txn_id VARCHAR(64) PRIMARY KEY,
            order_id INT,
            payment_method VARCHAR(30),
            amount NUMERIC(12, 2),
            currency VARCHAR(10),
            txn_status VARCHAR(20),
            txn_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # Seed customers (with intentional NULLs, bad emails, bad phones, invalid tier)
    ccur.execute("""
        INSERT INTO customers (customer_id, full_name, email, phone, country_code, loyalty_tier, created_at) VALUES
        (1001, 'Alice Johnson', 'alice.johnson@acme.com', '+1-415-555-0101', 'US', 'GOLD', NOW() - INTERVAL '120 days'),
        (1002, 'Bob Martinez', 'bob.martinez@globex.io', '+1-415-555-0102', 'US', 'SILVER', NOW() - INTERVAL '90 days'),
        (1003, NULL, 'charlie.no.name@example.org', '+44-20-7946-0958', 'UK', 'BRONZE', NOW() - INTERVAL '60 days'),
        (1004, 'Diana Prince', 'not-a-valid-email', '+1-212-555-0199', 'US', 'PLATINUM', NOW() - INTERVAL '45 days'),
        (1005, 'Evan Wright', 'evan.wright@initech.com', '123', 'CA', 'GOLD', NOW() - INTERVAL '30 days'),
        (1006, 'Fiona Chen', 'fiona.chen@umbrella.co', '+1-650-555-0144', 'US', 'UNKNOWN_TIER', NOW() - INTERVAL '15 days'),
        (1007, 'George Miller', 'george@@bad-domain', '+1-312-555-0177', 'US', 'SILVER', NOW() - INTERVAL '10 days'),
        (1008, 'Hannah Abbott', 'hannah.abbott@hogwarts.edu', '+44-20-7946-0111', 'UK', 'GOLD', NOW() - INTERVAL '2 days'),
        (1009, NULL, NULL, NULL, 'DE', 'BRONZE', NOW() - INTERVAL '1 day'),
        (1010, 'Ian Malcolm', 'ian.malcolm@ingen.com', '+1-512-555-0188', 'US', 'PLATINUM', NOW());
    """)

    # Seed products (with negative price, null SKU, negative stock)
    ccur.execute("""
        INSERT INTO products (product_id, sku, product_name, category, unit_price, stock_qty, updated_at) VALUES
        (1, 'SKU-ELEC-001', 'Wireless Noise-Canceling Headphones', 'Electronics', 249.99, 150, NOW() - INTERVAL '5 days'),
        (2, 'SKU-ELEC-002', 'USB-C Docking Station', 'Electronics', 129.50, 85, NOW() - INTERVAL '3 days'),
        (3, NULL, 'Ergonomic Mechanical Keyboard', 'Peripherals', 159.00, 40, NOW() - INTERVAL '2 days'),
        (4, 'SKU-FURN-001', 'Standing Desk Converter', 'Furniture', -45.00, 12, NOW() - INTERVAL '10 days'),
        (5, 'SKU-FURN-002', 'Mesh Office Chair', 'Furniture', 399.00, -5, NOW() - INTERVAL '1 day'),
        (6, 'SKU-SOFT-001', 'Annual Cloud Backup License', 'Software', 99.00, 9999, NOW());
    """)

    # Seed orders (with discount > 30%, negative total_amount, invalid status, future date)
    ccur.execute("""
        INSERT INTO orders (order_id, customer_id, product_id, quantity, discount_pct, total_amount, order_status, order_date) VALUES
        (5001, 1001, 1, 1, 0.10, 224.99, 'DELIVERED', NOW() - INTERVAL '20 days'),
        (5002, 1002, 2, 2, 0.00, 259.00, 'SHIPPED', NOW() - INTERVAL '5 days'),
        (5003, 1004, 3, 1, 0.55, 71.55, 'PENDING', NOW() - INTERVAL '2 days'),
        (5004, 1005, 4, 3, 0.15, -135.00, 'CANCELLED', NOW() - INTERVAL '1 day'),
        (5005, 1008, 5, 1, 1.25, 0.00, 'BOGUS_STATUS', NOW() + INTERVAL '30 days'),
        (5006, 9999, 6, 1, 0.05, 94.05, 'DELIVERED', NOW() - INTERVAL '1 hour');
    """)

    # Seed transactions (with unaccepted payment_method, null amount, invalid currency)
    ccur.execute("""
        INSERT INTO transactions (txn_id, order_id, payment_method, amount, currency, txn_status, txn_timestamp) VALUES
        ('TXN-9001', 5001, 'CREDIT_CARD', 224.99, 'USD', 'SETTLED', NOW() - INTERVAL '20 days'),
        ('TXN-9002', 5002, 'ACH', 259.00, 'USD', 'SETTLED', NOW() - INTERVAL '5 days'),
        ('TXN-9003', 5003, 'WIRE', 71.55, 'USD', 'PENDING', NOW() - INTERVAL '2 days'),
        ('TXN-9004', 5004, 'CRYPTO_DOGE', -135.00, 'XYZ', 'FAILED', NOW() - INTERVAL '1 day'),
        ('TXN-9005', 5005, 'CREDIT_CARD', NULL, 'USD', 'PENDING', NOW());
    """)
    print("   [OK] Seeded tables: customers (10), products (6), orders (6), transactions (5)")

    # Lock down permissions so customer_readonly is strictly SELECT-only
    print(f"\n3. Enforcing strict Read-Only privileges for '{READONLY_USER}' on '{CUSTOMER_DB}'...")
    ccur.execute(f"REVOKE CREATE ON SCHEMA public FROM PUBLIC;")
    ccur.execute(f"GRANT USAGE ON SCHEMA public TO {READONLY_USER};")
    ccur.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {READONLY_USER};")
    ccur.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {READONLY_USER};")
    cust_conn.close()

    # Verify read-only enforcement
    print("\n4. Verifying Read-Only enforcement as 'customer_readonly'...")
    ro_conn = pg8000.connect(
        host=DB_HOST,
        port=DB_PORT,
        database=CUSTOMER_DB,
        user=READONLY_USER,
        password=READONLY_PASS,
        timeout=15,
    )
    ro_conn.autocommit = True
    rcur = ro_conn.cursor()
    rcur.execute("SELECT COUNT(*) FROM customers;")
    cnt = rcur.fetchone()[0]
    print(f"   [OK] SELECT COUNT(*) FROM customers -> {cnt} rows")

    try:
        rcur.execute("DELETE FROM customers WHERE customer_id = 1001;")
        raise RuntimeError("SECURITY FAILURE: customer_readonly was able to DELETE!")
    except pg8000.exceptions.DatabaseError as e:
        print(f"   [OK] Write blocked as expected: {e.args[0].get('M', str(e))}")

    ro_conn.close()
    print("\nSUCCESS: Emulated customer database 'customer_db' is ready!")


if __name__ == "__main__":
    setup_customer_db()
