CREATE TABLE authors(author_id integer PRIMARY KEY,author_name text NOT NULL);
CREATE TABLE publishers(publisher_id integer PRIMARY KEY,publisher_name text NOT NULL);
CREATE TABLE categories(category_id integer PRIMARY KEY,category_name text NOT NULL);
CREATE TABLE books(book_id integer PRIMARY KEY,author_id integer REFERENCES authors,publisher_id integer REFERENCES publishers,category_id integer REFERENCES categories,title text NOT NULL,price numeric(12,2) NOT NULL);
CREATE TABLE members(member_id integer PRIMARY KEY,member_name text NOT NULL);
CREATE TABLE loans(loan_id integer PRIMARY KEY,member_id integer REFERENCES members,borrowed_on date NOT NULL,due_on date NOT NULL);
CREATE TABLE loan_items(loan_id integer REFERENCES loans,book_id integer REFERENCES books,returned_on date,PRIMARY KEY(loan_id,book_id));
