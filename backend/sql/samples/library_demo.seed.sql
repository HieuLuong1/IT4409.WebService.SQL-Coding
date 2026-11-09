-- Dữ liệu giả lập dùng test; nạp sau library_demo.ddl.sql.
INSERT INTO library_demo.authors(author_id, author_name) VALUES
(1, 'Nguyễn Nhật Ánh'), (2, 'Tô Hoài'), (3, 'Nguyễn Thị Thu'), (4, 'Robert C. Martin');
INSERT INTO library_demo.books(book_id, title, author_id, publication_year, total_copies) VALUES
(1, 'SQL cơ bản', 3, 2023, 4), (2, 'SQL nâng cao', 3, 2025, 3),
(3, 'Dế Mèn phiêu lưu ký', 2, 1941, 5), (4, 'Clean Code', 4, 2008, 2),
(5, 'Mắt biếc', 1, 1990, 3), (6, 'Cơ sở dữ liệu thực hành', 3, 2021, 2);
INSERT INTO library_demo.members(member_id, full_name, email) VALUES
(101, 'Lê Minh An', 'an@example.test'), (102, 'Trần Thu Hà', 'ha@example.test'),
(103, 'Phạm Đức Minh', 'minh@example.test'), (104, 'Nguyễn Ngọc Mai', 'mai@example.test'),
(105, 'Vũ Hoàng Long', 'long@example.test');
INSERT INTO library_demo.loans(loan_id, book_id, member_id, borrowed_date, due_date, returned_date) VALUES
(1, 1, 101, '2026-10-01', '2026-10-15', '2026-10-12'),
(2, 1, 102, '2026-10-20', '2026-11-03', NULL),
(3, 2, 101, '2026-10-10', '2026-10-24', NULL),
(4, 3, 103, '2026-10-05', '2026-10-19', '2026-10-18'),
(5, 4, 104, '2026-10-15', '2026-10-29', NULL),
(6, 1, 103, '2026-09-01', '2026-09-15', '2026-09-10'),
(7, 2, 102, '2026-09-10', '2026-09-24', '2026-09-20'),
(8, 5, 104, '2026-10-25', '2026-11-08', NULL);
SELECT setval(pg_get_serial_sequence('library_demo.authors','author_id'), 4);
SELECT setval(pg_get_serial_sequence('library_demo.books','book_id'), 6);
SELECT setval(pg_get_serial_sequence('library_demo.members','member_id'), 105);
SELECT setval(pg_get_serial_sequence('library_demo.loans','loan_id'), 8);
