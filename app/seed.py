from app.auth import hash_password
from app.db import database, initialize
from app.config import settings


def seed(path: str) -> None:
    initialize(path)
    customers = [
        ("cust_ada", "Ada Example", "ada@example.test"),
        ("cust_lin", "Lin Example", "lin@example.test"),
    ]
    with database(path) as conn:
        for customer_id, name, email in customers:
            conn.execute("INSERT OR IGNORE INTO customers(id,name,email) VALUES(?,?,?)", (customer_id, name, email))
        accounts = [
            ("user_ada", "ada@example.test", "demo-customer-password", "customer", "cust_ada"),
            ("user_lin", "lin@example.test", "demo-customer-password", "customer", "cust_lin"),
            ("user_agent", "agent@example.test", "demo-agent-password", "agent", None),
        ]
        for user_id, email, password, role, customer_id in accounts:
            conn.execute("INSERT OR IGNORE INTO users(id,email,password_hash,role,customer_id) VALUES(?,?,?,?,?)",
                         (user_id, email, hash_password(password), role, customer_id))
        conn.execute("INSERT OR IGNORE INTO orders(id,customer_id,status,total_cents,description) VALUES(?,?,?,?,?)",
                     ("ord_ada_1", "cust_ada", "shipped", 2499, "Synthetic demo notebook order"))
        conn.execute("INSERT OR IGNORE INTO tickets(id,customer_id,subject,status,summary) VALUES(?,?,?,?,?)",
                     ("tkt_ada_1", "cust_ada", "Package tracking", "open", "Customer asked about shipment status."))


if __name__ == "__main__":
    seed(settings.database_path)
    print(f"Synthetic demo data seeded in {settings.database_path}")

