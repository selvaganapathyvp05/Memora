import os
os.environ.pop("X", None)
import main
from fastapi.testclient import TestClient

main.DB = ":memory:" if False else "test.db"
if os.path.exists("test.db"): os.remove("test.db")
main.init_db()
c = TestClient(main.app)

a = c.post("/customers", json={"name": "Asha", "email": "a@x.com"}).json()["id"]
b = c.post("/customers", json={"name": "Ravi", "email": "r@x.com"}).json()["id"]
c.post(f"/customers/{a}/messages", json={"text": "My order is late"})
iid = c.post(f"/customers/{a}/issues", json={"title": "Late order"}).json()["id"]

assert len(c.get(f"/customers/{a}/history").json()) == 1
assert c.get(f"/customers/{b}/history").json() == []          # isolation
assert c.patch(f"/customers/{b}/issues/{iid}/resolve").status_code == 404  # can't touch other's issue
assert len(c.get(f"/customers/{a}/issues").json()) == 1
c.patch(f"/customers/{a}/issues/{iid}/resolve")
assert c.get(f"/customers/{a}/issues").json() == []
assert c.post("/customers", json={"name": "D", "email": "a@x.com"}).status_code == 409
print("all stage 1 tests passed")
os.remove("test.db")
