INSERT INTO authors SELECT g,'Tác giả '||g FROM generate_series(1,40) g;
INSERT INTO publishers SELECT g,'NXB '||g FROM generate_series(1,12) g;
INSERT INTO categories SELECT g,'Thể loại '||g FROM generate_series(1,8) g;
INSERT INTO books SELECT g,1+(g-1)%40,1+(g-1)%12,1+(g-1)%7,'Sách '||g,(50+(g%30)*10)::numeric(12,2) FROM generate_series(1,1200) g;
INSERT INTO members SELECT g,'Độc giả '||g FROM generate_series(1,80) g;
INSERT INTO loans SELECT g,1+(g-1)%70,DATE '2026-11-01'+g%15,DATE '2026-11-15'+g%15 FROM generate_series(1,600) g;
INSERT INTO loan_items SELECT l,1+((l-1)*3+k)%1200,CASE WHEN (l+k)%3=0 THEN NULL ELSE DATE '2026-11-20' END FROM generate_series(1,600) l CROSS JOIN generate_series(0,2) k;
