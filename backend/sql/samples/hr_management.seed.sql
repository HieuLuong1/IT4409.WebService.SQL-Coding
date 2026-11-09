INSERT INTO hr_management.departments VALUES
(1, 'Kỹ thuật'), (2, 'Nhân sự'), (3, 'Kinh doanh'), (4, 'Kế toán');
INSERT INTO hr_management.employees VALUES
(501, 'Trần Văn Cường', 'cuong.tv@example.test', NULL, '2025-01-10'),
(502, 'Nguyễn Thị Mai', 'mai.nt@example.test', 1, '2023-04-01'),
(503, 'Lê Minh Hoàng', 'hoang.lm@example.test', 1, '2024-06-15'),
(504, 'Phạm Thu Trang', 'trang.pt@example.test', 2, '2024-08-20'),
(505, 'Vũ Đức Long', 'long.vd@example.test', 3, '2025-03-01');
INSERT INTO hr_management.salaries(emp_id, salary_month, amount) VALUES
(501, '2025-05-01', 10000000), (502, '2025-05-01', 22000000),
(503, '2025-05-01', 18000000), (504, '2025-05-01', 15000000),
(505, '2025-05-01', 17000000), (502, '2025-06-01', 23000000);
