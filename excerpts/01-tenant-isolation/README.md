# Tenant isolation

**Problem.** All salons share the same database tables. One forgotten filter would show a salon the clients of another one.

**Solution.**
- [`tenancy.py`](tenancy.py) keeps the id of the current salon in a context variable.
- [`models.py`](models.py) has the default manager of every model that belongs to a salon. It always filters by the current salon and raises an error if there is none. Code that needs to read across salons on purpose uses a separate manager, `unscoped_objects`, so it is easy to see in a review.
- [`db.py`](db.py) adds a second foreign key on the pair (id, salon) in migrations. PostgreSQL then refuses a row that points to a row of another salon, even if the Python code is wrong.

**What the tests prove.**
- [`test_tenancy.py`](test_tenancy.py): reading or creating without a bound salon raises an error, and each of two salons sees only its own customer.
- [`test_cross_tenant_foreign_key.py`](test_cross_tenant_foreign_key.py): an appointment in one salon that points to a specialist, service and customer of another is refused by the database.

**Not shown.**
- The middleware that finds the salon from the address and binds it for the request.
- `salon`, `other_salon` and the other test arguments are pytest fixtures: two salons and the rows of the first one. `make_appointment` creates an appointment directly, without the service layer.
