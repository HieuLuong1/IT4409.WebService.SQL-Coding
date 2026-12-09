CREATE TABLE customers (
  customer_id integer PRIMARY KEY,
  customer_name text NOT NULL,
  region text NOT NULL
);
CREATE TABLE sales (
  sale_id integer PRIMARY KEY,
  customer_id integer NOT NULL REFERENCES customers(customer_id),
  amount numeric(12,2) NOT NULL CHECK (amount >= 0),
  status text NOT NULL CHECK (status IN ('paid','cancelled'))
);
